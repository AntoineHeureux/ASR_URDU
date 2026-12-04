# api/app/config.py
from pydantic_settings import BaseSettings
from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv(".env")          # override=False : les variables déjà définies gagnent

class Settings(BaseSettings):
    database_url: str = os.getenv("DATABASE_URL")
    cors_origins: list[str] = ["http://localhost:5173"]
    audio_root: str = "/app/data/audio/wav"
    clip_cache_dir: str = "/data/clip_cache"

class ClipSettings(BaseSettings):
    audio_root: str = "/app/data/audio/wav"

settings = Settings()
audio_settings = ClipSettings()