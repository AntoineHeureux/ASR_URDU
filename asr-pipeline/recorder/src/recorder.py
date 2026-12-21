#!/usr/bin/env python3
"""record.py : flux radio/TV en direct (table `sources`) -> WAV 16 kHz mono découpés par minutes.

La table `sources` est l'état voulu ; LISTEN/NOTIFY déclenche la réconciliation
avec les processus ffmpeg en cours (ajout, suppression, changement d'URL).
"""
import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import psycopg

from export import init_db

CHANNEL = "sources_changed"
RESYNC_EVERY = 60   # filet de sécurité si une notification est perdue (secondes)
POLL = 2            # durée max d'une attente de notification (secondes)


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def build_cmd(url, outdir, slug, sr, seg_s):
    pattern = str(outdir / f"{slug}_%Y%m%d_%H%M%S.wav")
    return [
        "ffmpeg", "-loglevel", "warning", "-nostdin",
        "-reconnect", "1", "-reconnect_streamed", "1",
        "-reconnect_delay_max", "10",            # flux HTTP/HLS
        "-i", url,
        "-vn", "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le",
        "-f", "segment",
        "-segment_time", str(seg_s),
        "-segment_atclocktime", "1",             # coupe à l'heure pile
        "-segment_format", "wav",
        "-strftime", "1", "-reset_timestamps", "1",
        pattern,
    ]


def load_sources(dsn):
    """Retourne {slug: url} pour les sources actives."""
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        rows = conn.execute("SELECT slug, url FROM sources WHERE enabled").fetchall()
    return dict(rows)


def terminate_all(procs, timeout=15):
    """SIGTERM à tous, puis attente (ffmpeg finalise le WAV), kill en dernier recours."""
    procs = [p for p in procs if p is not None and p.poll() is None]
    for p in procs:
        p.terminate()
    deadline = time.time() + timeout
    for p in procs:
        try:
            p.wait(timeout=max(0.1, deadline - time.time()))
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def reconcile(state, wanted):
    """Aligne `state` (processus en cours) sur `wanted` (table sources)."""
    gone = [s for s, st in state.items()
            if s not in wanted or st["url"] != wanted[s]]
    terminate_all([state[s]["proc"] for s in gone])
    for s in gone:
        log(f"[info] {s} arrêté (supprimé, désactivé ou URL modifiée)")
        del state[s]
    for slug, url in wanted.items():
        if slug not in state:
            log(f"[info] {slug} ajouté")
            state[slug] = {"url": url, "proc": None, "backoff": 5,
                           "started": 0.0, "retry_at": 0.0}


def supervise(state, outdir, sr, seg_s):
    """Lance ou relance les ffmpeg qui ne tournent pas (avec backoff)."""
    now = time.time()
    for slug, st in state.items():
        proc = st["proc"]
        if proc is not None and proc.poll() is None:
            continue                               # tourne toujours
        if proc is not None:                       # ffmpeg s'est arrêté
            ran = now - st["started"]
            st["backoff"] = 5 if ran > 60 else min(st["backoff"] * 2, 60)
            log(f"[warn] {slug} arrêté (code {proc.returncode}), "
                f"relance dans {st['backoff']} s")
            st["proc"] = None
            st["retry_at"] = now + st["backoff"]
        if now >= st["retry_at"]:
            st["proc"] = subprocess.Popen(build_cmd(st["url"], outdir, slug, sr, seg_s))
            st["started"] = now
            log(f"[ok] {slug} : enregistrement démarré")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--outdir", type=Path, default="/app/data/audio/wav")
    p.add_argument("--dsn", default=os.environ.get("DATABASE_URL"),
                   help="chaîne de connexion (défaut : variable DATABASE_URL)")
    p.add_argument("--sample-rate", type=int,
                   default=int(os.environ.get("SAMPLE_RATE", 16000)))
    p.add_argument("--segment-seconds", type=int,
                   default=int(os.environ.get("SEGMENT_SECONDS", 60)))
    args = p.parse_args()
    if not args.dsn:
        sys.exit("DATABASE_URL manquant (ou utiliser --dsn)")
    args.outdir.mkdir(parents=True, exist_ok=True)

    # signaux installés avant l'init pour que docker stop interrompe l'attente de la base
    stop = False

    def handle(sig, frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, handle)
    signal.signal(signal.SIGTERM, handle)

    # 1. schéma : la base peut ne pas être prête au démarrage
    while not stop:
        try:
            init_db(args.dsn)
            log("[ok] schéma `sources` à jour")
            break
        except psycopg.Error as e:
            log(f"[warn] init base impossible ({e}), nouvel essai dans 5 s")
            time.sleep(5)

    state = {}            # slug -> {url, proc, backoff, started, retry_at}
    listen_conn = None
    dirty = True          # True = relire la table au prochain tour
    last_sync = 0.0

    while not stop:
        # 2. (re)connexion LISTEN : si la base tombe, les enregistrements continuent
        if listen_conn is None:
            try:
                listen_conn = psycopg.connect(args.dsn, autocommit=True, connect_timeout=5)
                listen_conn.execute(f"LISTEN {CHANNEL}")
                dirty = True    # des notifications ont pu être manquées pendant la coupure
            except psycopg.Error as e:
                log(f"[warn] connexion LISTEN impossible : {e}")
                listen_conn = None

        # 3. attente de notifications (≈ POLL s max) ou simple pause
        if listen_conn is not None:
            try:
                for _ in listen_conn.notifies(timeout=POLL):
                    dirty = True
            except psycopg.Error as e:
                log(f"[warn] connexion LISTEN perdue : {e}")
                listen_conn.close()
                listen_conn = None
        else:
            time.sleep(POLL)

        # 4. réconciliation table -> processus
        if dirty or time.time() - last_sync > RESYNC_EVERY:
            try:
                reconcile(state, load_sources(args.dsn))
                dirty = False
            except psycopg.Error as e:
                log(f"[warn] lecture de sources impossible : {e}")
            last_sync = time.time()

        # 5. relance des ffmpeg tombés
        supervise(state, args.outdir, args.sample_rate, args.segment_seconds)

    # arrêt propre : ffmpeg finalise le WAV en cours
    if listen_conn is not None:
        listen_conn.close()
    terminate_all([st["proc"] for st in state.values()])


if __name__ == "__main__":
    main()