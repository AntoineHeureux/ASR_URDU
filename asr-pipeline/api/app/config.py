from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str = "postgresql://ADMIN:ADMIN@127.0.0.1:5432/db"
    cors_origins: list[str] = ["http://localhost:5173"]
    audio_root: str = "/data/audio"
    clip_cache_dir: str = "/data/clip_cache"

class ClipSettings(BaseSettings):
    audio_root: str = "/home/antoinelheureux/Documents/ASR_URDU/asr-pipeline/data/audio/wav" #"/data/audio"

settings = Settings()
audio_settings = ClipSettings()