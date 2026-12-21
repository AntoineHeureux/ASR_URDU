from pydantic import BaseModel
from datetime import datetime
from urllib.parse import urlparse
import re


SLUG_RE = re.compile(r"^[a-z0-9_-]+$")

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

from pydantic import BaseModel, Field, field_validator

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

# --------------------------------------------------------------------------- #
# Gestion des flux
# --------------------------------------------------------------------------- #
class SourceCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["radio", "tv"]
    url: str
    language: Optional[str] = Field(default=None, max_length=8)

    @field_validator("slug")
    @classmethod
    def check_slug(cls, v: str) -> str:
        if not SLUG_RE.match(v):
            raise ValueError("slug : minuscules, chiffres, '-' et '_' uniquement")
        return v

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str) -> str:
        u = urlparse(v)
        # http(s) seulement : évite que ffmpeg lise file://, concat:, etc.
        if u.scheme not in ("http", "https") or not u.netloc:
            raise ValueError("url : http:// ou https:// uniquement")
        return v


class SourceOut(BaseModel):
    id: int
    slug: str
    name: str
    kind: Literal["radio", "tv"]
    url: str
    language: Optional[str]
    enabled: bool
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------------- #
# État du recorder
# --------------------------------------------------------------------------- #
class RecorderSourceStatus(BaseModel):
    slug: str
    name: str
    status: Literal["recording", "paused", "late"]
    last_segment_at: Optional[datetime]


class RecorderStatusOut(BaseModel):
    total: int
    recording: int
    paused: int
    late: int
    unreachable: bool
    sources: list[RecorderSourceStatus]