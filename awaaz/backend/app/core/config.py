from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AWAAZ_", extra="ignore")

    database_url: str = "postgresql+psycopg://awaaz:awaaz-local-only@postgres:5432/awaaz"
    secret_key: str = Field(min_length=32)
    token_expiry_minutes: int = 60
    upload_dir: str = "/data/uploads"
    allowed_origins: str = "http://localhost:5173"
    demo_seed: bool = True
    max_upload_bytes: int = 12 * 1024 * 1024
    stt_provider: str = "none"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


settings = Settings()
