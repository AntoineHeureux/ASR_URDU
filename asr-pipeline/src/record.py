#!/usr/bin/env python3
"""record.py : flux radio/TV en direct -> WAV 16 kHz mono découpés par heure."""
import argparse
import signal
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path("/workspace/asr-pipeline")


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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, default=ROOT / "streams.yaml")
    p.add_argument("--outdir", type=Path, default=ROOT / "data/wav")
    args = p.parse_args()

    cfg = yaml.safe_load(args.config.read_text())
    args.outdir.mkdir(parents=True, exist_ok=True)

    # état par flux : process, délai avant relance, heure de lancement
    state = {s["slug"]: {"cfg": s, "proc": None, "backoff": 5, "started": 0.0}
             for s in cfg["streams"]}

    stop = False
    def handle(sig, frame):
        nonlocal stop
        stop = True
    signal.signal(signal.SIGINT, handle)
    signal.signal(signal.SIGTERM, handle)

    while not stop:
        for slug, st in state.items():
            proc = st["proc"]
            if proc is not None and proc.poll() is None:
                continue                           # tourne toujours
            if proc is not None:                   # ffmpeg s'est arrêté
                ran = time.time() - st["started"]
                st["backoff"] = 5 if ran > 60 else min(st["backoff"] * 2, 60)
                print(f"[warn] {slug} arrêté (code {proc.returncode}), "
                      f"relance dans {st['backoff']} s", file=sys.stderr)
                st["proc"] = None
                st["retry_at"] = time.time() + st["backoff"]
            if time.time() >= st.get("retry_at", 0):
                cmd = build_cmd(st["cfg"]["url"], args.outdir, slug,
                                cfg.get("sample_rate", 16000),
                                cfg.get("segment_seconds", 60))
                st["proc"] = subprocess.Popen(cmd)
                st["started"] = time.time()
                print(f"[ok] {slug} : enregistrement démarré")
        time.sleep(2)

    for st in state.values():                      # arrêt propre : ffmpeg finalise le WAV
        if st["proc"] and st["proc"].poll() is None:
            st["proc"].terminate()
    for st in state.values():
        if st["proc"]:
            st["proc"].wait(timeout=15)


if __name__ == "__main__":
    main()