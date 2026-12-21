#!/usr/bin/env python3
"""worker.py : surveille data/wav et enchaîne segment -> transcribe -> export."""
import os
import argparse
import json
import re
import signal
import sys
import time
import traceback
from pathlib import Path
import urllib.request

import psycopg
import yaml
from silero_vad import load_silero_vad

sys.path.insert(0, str(Path(__file__).parent))   # import des scripts voisins
import export
import segment
import transcribe
import download_model


stop = False

def handle_signal(sig, frame):
    global stop
    stop = True
    print("[worker] arrêt demandé, fin de l'épisode en cours...")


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


CHUNK_DEFAULTS = {
    "CHUNK_MAX_CHARS": 1200,
    "CHUNK_MAX_S": 90,
    "CHUNK_OVERLAP": 1,
    "CHUNKING_VER": 1,
    "EMBED_MODEL": "intfloat/multilingual-e5-large-instruct",
}


def make_chunks(segs, cfg):
    c = {**CHUNK_DEFAULTS, **cfg}
    chunks, i, n = [], 0, len(segs)
    while i < n:
        j, chars = i, 0
        while j < n:
            chars += len(segs[j][3]) + 1
            if j > i and (chars > c["CHUNK_MAX_CHARS"]
                          or segs[j][2] - segs[i][1] > c["CHUNK_MAX_S"]):
                break
            j += 1
        part = segs[i:j]
        chunks.append((part[0][0], part[-1][0], part[0][1], part[-1][2],
                       " ".join(s[3] for s in part)))
        if j >= n:
            break
        i = max(j - c["CHUNK_OVERLAP"], i + 1)
    return chunks


def build_chunks(conn, cfg):
    ver = {**CHUNK_DEFAULTS, **cfg}["CHUNKING_VER"]
    eps = conn.execute(
        """SELECT e.id, e.name FROM episodes e
           WHERE e.status = 'loaded'
             AND NOT EXISTS (SELECT 1 FROM chunks c
                             WHERE c.episode_id = e.id AND c.chunking_ver = %s)""",
        (ver,)).fetchall()
    for ep_id, name in eps:
        if stop:
            break
        segs = conn.execute(
            "SELECT idx, start_s, end_s, text FROM segments WHERE episode_id = %s ORDER BY idx",
            (ep_id,)).fetchall()
        chunks = make_chunks(segs, cfg)
        with conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO chunks (episode_id, idx_start, idx_end, start_s, end_s,
                                           text, text_tsv, chunking_ver)
                       VALUES (%s, %s, %s, %s, %s, %s, to_tsvector('simple', %s), %s)
                       ON CONFLICT DO NOTHING""",
                    [(ep_id, a, b, s, e, t, t, ver) for a, b, s, e, t in chunks])
        print(f"[embed] {name}: {len(chunks)} chunks créés")


def tei_embed(url, texts):
    """Appelle TEI /embed. Passages : pas de préfixe pour e5-instruct."""
    req = urllib.request.Request(
        f"{url.rstrip('/')}/embed",
        data=json.dumps({"inputs": texts, "normalize": True, "truncate": True}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def embed_pending(conn, url, batch, model):
    """Calcule les embeddings manquants, par lots."""
    total = 0
    while not stop:
        rows = conn.execute(
            "SELECT id, text FROM chunks WHERE embedding IS NULL ORDER BY id LIMIT %s",
            (batch,)).fetchall()
        if not rows:
            break
        vecs = tei_embed(url, [r[1] for r in rows])
        with conn.transaction():
            for (cid, _), v in zip(rows, vecs):
                conn.execute(
                    """UPDATE chunks SET embedding = %s::vector,
                              embedding_model = %s, embedded_at = now()
                       WHERE id = %s""",
                    ("[" + ",".join(map(str, v)) + "]", model, cid))
        total += len(rows)
    if total:
        print(f"[embed] {total} chunk(s) vectorisé(s)")


def run_embedding_job(conn, cfg, url, batch):
    model = {**CHUNK_DEFAULTS, **cfg}["EMBED_MODEL"]
    try:
        build_chunks(conn, cfg)
        embed_pending(conn, url, batch, model)
    except (OSError, ValueError) as e:      # TEI éteint, en chargement, réponse invalide
        print(f"[embed] service indisponible, nouvel essai au prochain cycle : {e}",
              file=sys.stderr)
    except (psycopg.OperationalError, psycopg.InterfaceError):
        raise                                # géré par la boucle principale
    except Exception:
        traceback.print_exc()                # un bug du job ne doit pas tuer la transcription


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

    meta = export.read_meta(stem, dirs["meta"])
    if not meta:
        print(f"[warn] {stem}: aucune métadonnée", file=sys.stderr)
    n = export.load_episode(conn, tr_path, meta)
    print(f"[done] {stem}: {n} segments en base")

    if delete_wav:
        wav_path.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, default="/app/config/config.yaml")
    p.add_argument("--data", type=Path, default="/app/data/audio")
    p.add_argument("--dsn", default=None, help="sinon variable DATABASE_URL")
    p.add_argument("--interval", type=int, default=30, help="secondes entre deux scans")
    p.add_argument("--settle", type=int, default=120,
                   help="âge minimal (s) d'un WAV avant traitement")
    p.add_argument("--once", action="store_true", help="un seul passage puis quitte")
    p.add_argument("--delete-wav", action="store_true",
                   help="supprime le WAV une fois chargé en base")
    p.add_argument("--embed-url", default=os.environ.get("EMBED_URL", "http://embed:80"))
    p.add_argument("--embed-batch", type=int, default=16)
    p.add_argument("--no-embed", action="store_true", help="désactive le job d'embedding")
    args = p.parse_args()

    dsn = args.dsn or os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DSN manquant : --dsn ou variable DATABASE_URL")

    if not download_model.ensure_model():
        sys.exit("[worker] modèle indisponible dans /app/model, arrêt.")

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
            with psycopg.connect(dsn, autocommit = True) as conn:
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
                    except (psycopg.OperationalError, psycopg.InterfaceError):
                        raise
                    except Exception as e:
                        traceback.print_exc()
                        (dirs["failed"] / f"{stem}.txt").write_text(str(e))
                        print(f"[ERREUR] {stem}: {e} (marqué en échec)", file=sys.stderr)
                if not stop and not args.no_embed:
                    run_embedding_job(conn, cfg, args.embed_url, args.embed_batch)
        except (psycopg.OperationalError, psycopg.InterfaceError) as e:
            print(f"[worker] base indisponible, nouvelle tentative : {e}", file=sys.stderr)



        if args.once:
            break
        for _ in range(args.interval):          # attente interruptible
            if stop:
                break
            time.sleep(1)

    print("[worker] arrêté")


if __name__ == "__main__":
    main()