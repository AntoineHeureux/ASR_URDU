#!/usr/bin/env python3
"""ingest.py : audio/vidéo brut -> WAV mono 16 kHz PCM 16 bits."""

import os
import argparse
import subprocess
import sys
from pathlib import Path

EXTS = {".mp3", ".mp4", ".m4a", ".aac", ".ogg", ".opus", ".flac",
        ".wav", ".mkv", ".ts", ".webm", ".avi", ".mov"}

def convert(src: Path, dst: Path, sr: int = 16000) -> bool:
    """Convertit src en dst. Retourne True si OK."""
    if dst.exists() and dst.stat().st_size > 0:
        print(f"[skip] {dst.name}")
        return True

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".wav.part")  # écriture atomique
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(src),
        "-vn",                    # ignore la vidéo (TV)
        "-ac", "1",               # mono
        "-ar", str(sr),           # 16 kHz
        "-c:a", "pcm_s16le",      # PCM 16 bits
        "-f",
        "wav",
        str(tmp),                 # replacer nom par radio_%Y%m%d_%H%M%S.wav
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[ERREUR] {src.name}: {res.stderr.strip()}", file=sys.stderr)
        tmp.unlink(missing_ok=True)
        return False

    tmp.rename(dst)
    print(f"[ok] {src.name} -> {dst.name}")
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("input", type=Path, help="fichier ou dossier brut")
    p.add_argument("-o", "--outdir", type=Path, default=Path("/app/data/audio/wav"))
    p.add_argument("--sr", type=int, default=16000)
    args = p.parse_args()

    if args.input.is_dir():
        files = sorted(f for f in args.input.rglob("*")
                       if f.suffix.lower() in EXTS)
    else:
        files = [args.input]

    failed = [f for f in files
              if not convert(f, args.outdir / f"{f.stem}.wav", args.sr)]

    print(f"\n{len(files) - len(failed)}/{len(files)} fichiers convertis")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()