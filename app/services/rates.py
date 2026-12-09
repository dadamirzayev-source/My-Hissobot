"""Курс доллара Центрального банка Узбекистана (cbu.uz)."""

import logging
from datetime import date, datetime
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ExchangeRate

log = logging.getLogger(__name__)

CBU_URL = "https://cbu.uz/ru/arkhiv-kursov-valyut/json/USD/{day}/"


def parse_cbu(payload: list[dict]) -> tuple[date, Decimal]:
    """Ответ ЦБ: [{"Ccy": "USD", "Nominal": "1", "Rate": "12034.56", "Date": "09.12.2026", ...}]"""
    item = next(x for x in payload if x.get("Ccy") == "USD")
    rate = Decimal(str(item["Rate"])) / Decimal(str(item.get("Nominal") or "1"))
    on = datetime.strptime(item["Date"], "%d.%m.%Y").date()
    return on, rate.quantize(Decimal("0.01"))


def fetch_cbu_rate(day: date | None = None, client: httpx.Client | None = None) -> tuple[date, Decimal]:
    day = day or date.today()
    url = CBU_URL.format(day=day.isoformat())
    if client is None:
        with httpx.Client(timeout=20) as c:
            resp = c.get(url)
    else:
        resp = client.get(url)
    resp.raise_for_status()
    return parse_cbu(resp.json())


def save_rate(db: Session, on: date, value: Decimal, source: str = "cbu") -> ExchangeRate:
    row = db.get(ExchangeRate, on)
    if row is None:
        row = ExchangeRate(on_date=on, usd_uzs=value, source=source)
        db.add(row)
    elif row.source != "manual" or source == "manual":
        # ручной курс не перетираем автоматическим
        row.usd_uzs = value
        row.source = source
    db.commit()
    return row


def update_today(db: Session) -> ExchangeRate | None:
    try:
        on, value = fetch_cbu_rate()
    except Exception:  # сеть, формат и т.п.
        log.exception("Не удалось получить курс ЦБ")
        return None
    # ЦБ публикует курс заранее; сохраняем и на сегодня, если на сегодня ещё нет
    row = save_rate(db, on, value)
    today = date.today()
    if on != today and db.get(ExchangeRate, today) is None:
        save_rate(db, today, value)
    return row


def rate_on(db: Session, day: date) -> Decimal | None:
    """Курс на дату: последний известный курс не позже этой даты."""
    row = db.scalars(
        select(ExchangeRate).where(ExchangeRate.on_date <= day).order_by(ExchangeRate.on_date.desc())
    ).first()
    return row.usd_uzs if row else None
