#!/usr/bin/env python3
"""segment.py : WAV 16 kHz mono -> segments de parole (VAD Silero) en JSON."""
import argparse
import json
import math
import sys
from pathlib import Path
import soundfile as sf
import torch
import yaml
from silero_vad import load_silero_vad, get_speech_timestamps


def merge_and_split(ts, min_dur, max_dur, max_gap):
    """Fusionne les segments proches, découpe les trop longs, filtre les trop courts."""
    # 1) fusion si pause <= max_gap et segment fusionné <= max_dur
    merged = []
    for t in ts:
        if merged and t["start"] - merged[-1]["end"] <= max_gap \
                and t["end"] - merged[-1]["start"] <= max_dur:
            merged[-1]["end"] = t["end"]
        else:
            merged.append(dict(t))

    # 2) découpe en parts égales des segments > max_dur
    out = []
    for seg in merged:
        dur = seg["end"] - seg["start"]
        if dur <= max_dur:
            out.append(seg)
            continue
        n = math.ceil(dur / max_dur)
        step = dur / n
        for i in range(n):
            out.append({"start": seg["start"] + i * step,
                        "end": seg["start"] + (i + 1) * step})

    # 3) filtre des segments trop courts
    return [{"start": round(s["start"], 3), "end": round(s["end"], 3)}
            for s in out if s["end"] - s["start"] >= min_dur]


def segment_file(wav_path: Path, out_path: Path, model, cfg) -> bool:
    if out_path.exists() and out_path.stat().st_size > 0:
        print(f"[skip] {out_path.name}")
        return True

    sr_target = cfg["SAMPLE_RATE"]
    wav, sr = sf.read(str(wav_path), dtype="float32")
    if sr != sr_target or wav.ndim != 1:
        print(f"[ERREUR] {wav_path.name}: attendu mono {sr_target} Hz "
              f"(trouvé {sr} Hz, {wav.ndim} dim). Relance ingest.py.",
              file=sys.stderr)
        return False

    ts = get_speech_timestamps(
        torch.from_numpy(wav), model,
        sampling_rate=sr_target,
        return_seconds=True,
        threshold=cfg['THRESHOLD'],
        min_speech_duration_ms=cfg['MIN_SPEECH_DURATION_MS'],
        min_silence_duration_ms=cfg['MIN_SILENCE_DURATION_MS'],
        speech_pad_ms=cfg['SPEECH_PAD_MS'],
    )
    segs = merge_and_split(ts, cfg["MIN_AUDIO_DURATION"],
                           cfg["MAX_AUDIO_DURATION"],
                           cfg["MAX_SILENCE_SEGMENT"])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(segs, indent=1))
    tmp.rename(out_path)

    speech = sum(s["end"] - s["start"] for s in segs)
    print(f"[ok] {wav_path.name}: {len(segs)} segments, "
          f"{speech / 60:.1f} min de parole sur {len(wav) / sr / 60:.1f} min")
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-i", "--input", type=Path, help="fichier .wav ou dossier", default = "/app/data/audio/wav")
    p.add_argument("-o", "--outdir", type=Path, default=Path("/app/data/audio/segments"))
    p.add_argument("--config", type=Path, default="/app/config/config.yaml")
    args = p.parse_args()

    cfg = yaml.safe_load(args.config.read_text())
    model = load_silero_vad()   # chargé une seule fois

    files = (sorted(args.input.glob("*.wav")) if args.input.is_dir()
             else [args.input])
    failed = [f for f in files
              if not segment_file(f, args.outdir / f"{f.stem}.json", model, cfg)]
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()