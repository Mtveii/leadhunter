from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    database_url: str = Field(default="sqlite:///./leadhunter.db", alias="DATABASE_URL")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    secret_key: str = Field(default="dev-secret", alias="SECRET_KEY")
    environment: str = Field(default="development", alias="ENV")
    debug: bool = Field(default=True, alias="DEBUG")
    google_places_api_key: str = Field(default="", alias="GOOGLE_PLACES_API_KEY")
    search_api_key: str = Field(default="", alias="SEARCH_API_KEY")
    search_engine_id: str = Field(default="", alias="SEARCH_ENGINE_ID")
    freelancehunt_api_key: str = Field(default="", alias="FREELANCEHUNT_API_KEY")
    enable_bing_rss: bool = Field(default=False, alias="ENABLE_BING_RSS")
    enable_duckduckgo: bool = Field(default=False, alias="ENABLE_DUCKDUCKGO")
    enable_hackernews: bool = Field(default=True, alias="ENABLE_HACKERNEWS")
    enable_remoteok: bool = Field(default=True, alias="ENABLE_REMOTEOK")
    enable_workingnomads: bool = Field(default=True, alias="ENABLE_WORKINGNOMADS")
    enrichment_limit: int = Field(default=5, alias="ENRICHMENT_LIMIT")
    default_services: str = Field(default="Telegram-бот, веб-сайт, автоматизация", alias="DEFAULT_SERVICES")
    default_region: str = Field(default="", alias="DEFAULT_REGION")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    request_timeout: float = Field(default=20.0, alias="REQUEST_TIMEOUT")


settings = Settings()
