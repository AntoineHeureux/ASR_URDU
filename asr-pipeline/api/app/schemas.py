from pydantic import BaseModel
from datetime import datetime

class SearchSegments(BaseModel):
    id: int
    episode_id: int
    idx: int
    start_s: float
    end_s: float
    text: str
    score: float
    source: str
    aired_at: datetime

class SearchResponse(BaseModel):
    items: list[SearchSegments]
    limit: int
    offset: int
