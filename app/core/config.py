from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "TOP5 Hot AI — AI Infra Early-Signal Radar"
    env: str = "development"
    database_url: str = "sqlite:///./data/radar.db"
    radar_db_path: Path = Path("data/radar_state.db")
    archive_dir: Path = Path("public-data")
    radar_archive_dir: Path = Path("archives")
    state_dir: Path = Path("collection-state")
    github_token: str | None = None
    github_rest_endpoint: str = "https://api.github.com"
    gitee_token: str | None = None
    reddit_client_id: str | None = None
    reddit_client_secret: str | None = None
    reddit_user_agent: str = "top5-hot-ai-infra-radar/1.1"
    admin_token: str | None = "change-me"
    score_version: str = "v1.0.0"
    candidate_limit: int = Field(default=120, ge=10, le=1000)
    min_stars: int = Field(default=100, ge=0)
    lookback_days: int = Field(default=7, ge=1, le=30)
    use_mock_when_no_token: bool = True
    collect_weekday: int = Field(default=0, ge=0, le=6)
    collect_hour: int = Field(default=1, ge=0, le=23)
    cache_ttl_seconds: int = Field(default=900, ge=0)
    http_timeout_seconds: float = Field(default=20.0, ge=1.0)
    http_max_retries: int = Field(default=2, ge=0, le=5)
    report_output_dir: str = "output/reports"
    public_base_url: str = "http://127.0.0.1:8000"
    log_level: str = "INFO"

    # Radar thresholds & cost guardrails (PRD v1.1)
    radar_code_threshold: float = Field(default=65.0, ge=0.0, le=100.0)
    radar_paper_threshold: float = Field(default=72.0, ge=0.0, le=100.0)
    radar_stage1_threshold: float = Field(default=50.0, ge=0.0, le=100.0)
    radar_stage2_daily_cap: int = Field(default=15, ge=1, le=50)
    radar_upgrade_delta: float = Field(default=10.0, ge=1.0, le=50.0)

    # LLM settings: defaults to free GitHub Models (reuses Actions GITHUB_TOKEN) + deterministic fallback
    llm_provider: str = "github_models"  # "github_models" | "openai_compatible" | "deterministic"
    llm_base_url: str = "https://models.github.ai/inference"
    llm_api_key: str | None = None
    llm_fast_model: str = "openai/gpt-4o-mini"
    llm_strong_model: str = "openai/gpt-4o"
    llm_daily_budget_usd: float = Field(default=0.50, ge=0.0, le=50.0)
    llm_fast_input_cost_per_1m: float = Field(default=0.14, ge=0.0)
    llm_fast_output_cost_per_1m: float = Field(default=0.28, ge=0.0)
    llm_strong_input_cost_per_1m: float = Field(default=0.27, ge=0.0)
    llm_strong_output_cost_per_1m: float = Field(default=1.10, ge=0.0)
    llm_timeout_seconds: float = Field(default=45.0, ge=5.0)

    # SMTP Email daily digest delivery
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    email_from: str | None = None
    email_to: str | None = None  # Comma-separated list of recipient emails

    # Webhook delivery (Feishu / Telegram / Discord)
    feishu_webhook_url: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    discord_webhook_url: str | None = None

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _ignore_empty_env_strings(cls, data: Any) -> Any:
        """GitHub Actions passes unset secrets as empty strings; treat them as unset so defaults apply."""
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if not (isinstance(v, str) and v.strip() == "")}
        return data

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def effective_llm_api_key(self) -> str | None:
        """Resolve LLM bearer token: explicit LLM_API_KEY, or Actions GITHUB_TOKEN for github_models."""
        provider = self.llm_provider.strip().lower()
        if provider == "deterministic":
            return None
        if self.llm_api_key:
            return self.llm_api_key
        if provider == "github_models" and self.github_token:
            return self.github_token
        return None

    @property
    def sqlite_path(self) -> Path | None:
        if not self.is_sqlite:
            return None
        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            return None
        raw_path = self.database_url.removeprefix(prefix)
        return Path(raw_path)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    sqlite_path = settings.sqlite_path
    if sqlite_path is not None and sqlite_path.parent != Path("."):
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    Path(settings.report_output_dir).mkdir(parents=True, exist_ok=True)
    return settings
