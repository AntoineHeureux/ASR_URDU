# routers/audio.py
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from db import get_conn
from services.clips import resolve_source

router = APIRouter()

@router.get("/audio/{episode_id}")
def audio(episode_id: int, conn=Depends(get_conn)):
    req = "SELECT name FROM episodes WHERE id = %s"
    row = conn.execute(req, (episode_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Recording not found")
    
    path = resolve_source(row["name"])
    return FileResponse(path, media_type="audio/wav",
                        headers={"Cache-Control": "public, max-age=86400"})