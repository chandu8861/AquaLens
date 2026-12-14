from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'aqualens.db').as_posix()}"
    aqualens_master_key: str = ""
    aqualens_jwt_secret: str = "change-this-local-dev-secret-at-least-32-chars"
    backend_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_origin: str = "http://localhost:5173"
    water_potability_url: str = ""

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.backend_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
