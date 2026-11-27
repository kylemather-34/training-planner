from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET = "dev-only-insecure-key-change-me"


class Settings(BaseSettings):
    # .env lives at the repo root; "../.env" covers running from backend/.
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: str = "dev"  # anything other than "dev" refuses to start with the default secret
    database_url: str = "postgresql+psycopg://runplanner:runplanner@localhost:5432/runplanner"
    cors_origins: list[str] = ["http://localhost:5173"]
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    secret_key: str = DEFAULT_SECRET
    strava_client_id: str = ""
    strava_client_secret: str = ""
    # Shared secret for the one-time webhook subscription handshake (see routes_webhook.py).
    # Not security-critical the way SECRET_KEY is - Strava doesn't sign webhook deliveries,
    # only this initial subscribe handshake - but override it in prod for good measure.
    strava_webhook_verify_token: str = "runplanner-dev-verify-token"

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, v: str) -> str:
        # Neon/Supabase hand out postgres:// URLs; SQLAlchemy needs the driver named.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix) :]
        return v


settings = Settings()
