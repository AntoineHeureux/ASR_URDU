#!/usr/bin/env python3
"""transcribe.py : WAV + segments VAD -> transcription JSON avec timestamps absolus."""
import os
import argparse
import json
import sys
import time
from pathlib import Path
import soundfile as sf
import torch
import yaml
from espnet2.bin.asr_inference import Speech2Text

def load_model(cfg, hf=False):
    """Charge le modèle une seule fois."""
    device = "cpu"
    torch.set_num_threads(int(cfg.get("NUM_THREADS", os.cpu_count())))
    print(f"[init] device={device}")

    return Speech2Text.from_pretrained(
        asr_train_config=cfg["MODEL_CONFIG"],
        asr_model_file=cfg['MODEL_PATH'],
        device=device,
        beam_size=cfg["BEAM_SIZE"],
        ctc_weight=cfg["CTC_WEIGHT"],
        nbest=1,
        quantize_asr_model=True,
    )

def transcribe_file(stem, wav_dir, seg_dir, out_dir, s2t, sr_target):
    out_path = out_dir / f"{stem}.json"
    if out_path.exists() and out_path.stat().st_size > 0:
        print(f"[skip] {stem}")
        return True

    wav_path = wav_dir / f"{stem}.wav"
    seg_path = seg_dir / f"{stem}.json"
    if not wav_path.exists() or not seg_path.exists():
        print(f"[ERREUR] {stem}: wav ou segments manquant", file=sys.stderr)
        return False

    wav, sr = sf.read(str(wav_path), dtype="float32")
    if sr != sr_target or wav.ndim != 1:
        print(f"[ERREUR] {stem}: attendu mono {sr_target} Hz", file=sys.stderr)
        return False

    segments = json.loads(seg_path.read_text())
    results, n_err = [], 0
    t0 = time.time()

    for i, seg in enumerate(segments):
        chunk = wav[int(seg["start"] * sr):int(seg["end"] * sr)]
        try:
            text, _, _, hyp = s2t(chunk)[0]
            score = float(hyp.score)
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            print(f"[warn] {stem} seg {i}: OOM, segment ignoré", file=sys.stderr)
            n_err += 1
            continue
        except Exception as e:
            print(f"[warn] {stem} seg {i}: {e}", file=sys.stderr)
            n_err += 1
            continue

        text = text.strip()
        if text:
            results.append({
                "start": seg["start"],   # secondes absolues dans l'épisode
                "end": seg["end"],
                "text": text,
                "score": round(score, 3),
            })

        if (i + 1) % 20 == 0:
            print(f"  {stem}: {i + 1}/{len(segments)}")

    if segments and n_err / len(segments) > 0.1:
        print(f"[ERREUR] {stem}: trop d'erreurs ({n_err})", file=sys.stderr)
        return False   # avant d'écrire le JSON
    
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    tmp.rename(out_path)

    audio_dur = len(wav) / sr
    rtf = (time.time() - t0) / audio_dur
    print(f"[ok] {stem}: {len(results)}/{len(segments)} segments, "
          f"{n_err} erreurs, RTF={rtf:.3f}")
    return True

def main():
    p = argparse.ArgumentParser()
    p.add_argument("-i", "--input", nargs="?", type=Path, default="/app/data/audio/wav",
                   help="fichier .wav ou dossier (défaut: /ap/data/audio/wav)")
    p.add_argument("--seg-dir", type=Path, default="/app/data/audio/segments")
    p.add_argument("--out-dir", type=Path, default="/app/data/audio/transcripts")
    p.add_argument("--config", type=Path, default="/app/config/config.yaml")
    args = p.parse_args()

    cfg = yaml.safe_load(args.config.read_text())
    s2t = load_model(cfg)

    if args.input.is_dir():
        wav_dir, stems = args.input, sorted(f.stem for f in args.input.glob("*.wav"))
    else:
        wav_dir, stems = args.input.parent, [args.input.stem]

    failed = [s for s in stems
              if not transcribe_file(s, wav_dir, args.seg_dir, args.out_dir,
                                     s2t, cfg["SAMPLE_RATE"])]
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()