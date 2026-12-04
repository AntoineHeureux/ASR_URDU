from datetime import datetime
from fastapi import APIRouter, Depends, Query
from db import get_conn
from schemas import SearchResponse
from services import search as svc

router = APIRouter()

@router.get("/search", response_model=SearchResponse)
def search(q: str = Query(min_length=1, max_length=200),
           source: str | None = None,
           date_from: datetime | None = None,
           date_to: datetime | None = None,
           limit: int = Query(20, ge=1, le=100),
           offset: int = Query(0, ge=0),
           conn=Depends(get_conn)):
       return svc.search_segments(conn, q, source, date_from, date_to, limit, offset)