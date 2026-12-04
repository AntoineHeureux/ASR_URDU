# api/app/routers/rag.py
import logging

from fastapi import APIRouter, HTTPException

from schemas import (
    RagAnswerRequest,
    RagAnswerResponse,
    RagSearchRequest,
    RagSearchResponse,
)
from services import embed, llm, retrieval

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/rag", tags=["rag"])


async def _retrieve(question: str, limit: int, source: str) -> list[dict]:
    try:
        return await retrieval.search(question, limit=limit, source=source)
    except embed.EmbedError as e:
        log.warning("Embedding indisponible : %s", e)
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/search", response_model=RagSearchResponse)
async def rag_search(body: RagSearchRequest):
    items = await _retrieve(body.question, body.limit, body.source)
    return RagSearchResponse(items=items, question=body.question, limit=body.limit)


@router.post("/answer", response_model=RagAnswerResponse)
async def rag_answer(body: RagAnswerRequest):
    chunks = await _retrieve(body.question, body.limit, body.source)
    try:
        return await llm.answer(body.question, chunks)
    except llm.LLMError as e:
        log.error("Erreur LLM : %s", e)
        raise HTTPException(status_code=502, detail=str(e))