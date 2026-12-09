import os
from dataclasses import dataclass, field


def _load_dotenv(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


@dataclass
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    owner_telegram_ids: set[int] = field(
        default_factory=lambda: {
            int(x) for x in os.getenv("OWNER_TELEGRAM_IDS", "").replace(" ", "").split(",") if x
        }
    )
    owner_password: str = os.getenv("OWNER_PASSWORD", "")
    secret_key: str = os.getenv("SECRET_KEY", "change-me")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./hissobot.db")
    public_url: str = os.getenv("PUBLIC_URL", "")
    bot_username: str = os.getenv("BOT_USERNAME", "").lstrip("@")


settings = Settings()
