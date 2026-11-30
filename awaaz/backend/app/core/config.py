from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


DEMO_SECRET_KEY = "awaaz-demo-secret-key-change-me-2026"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AWAAZ_", extra="ignore")

    # Accept the Compose name and the plain DATABASE_URL used by Supabase/Vercel.
    database_url: str = Field(
        default="postgresql+psycopg://awaaz:awaaz-local-only@db:5432/awaaz",
        validation_alias=AliasChoices("AWAAZ_DATABASE_URL", "DATABASE_URL"),
    )
    secret_key: str = Field(default=DEMO_SECRET_KEY, min_length=32)
    token_expiry_minutes: int = 60
    upload_dir: str = "/data/uploads"
    allowed_origins: str = "http://localhost:8080"
    demo_seed: bool = True
    max_upload_bytes: int = 12 * 1024 * 1024
    stt_provider: str = "none"

    # Round 2 additions. Safe defaults mean no .env and no keys are required.
    demo_mode: bool = True
    upload_backend: str = "disk"
    openrouter_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("AWAAZ_OPENROUTER_API_KEY", "OPENROUTER_API_KEY"),
    )
    openrouter_model: str = Field(
        default="openai/gpt-4o-mini",
        validation_alias=AliasChoices("AWAAZ_OPENROUTER_MODEL", "OPENROUTER_MODEL"),
    )
    demo_center_lat: float = Field(
        default=21.1458,
        validation_alias=AliasChoices("AWAAZ_DEMO_CENTER_LAT", "DEMO_CENTER_LAT"),
    )
    demo_center_lng: float = Field(
        default=79.0882,
        validation_alias=AliasChoices("AWAAZ_DEMO_CENTER_LNG", "DEMO_CENTER_LNG"),
    )
    db_upload_max_bytes: int = 2 * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


settings = Settings()
