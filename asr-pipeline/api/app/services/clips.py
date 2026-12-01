import hashlib, logging, os, subprocess, threading
from pathlib import Path
from fastapi import HTTPException
from app.config import audio_settings

log = logging.getLogger(__name__)
_sem = threading.BoundedSemaphore(2)   # max 2 ffmpeg simultanés sur une petite VM

def resolve_source(rel_path: str) -> Path:
    root = Path(audio_settings.audio_root).resolve()
    audio_name  = Path(rel_path).with_suffix(".wav")
    p = (root / audio_name).resolve()
    
    print(f"resolve_source: root={root}, rel_path={rel_path}, audio_name={audio_name}, p={p}")

    if not p.is_relative_to(root) or not p.is_file():
        raise HTTPException(404, "Audio file not found")
    return p