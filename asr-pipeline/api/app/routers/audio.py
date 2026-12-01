# routers/audio.py
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from app.db import get_conn
from app.services.clips import resolve_source
from pathlib import Path

router = APIRouter()

@router.get("/audio/{recording_id}")
def audio(recording_id: int, conn=Depends(get_conn)):
    req = "SELECT name FROM episodes e JOIN segments s ON e.id = s.id WHERE s.id = %s"
    row = conn.execute(req, (recording_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Recording not found")
    
    path = resolve_source(row["name"])
    return FileResponse(path, media_type="audio/wav",
                        headers={"Cache-Control": "public, max-age=86400"})