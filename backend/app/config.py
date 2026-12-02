from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./pillpal.db"
    supabase_url: str = ""
    supabase_jwt_secret: str = ""  # legacy HS256 projects only
    cors_origins: list[str] = ["http://localhost:5173"]
    # A dose still not taken this many minutes after its time counts as missed.
    missed_after_minutes: int = 60
    # LOCAL DEMOS ONLY: lets the sign-in form use built-in demo accounts without Supabase.
    # Tokens are signed with SUPABASE_JWT_SECRET. Never enable on a real deployment.
    dev_login: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
