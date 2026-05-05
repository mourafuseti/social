from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    secret_key: str = "change-this-secret-key-in-production"
    database_url: str = "sqlite+aiosqlite:///./social_osint.db"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:latest"
    mercadopago_access_token: str = ""
    mercadopago_public_key: str = ""
    app_url: str = "http://localhost:8000"
    twitter_bearer_token: str = ""
    instagram_session_id: str = ""
    youtube_api_key: str = ""
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days

    class Config:
        env_file = ".env"

@lru_cache()
def get_settings():
    return Settings()

settings = get_settings()
