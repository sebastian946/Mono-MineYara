from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr, ValidationError, field_validator, model_validator

class Setting(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore", env_file_encoding="utf-8")

    # AI settings
    ANTHROPIC_API_KEY: SecretStr | None = None

    #BD configurations
    DB_NAME: str
    DB_HOST: str
    DB_USERNAME: SecretStr
    DB_PASSWORD: SecretStr

    #API Process
    API_AUTH_KEY: SecretStr
    LOCALHOST_API: str

settings = Setting()