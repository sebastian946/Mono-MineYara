import os
from enum import Enum
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url


class Environment(str, Enum):
    development = "development"
    production = "production"


class Setting(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore", env_file_encoding="utf-8")

    # development shows the API docs at /docs; production hides them.
    ENVIRONMENT: Environment = Environment.development

    # AI settings
    ANTHROPIC_API_KEY: SecretStr | None = None
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    # Seconds one call to Claude may take before it is abandoned (it is retried LLM_MAX_RETRIES times).
    # Keep timeout x (retries + 1) under the app's AGENT_TIMEOUT_MS (src/lib/api.ts), or the app gives
    # up while the server keeps working.
    LLM_TIMEOUT_SECONDS: float = 75
    LLM_MAX_RETRIES: int = 1

    # RAG: embeddings come from Voyage AI. Without a key the agent answers without the knowledge base.
    VOYAGE_API_KEY: SecretStr | None = None
    VOYAGE_MODEL: str = "voyage-4"
    # How many knowledge-base fragments the agent receives with each request.
    RAG_TOP_K: int = 4

    ## Langsmith Config (optional: leave tracing off to run without LangSmith)
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "mine-yara"
    # Only needed outside the default US region, e.g. https://eu.api.smith.langchain.com
    langsmith_endpoint: str | None = None

    # Database. A managed PaaS gives one DATABASE_URL; locally the DB_* keys are used instead.
    DATABASE_URL: SecretStr | None = None
    DB_NAME: str | None = None
    DB_HOST: str | None = None
    DB_PORT: int = 5432
    DB_USERNAME: SecretStr | None = None
    DB_PASSWORD: SecretStr | None = None

    # API
    # Secret that signs the login tokens. Changing it logs every user out.
    API_AUTH_KEY: SecretStr = Field(min_length=32)
    # How long a login token stays valid (default: 24 hours).
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    # Browser origins allowed to call the API (comma-separated). The native app needs none.
    CORS_ORIGINS: str = ""

    # Abuse limits. Login and register limits are counted per server process.
    LOGIN_MAX_FAILURES: int = 5
    LOGIN_WINDOW_MINUTES: int = 15
    REGISTER_MAX_PER_HOUR: int = 10
    # Agent calls (analyses, plans, statements) one account may make in 24 hours: each one is billed.
    DAILY_AGENT_LIMIT: int = 30
    # Agent calls across every account in 24 hours: the ceiling on the daily bill, whatever
    # number of accounts someone creates. Past it the agent answers 503 until calls age out.
    GLOBAL_DAILY_AGENT_LIMIT: int = 1000
    # Agent calls running at once: per account, and in the whole process (each one holds a
    # server thread for up to LLM_TIMEOUT_SECONDS x (LLM_MAX_RETRIES + 1)).
    AGENT_CONCURRENCY_PER_ACCOUNT: int = 1
    AGENT_CONCURRENCY: int = 12
    MAX_STATEMENT_MB: int = 10
    # Largest JSON body any other route accepts.
    MAX_JSON_KB: int = 256

    # Email (password reset codes). RESEND_API_KEY sends through Resend's HTTP API; otherwise
    # SMTP_HOST sends over SMTP (any provider). With neither, development logs the email and
    # production sends nothing. EMAIL_FROM must be an address on a domain verified with the provider.
    RESEND_API_KEY: SecretStr | None = None
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    # 587 uses STARTTLS; set SMTP_SSL=true for providers that want TLS from the start (port 465).
    SMTP_SSL: bool = False
    EMAIL_FROM: str = "Yara <no-reply@example.com>"
    PASSWORD_RESET_CODE_MINUTES: int = 15
    PASSWORD_RESET_MAX_ATTEMPTS: int = 5
    PASSWORD_RESET_REQUESTS_PER_HOUR: int = 3

    @model_validator(mode="after")
    def check_database(self) -> Self:
        if self.DATABASE_URL is None and not (self.DB_NAME and self.DB_HOST and self.DB_USERNAME):
            raise ValueError("Set DATABASE_URL, or DB_NAME, DB_HOST, DB_USERNAME and DB_PASSWORD")
        return self

    @property
    def database_url(self) -> URL:
        """Connection URL for SQLAlchemy (PostgreSQL through the psycopg driver)."""
        if self.DATABASE_URL is not None:
            url = make_url(self.DATABASE_URL.get_secret_value())
            # PaaS providers hand out postgres:// or postgresql:// URLs; use the psycopg driver.
            if url.drivername in ("postgres", "postgresql"):
                url = url.set(drivername="postgresql+psycopg")
            return url
        assert self.DB_USERNAME is not None
        return URL.create(
            "postgresql+psycopg",
            username=self.DB_USERNAME.get_secret_value(),
            password=(self.DB_PASSWORD.get_secret_value() if self.DB_PASSWORD else None) or None,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT is Environment.production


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
