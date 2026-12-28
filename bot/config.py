import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    token: str
    max_parallel: int = 2
    max_waiting: int = 20
    daily_limit: int = 30


def load_config() -> Config:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Не знайдено BOT_TOKEN. Впишіть токен від @BotFather у файл .env.")
    return Config(
        token=token,
        max_parallel=int(os.getenv("MAX_PARALLEL", "2")),
        daily_limit=int(os.getenv("DAILY_LIMIT", "30")),
    )
