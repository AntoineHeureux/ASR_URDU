from fastapi import APIRouter, Depends
from db import get_conn

router = APIRouter()

@router.get("/sources")
def list_sources(conn=Depends(get_conn)):
    """Return distinct channel names from episodes table."""
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT channel FROM episodes WHERE channel IS NOT NULL ORDER BY channel")
        rows = cur.fetchall()
    return [row["channel"] for row in rows]