#!/usr/bin/env python3
"""worker.py : surveille data/wav et enchaîne segment -> transcribe -> export."""
import argparse
import json
import re
import signal
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import psycopg
import yaml
from silero_vad import load_silero_vad

sys.path.insert(0, str(Path(__file__).parent))   # import des scripts voisins
from src import export
from src import segment
from src import transcribe

ROOT = Path("/workspace/asr-pipeline")
NAME_RE = re.compile(r"^(?P<channel>[a-zA-Z0-9-]+)_(?P<date>\d{8})_(?P<time>\d{6})$")

stop = False

def handle_signal(sig, frame):
    global stop
    stop = True
    print("[worker] arrêt demandé, fin de l'épisode en cours...")


def read_meta(stem, meta_dir):
    """Nom de fichier en repli, sidecar JSON prioritaire."""
    meta = {}
    m = NAME_RE.match(stem)
    if m:
        meta["channel"] = m["channel"]
        meta["aired_at"] = datetime.strptime(
            m["date"] + m["time"], "%Y%m%d%H%M%S").astimezone().isoformat()
    sidecar = meta_dir / f"{stem}.json"
    if sidecar.exists():
        meta.update(json.loads(sidecar.read_text()))
    return meta


def pending_episodes(conn, wav_dir, failed_dir, settle_s):
    """WAV terminés, pas encore chargés en base, pas marqués en échec."""
    loaded = {r[0] for r in conn.execute(
        "SELECT name FROM episodes WHERE status = 'loaded'")}
    now = time.time()
    stems = []
    for f in sorted(wav_dir.glob("*.wav"), key=lambda p: p.stat().st_mtime):
        if now - f.stat().st_mtime < settle_s:      # encore en cours d'écriture
            continue
        if f.stem in loaded or (failed_dir / f"{f.stem}.txt").exists():
            continue
        stems.append(f.stem)
    return stems


def process(stem, conn, vad, s2t, cfg, dirs, delete_wav):
    wav_path = dirs["wav"] / f"{stem}.wav"
    seg_path = dirs["seg"] / f"{stem}.json"
    tr_path = dirs["tr"] / f"{stem}.json"

    # chaque étape saute si son artefact existe déjà (reprise après coupure)
    if not segment.segment_file(wav_path, seg_path, vad, cfg):
        raise RuntimeError("segmentation échouée")
    if not transcribe.transcribe_file(stem, dirs["wav"], dirs["seg"], dirs["tr"],
                                      s2t, cfg["SAMPLE_RATE"]):
        raise RuntimeError("transcription échouée")

    meta = read_meta(stem, dirs["meta"])
    if not meta:
        print(f"[warn] {stem}: aucune métadonnée", file=sys.stderr)
    n = export.load_episode(conn, tr_path, meta)
    print(f"[done] {stem}: {n} segments en base")

    if delete_wav:
        wav_path.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--dsn", default=None, help="sinon variable DATABASE_URL")
    p.add_argument("--interval", type=int, default=30, help="secondes entre deux scans")
    p.add_argument("--settle", type=int, default=120,
                   help="âge minimal (s) d'un WAV avant traitement")
    p.add_argument("--once", action="store_true", help="un seul passage puis quitte")
    p.add_argument("--delete-wav", action="store_true",
                   help="supprime le WAV une fois chargé en base")
    args = p.parse_args()

    import os
    dsn = args.dsn or os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DSN manquant : --dsn ou variable DATABASE_URL")

    d = args.data
    dirs = {"wav": d / "wav", "seg": d / "segments", "tr": d / "transcripts",
            "meta": d / "meta", "failed": d / "failed"}
    for x in dirs.values():
        x.mkdir(parents=True, exist_ok=True)

    cfg = yaml.safe_load(args.config.read_text())
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    print("[worker] chargement des modèles...")
    vad = load_silero_vad()
    s2t = transcribe.load_model(cfg)          # une seule fois pour tout le worker

    while not stop:
        try:
            with psycopg.connect(dsn) as conn:
                conn.execute(export.SCHEMA)
                conn.commit()
                todo = pending_episodes(conn, dirs["wav"], dirs["failed"], args.settle)
                if todo:
                    print(f"[worker] {len(todo)} épisode(s) à traiter")
                for stem in todo:
                    if stop:
                        break
                    try:
                        process(stem, conn, vad, s2t, cfg, dirs, args.delete_wav)
                    except Exception as e:
                        traceback.print_exc()
                        (dirs["failed"] / f"{stem}.txt").write_text(str(e))
                        print(f"[ERREUR] {stem}: {e} (marqué en échec)", file=sys.stderr)
        except psycopg.OperationalError as e:
            print(f"[warn] base indisponible: {e}", file=sys.stderr)

        if args.once:
            break
        for _ in range(args.interval):          # attente interruptible
            if stop:
                break
            time.sleep(1)

    print("[worker] arrêté")


if __name__ == "__main__":
    main()