from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Reads configuration from environment variables (or the repo-root .env file)."""

    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    postgres_dsn: str = "postgresql://aml:aml@localhost:5432/aml"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "amlpassword"
    # The web app's address, allowed to call the API from the browser.
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    schema_file: Path = REPO_ROOT / "infra" / "schema.sql"
    evaluation_file: Path = REPO_ROOT / "docs" / "evaluation.json"


settings = Settings()
