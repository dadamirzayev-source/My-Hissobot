"""Курс доллара ЦБ Узбекистана — только для справки (пересчёта долгов нет)."""

import logging
from datetime import date, datetime
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.models import ExchangeRate

log = logging.getLogger(__name__)
CBU_URL = "https://cbu.uz/ru/arkhiv-kursov-valyut/json/USD/{day}/"


def fetch_and_save(db: Session) -> ExchangeRate | None:
    try:
        r = httpx.get(CBU_URL.format(day=date.today().isoformat()), timeout=20)
        r.raise_for_status()
        item = next(x for x in r.json() if x.get("Ccy") == "USD")
        value = (Decimal(str(item["Rate"])) / Decimal(str(item.get("Nominal") or "1"))).quantize(Decimal("0.01"))
        on = datetime.strptime(item["Date"], "%d.%m.%Y").date()
    except Exception:
        log.exception("Не удалось получить курс ЦБ")
        return None
    row = db.get(ExchangeRate, on) or ExchangeRate(on_date=on)
    row.usd_uzs, row.source = value, "cbu"
    db.add(row)
    db.commit()
    return row


def latest(db: Session) -> ExchangeRate | None:
    return db.scalars(select(ExchangeRate).order_by(ExchangeRate.on_date.desc())).first()
