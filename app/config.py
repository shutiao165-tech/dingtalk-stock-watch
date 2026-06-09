import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    dingtalk_client_id: str
    dingtalk_client_secret: str
    dingtalk_robot_code: str
    dingtalk_group_webhook: str
    stock_ai_api_key: str
    stock_ai_base_url: str
    stock_ai_model: str


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


settings = Settings(
    dingtalk_client_id=_env("DINGTALK_CLIENT_ID"),
    dingtalk_client_secret=_env("DINGTALK_CLIENT_SECRET"),
    dingtalk_robot_code=_env("DINGTALK_ROBOT_CODE") or _env("DINGTALK_CLIENT_ID"),
    dingtalk_group_webhook=_env("DINGTALK_GROUP_WEBHOOK"),
    stock_ai_api_key=_env("STOCK_AI_API_KEY") or _env("OPENAI_API_KEY"),
    stock_ai_base_url=_env("STOCK_AI_BASE_URL")
    or _env("OPENAI_BASE_URL", "https://api.deepseek.com/v1"),
    stock_ai_model=_env("STOCK_AI_MODEL") or _env("OPENAI_MODEL", "deepseek-chat"),
)
