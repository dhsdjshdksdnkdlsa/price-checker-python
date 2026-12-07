from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_bot_token: str = Field(
        default="",
        validation_alias=AliasChoices("TELEGRAM_BOT_TOKEN", "BOT_TOKEN", "TELEGRAM_TOKEN", "TOKEN"),
    )
    telegram_admin_ids: str = Field(default="", alias="TELEGRAM_ADMIN_IDS")
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    database_path: str = Field(default="data/price_checker.sqlite3", alias="DATABASE_PATH")
    timezone: str = Field(default="UTC", alias="TIMEZONE")
    coingecko_api_key: str = Field(default="", alias="COINGECKO_API_KEY")
    coinmarketcap_api_key: str = Field(default="", alias="COINMARKETCAP_API_KEY")
    bsc_rpc_url: str = Field(default="https://bsc-dataseed.binance.org", alias="BSC_RPC_URL")
    bsc_wss_url: str = Field(default="", alias="BSC_WSS_URL")
    bscscan_api_key: str = Field(default="", alias="BSCSCAN_API_KEY")
    bsctrace_api_key: str = Field(default="", alias="BSCTRACE_API_KEY")
    bsctrace_history_lookback_blocks: int = Field(
        default=1_000_000, alias="BSCTRACE_HISTORY_LOOKBACK_BLOCKS"
    )
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-120b", alias="GROQ_MODEL")

    @property
    def admin_id_set(self) -> set[int]:
        result: set[int] = set()
        for item in self.telegram_admin_ids.split(","):
            item = item.strip()
            if item:
                try:
                    result.add(int(item))
                except ValueError:
                    raise ValueError("TELEGRAM_ADMIN_IDS must be comma-separated integers")
        return result


@lru_cache
def get_settings() -> Settings:
    return Settings()
