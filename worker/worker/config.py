from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Reads configuration from environment variables (or the repo-root .env file)."""

    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    postgres_dsn: str = "postgresql://aml:aml@localhost:5432/aml"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "amlpassword"
    data_dir: str = "../data"


settings = Settings()
