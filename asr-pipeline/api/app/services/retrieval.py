# api/app/services/retrieval.py
import os
import re

from starlette.concurrency import run_in_threadpool

from db import pool
from services.embed import embed_query

CANDIDATES = int(os.getenv("RAG_CANDIDATES", "20"))
RRF_K = int(os.getenv("RAG_RRF_K", "60"))
MIN_SIM = float(os.getenv("RAG_MIN_SIM", "0.0"))
HNSW_EF_SEARCH = int(os.getenv("RAG_HNSW_EF_SEARCH", "100"))
TS_CONFIG = os.getenv("RAG_TS_CONFIG", "simple")   # identique à celle de text_tsv dans export.py

# À ADAPTER à ton schéma réel (voir les requêtes psql ci-dessus)
COLS = ("c.id, c.episode_id, c.idx_start, c.idx_end, c.start_s, c.end_s, c.text, "
        "COALESCE(e.channel, '') AS source")

VECTOR_SQL = f"""
SELECT {COLS}, 1 - (c.embedding <=> %(vec)s::vector) AS sim
FROM chunks c
JOIN episodes e ON e.id = c.episode_id
WHERE c.embedding IS NOT NULL
  AND (%(source)s::text IS NULL OR e.channel = %(source)s)
ORDER BY c.embedding <=> %(vec)s::vector
LIMIT %(n)s
"""

LEXICAL_SQL = f"""
WITH q AS (SELECT to_tsquery('{TS_CONFIG}', %(tsq)s) AS tsq)
SELECT {COLS}, ts_rank_cd(c.text_tsv, q.tsq) AS rank
FROM chunks c
JOIN episodes e ON e.id = c.episode_id
CROSS JOIN q
WHERE c.text_tsv @@ q.tsq
  AND (%(source)s::text IS NULL OR e.channel = %(source)s)
ORDER BY rank DESC
LIMIT %(n)s
"""


def _vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def _or_tsquery(question: str) -> str | None:
    tokens = {t.lower() for t in re.findall(r"\w+", question) if len(t) > 2}
    return " | ".join(sorted(tokens)) or None


def _db_search(vec: list[float], question: str, source: str | None):
    """Connexion prise uniquement le temps du SQL (pas pendant l'embedding ni le LLM).
    Le pool configure déjà row_factory=dict_row."""
    tsq = _or_tsquery(question)
    with pool.connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(f"SET LOCAL hnsw.ef_search = {int(HNSW_EF_SEARCH)}")
                cur.execute(VECTOR_SQL, {"vec": _vector_literal(vec), "source": source, "n": CANDIDATES})
                vector_hits = [h for h in cur.fetchall() if h["sim"] >= MIN_SIM]

                lexical_hits = []
                if tsq:
                    cur.execute(LEXICAL_SQL, {"tsq": tsq, "source": source, "n": CANDIDATES})
                    lexical_hits = cur.fetchall()
    return vector_hits, lexical_hits


def _rrf(vector_hits: list[dict], lexical_hits: list[dict]) -> list[dict]:
    fused: dict[int, dict] = {}
    for name, hits in (("vec", vector_hits), ("lex", lexical_hits)):
        for rank, h in enumerate(hits, start=1):
            item = fused.setdefault(h["id"], {**h, "score": 0.0, "vec_rank": None, "lex_rank": None})
            item["score"] += 1.0 / (RRF_K + rank)
            item[f"{name}_rank"] = rank
    return sorted(fused.values(), key=lambda x: x["score"], reverse=True)


def _drop_overlaps(items: list[dict]) -> list[dict]:
    kept: list[dict] = []
    for it in items:
        overlaps = any(
            k["episode_id"] == it["episode_id"]
            and it["idx_start"] <= k["idx_end"]
            and k["idx_start"] <= it["idx_end"]
            for k in kept
        )
        if not overlaps:
            kept.append(it)
    return kept


async def search(question: str, limit: int = 6, source: str | None = None) -> list[dict]:
    source = None if source in (None, "all") else source

    vec = await embed_query(question)                                   # HTTP async
    vector_hits, lexical_hits = await run_in_threadpool(                # SQL sync, dans un thread
        _db_search, vec, question, source
    )

    fused = _drop_overlaps(_rrf(vector_hits, lexical_hits))
    return [
        {
            "chunk_id": it["id"],
            "episode_id": it["episode_id"],
            "idx_start": it["idx_start"],
            "idx_end": it["idx_end"],
            "start_s": it["start_s"],
            "end_s": it["end_s"],
            "text": it["text"],
            "source": it["source"],
            "score": round(it["score"], 5),
            "vec_rank": it["vec_rank"],
            "lex_rank": it["lex_rank"],
        }
        for it in fused[:limit]
    ]