from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"

    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: str = ""

    enable_eval_hooks: bool = True

    database_url: str = "sqlite:///./ndr_rescue.db"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    max_reminders: int = 1
    rate_limit_per_min: int = 30

    # Estimated pricing for cost-per-rescued tracking (INR)
    # Approximate Groq Llama-3.3-70B blend ~ $0.59/$0.79 per 1M tokens (~₹60/1M avg)
    llm_cost_inr_per_1k_input_tokens: float = 0.05
    llm_cost_inr_per_1k_output_tokens: float = 0.07
    whatsapp_session_cost_inr: float = 0.80

    @property
    def sqlite_path(self) -> str:
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            return self.database_url[len(prefix):]
        return self.database_url

    @property
    def has_groq_key(self) -> bool:
        key = (self.groq_api_key or "").strip()
        return bool(key) and key != "your_groq_api_key_here"


@lru_cache
def get_settings() -> Settings:
    return Settings()
