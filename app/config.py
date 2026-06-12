from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Day 12 Production AI Agent"
    app_version: str = "1.0.0"
    environment: str = "development"
    host: str = "0.0.0.0"
    port: int = Field(default=8000, alias="PORT")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    agent_api_key: str = Field(default="dev-key-change-me", alias="AGENT_API_KEY")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    rate_limit_per_minute: int = Field(default=10, alias="RATE_LIMIT_PER_MINUTE")
    monthly_budget_usd: float = Field(default=10.0, alias="MONTHLY_BUDGET_USD")
    estimated_cost_per_request_usd: float = Field(default=0.01, alias="ESTIMATED_COST_PER_REQUEST_USD")
    history_max_messages: int = Field(default=20, alias="HISTORY_MAX_MESSAGES")
    history_ttl_seconds: int = Field(default=2_592_000, alias="HISTORY_TTL_SECONDS")
    llm_model: str = Field(default="mock-llm-v1", alias="LLM_MODEL")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
