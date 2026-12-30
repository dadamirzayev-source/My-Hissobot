"""Настройки берутся только из переменных окружения (см. .env.example)."""

import os
from dataclasses import dataclass, field


def _ids(raw: str) -> set[int]:
    return {int(x) for x in raw.replace(" ", "").split(",") if x}


@dataclass
class Settings:
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", "postgresql+psycopg://hissobot:hissobot@localhost:5432/hissobot"
        )
    )
    bot_token: str = field(default_factory=lambda: os.getenv("BOT_TOKEN", ""))
    bot_username: str = field(default_factory=lambda: os.getenv("BOT_USERNAME", "").lstrip("@"))
    owner_telegram_ids: set[int] = field(default_factory=lambda: _ids(os.getenv("OWNER_TELEGRAM_IDS", "")))
    owner_password: str = field(default_factory=lambda: os.getenv("OWNER_PASSWORD", ""))
    media_dir: str = field(default_factory=lambda: os.getenv("MEDIA_DIR", "./media"))
    public_url: str = field(default_factory=lambda: os.getenv("PUBLIC_URL", "").rstrip("/"))
    invite_days: int = field(default_factory=lambda: int(os.getenv("INVITE_DAYS", "7")))
    login_ttl_seconds: int = 180
    session_days: int = field(default_factory=lambda: int(os.getenv("SESSION_DAYS", "90")))
    # Отключить подтверждение входа через бота (только для локальной разработки).
    login_without_bot: bool = field(default_factory=lambda: os.getenv("LOGIN_WITHOUT_BOT", "") == "1")
    shop_name: str = field(default_factory=lambda: os.getenv("SHOP_NAME", "Nano Energy"))
    # Ежедневная сводка клиентам в боте: время по Ташкенту, пусто — выключено.
    daily_report_time: str = field(default_factory=lambda: os.getenv("DAILY_REPORT_TIME", "18:00"))
    # Ежедневная копия данных владельцу в Telegram (время по Ташкенту), пусто — выключено.
    backup_time: str = field(default_factory=lambda: os.getenv("BACKUP_TIME", "23:00"))
    # Адрес с https, на котором открывается мини-приложение в Telegram (WEB_DOMAIN ставит deploy/v2-update.sh)
    webapp_url: str = field(default_factory=lambda: os.getenv("WEBAPP_URL") or (
        f"https://{os.getenv('WEB_DOMAIN')}/tma/" if os.getenv("WEB_DOMAIN") else ""))
    rates_enabled: bool = field(default_factory=lambda: os.getenv("RATES_ENABLED", "1") == "1")


settings = Settings()
