from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import db
from config import settings
from routers import search, audio, rag, sources, source_management, recorder
from services import embed

asynccontextmanager
async def lifespan(app: FastAPI):
    db.pool.open()
    yield
    await embed.close_client()           # + fermeture du client httpx
    db.pool.close()

app = FastAPI(title="ASR Search API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                   allow_methods=["GET", "POST"], allow_headers=["*"])   # + POST

app.include_router(search.router)
app.include_router(audio.router)
app.include_router(rag.router)
app.include_router(sources.router)
app.include_router(source_management.router)
app.include_router(recorder.router)

@app.get("/health")
def health():
    return {"status": "ok"}