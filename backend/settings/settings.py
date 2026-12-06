import os

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr, ValidationError, field_validator, model_validator
from sqlalchemy import URL

class Setting(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore", env_file_encoding="utf-8")

    # AI settings
    ANTHROPIC_API_KEY: SecretStr | None = None

    ## Langsmith Config (optional: leave tracing off to run without LangSmith)
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "mine-yara"
    # Only needed outside the default US region, e.g. https://eu.api.smith.langchain.com
    langsmith_endpoint: str | None = None

    #BD configurations
    DB_NAME: str
    DB_HOST: str
    DB_PORT: int = 5432
    DB_USERNAME: SecretStr
    DB_PASSWORD: SecretStr

    @property
    def database_url(self) -> URL:
        """Connection URL for SQLAlchemy (PostgreSQL through the psycopg driver)."""
        return URL.create(
            "postgresql+psycopg",
            username=self.DB_USERNAME.get_secret_value(),
            password=self.DB_PASSWORD.get_secret_value() or None,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )

    #API Process
    # Secret that signs the login tokens. Changing it logs every user out.
    API_AUTH_KEY: SecretStr
    LOCALHOST_API: str
    # How long a login token stays valid (default: 24 hours).
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

settings = Setting()


def configure_langsmith() -> None:
    """Hand the LangSmith settings to LangChain/LangGraph.

    They read LANGSMITH_* from the process environment, but pydantic-settings only loads
    the .env file into `settings`, so the values are copied over here. With tracing on,
    every graph run, node and model call is traced automatically; no decorators needed.
    """
    if not settings.langsmith_tracing:
        os.environ["LANGSMITH_TRACING"] = "false"
        return
    if settings.langsmith_api_key is None or not settings.langsmith_api_key.get_secret_value():
        raise RuntimeError("LANGSMITH_TRACING is true but LANGSMITH_API_KEY is not set in the .env file")
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    if settings.langsmith_endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint


configure_langsmith()
