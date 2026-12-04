# api/app/services/embed.py
import asyncio
import os

import httpx

TEI_URL = os.getenv("TEI_URL", "http://embed:80").rstrip("/")
EMBED_DIM = int(os.getenv("EMBED_DIM", "1024"))       # multilingual-e5-large-instruct
TIMEOUT_S = float(os.getenv("EMBED_TIMEOUT_S", "30"))
RETRIES = int(os.getenv("EMBED_RETRIES", "2"))
MAX_QUERY_CHARS = int(os.getenv("EMBED_MAX_QUERY_CHARS", "1000"))

# e5-instruct : l'instruction ne s'applique qu'aux REQUÊTES, jamais aux passages indexés.
QUERY_TASK = os.getenv(
    "EMBED_QUERY_TASK",
    "Given a question, retrieve transcript passages that answer the question",
)

_client: httpx.AsyncClient | None = None


class EmbedError(RuntimeError):
    """Service d'embedding indisponible ou réponse invalide (le router la convertit en HTTP 503)."""


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(base_url=TEI_URL, timeout=TIMEOUT_S)
    return _client


async def close_client() -> None:
    """À appeler à l'arrêt de l'application (lifespan FastAPI)."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def format_query(query: str) -> str:
    query = " ".join(query.split())[:MAX_QUERY_CHARS]
    return f"Instruct: {QUERY_TASK}\nQuery: {query}"


async def _post_embed(inputs: list[str]) -> list[list[float]]:
    last_err: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            resp = await _get_client().post(
                "/embed",
                json={"inputs": inputs, "normalize": True, "truncate": True},
            )
            resp.raise_for_status()
            vectors = resp.json()
            break
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            last_err = e
            # 4xx = requête invalide, inutile de réessayer
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code < 500:
                raise EmbedError(f"TEI a refusé la requête : {e.response.text[:200]}") from e
            if attempt < RETRIES:
                await asyncio.sleep(0.5 * (2**attempt))
    else:
        raise EmbedError(f"Service d'embedding injoignable ({TEI_URL}) : {last_err}") from last_err

    if not isinstance(vectors, list) or len(vectors) != len(inputs):
        raise EmbedError("Réponse TEI inattendue")
    for v in vectors:
        if len(v) != EMBED_DIM:
            raise EmbedError(
                f"Dimension {len(v)} reçue, {EMBED_DIM} attendue : "
                "le modèle TEI ne correspond pas à la colonne vector(1024)"
            )
    return vectors


async def embed_query(query: str) -> list[float]:
    """Embedding d'une question utilisateur (avec instruction e5)."""
    if not query.strip():
        raise EmbedError("Question vide")
    return (await _post_embed([format_query(query)]))[0]


async def embed_passages(texts: list[str]) -> list[list[float]]:
    """Embedding de passages (sans instruction). Pour tests ; le job d'indexation est dans worker.py."""
    return await _post_embed(texts)