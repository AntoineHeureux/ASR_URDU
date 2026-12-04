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

# api/app/schemas.py  (ajouts)
from typing import Literal, Optional

from pydantic import BaseModel, Field

SourceFilter = Literal["all", "radio", "tv"]


# ---------- Requêtes ----------

class RagSearchRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    limit: int = Field(6, ge=1, le=20)
    source: SourceFilter = "all"


class RagAnswerRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    limit: int = Field(6, ge=1, le=12, description="Nombre de chunks récupérés avant le budget de contexte")
    source: SourceFilter = "all"


# ---------- Réponses ----------

class RagChunk(BaseModel):
    chunk_id: int
    episode_id: int
    idx_start: int
    idx_end: int
    start_s: float
    end_s: float
    text: str
    source: str
    score: float
    vec_rank: Optional[int] = None   # rang dans la recherche vectorielle (debug)
    lex_rank: Optional[int] = None   # rang dans la recherche lexicale (debug)


class RagSearchResponse(BaseModel):
    items: list[RagChunk]
    question: str
    limit: int


class RagSource(BaseModel):
    ref: int                         # numéro [n] utilisé dans le texte de la réponse
    episode_id: int
    start_s: float
    end_s: float
    text: str
    score: Optional[float] = None
    cited: bool                      # True si le LLM a cité ce numéro


class RagAnswerResponse(BaseModel):
    answer: str
    sources: list[RagSource]
    model: Optional[str] = None      # None quand aucun extrait n'a été trouvé