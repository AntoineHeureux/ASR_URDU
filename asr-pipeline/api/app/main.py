from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app import db
from app.config import settings
from app.routers import search, audio

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.pool.open()
    yield
    db.pool.close()

app = FastAPI(title="ASR Search API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                   allow_methods=["GET"], allow_headers=["*"])
# app.include_router(sources.router)
app.include_router(search.router)
app.include_router(audio.router)

@app.get("/health")
def health():
    return {"status": "ok"}