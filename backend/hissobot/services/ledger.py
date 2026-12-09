"""Баланс клиента = сумма ledger_entries по валюте. > 0 — клиент должен, < 0 — переплата."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hissobot.models import LedgerEntry
from hissobot.money import CURRENCIES
from hissobot.services.common import now


def post(db: Session, client_id: int, currency: str, amount: Decimal, kind: str, source_key: str) -> LedgerEntry:
    e = LedgerEntry(client_id=client_id, currency=currency, amount=amount, kind=kind,
                    source_key=source_key, created_at=now())
    db.add(e)
    return e


def balance(db: Session, client_id: int) -> dict[str, Decimal]:
    rows = db.execute(
        select(LedgerEntry.currency, func.sum(LedgerEntry.amount))
        .where(LedgerEntry.client_id == client_id)
        .group_by(LedgerEntry.currency)
    ).all()
    out = {c: Decimal("0.00") for c in CURRENCIES}
    for cur, s in rows:
        out[cur] = Decimal(s)
    return out


def all_balances(db: Session) -> dict[int, dict[str, Decimal]]:
    rows = db.execute(
        select(LedgerEntry.client_id, LedgerEntry.currency, func.sum(LedgerEntry.amount))
        .group_by(LedgerEntry.client_id, LedgerEntry.currency)
    ).all()
    out: dict[int, dict[str, Decimal]] = {}
    for cid, cur, s in rows:
        out.setdefault(cid, {c: Decimal("0.00") for c in CURRENCIES})[cur] = Decimal(s)
    return out


def sum_by_currency(pairs) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for cur, amount in pairs:
        out[cur] = out.get(cur, Decimal("0")) + amount
    return out
