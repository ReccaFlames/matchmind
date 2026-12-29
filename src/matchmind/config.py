from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables, then from .env in the working directory."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    whistleprint_api_key: SecretStr = SecretStr("")
