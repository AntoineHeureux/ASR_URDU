# api/app/routers/recorder.py
"""État du recorder, dérivé de la table `sources` et des WAV produits.

Le recorder écoute `sources` : une source `enabled` doit être enregistrée.
- total     : nombre de lignes dans `sources`
- recording : nombre de sources `enabled` (enregistrements demandés)
- paused    : nombre de sources désactivées
- late      : sources `enabled` dont le dernier WAV est trop ancien
- sources   : état détaillé par source
"""
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends

from config import audio_settings
from db import get_conn
from schemas import RecorderStatusOut

log = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/recorder", tags=["recorder"])

# Segments de 10 s : au-delà de 3 min sans nouveau fichier, la source est en retard.
LATE_AFTER = timedelta(minutes=3)


def _latest_segments(audio_root: Path) -> dict[str, datetime]:
    """Dernier mtime des WAV par slug (comparaison insensible à la casse)."""
    latest: dict[str, datetime] = {}
    root = Path(audio_root)
    if not root.is_dir():
        return latest
    for path in root.glob("*.wav"):
        slug = path.stem.split("_", 1)[0].lower()
        try:
            mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        except OSError:
            continue
        current = latest.get(slug)
        if current is None or mtime > current:
            latest[slug] = mtime
    return latest


@router.get("/status", response_model=RecorderStatusOut)
def get_recorder_status(conn=Depends(get_conn)):
    rows = conn.execute(
        "SELECT slug, name, enabled FROM sources ORDER BY slug"
    ).fetchall()

    try:
        latest = _latest_segments(audio_settings.audio_root)
    except Exception as exc:  # disque indisponible : on ne casse pas l'endpoint
        log.warning("lecture du dossier audio impossible : %s", exc)
        latest = {}

    now = datetime.now(timezone.utc)

    total = len(rows)
    recording = paused = late = 0
    sources = []

    for row in rows:
        slug = row["slug"]
        name = row["name"]
        last_segment_at = latest.get(slug.lower())

        if not row["enabled"]:
            status = "paused"
            paused += 1
        elif last_segment_at is None or now - last_segment_at > LATE_AFTER:
            status = "late"
            recording += 1       # l'enregistrement est demandé
            late += 1
        else:
            status = "recording"
            recording += 1

        sources.append(
            {
                "slug": slug,
                "name": name,
                "status": status,
                "last_segment_at": last_segment_at,
            }
        )

    return {
        "total": total,
        "recording": recording,
        "paused": paused,
        "late": late,
        "unreachable": False,
        "sources": sources,
    }
