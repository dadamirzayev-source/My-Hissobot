"""Отчёт по клиенту — один и тот же для владельца (приложение) и клиента (бот)."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.models import HistoryEvent, PaymentRequest, Payout, ReturnRequest, Transfer
from hissobot.services import ledger
from hissobot.services.holdings import client_holdings


def history(db: Session, client_id: int, limit: int = 100) -> list[HistoryEvent]:
    return list(db.scalars(
        select(HistoryEvent).where(HistoryEvent.client_id == client_id)
        .order_by(HistoryEvent.id.desc()).limit(limit)
    ).all())


def pending(db: Session, client_id: int) -> dict:
    return {
        "transfers": list(db.scalars(select(Transfer).where(Transfer.client_id == client_id, Transfer.status == "pending")
                                     .order_by(Transfer.id)).all()),
        "payments": list(db.scalars(select(PaymentRequest).where(PaymentRequest.client_id == client_id,
                                                                 PaymentRequest.status == "pending")
                                    .order_by(PaymentRequest.id)).all()),
        "returns": list(db.scalars(select(ReturnRequest).where(ReturnRequest.client_id == client_id,
                                                               ReturnRequest.status == "pending")
                                   .order_by(ReturnRequest.id)).all()),
        "payouts": list(db.scalars(select(Payout).where(Payout.client_id == client_id, Payout.status == "pending")
                                   .order_by(Payout.id)).all()),
    }


def client_report(db: Session, client_id: int, history_limit: int = 100) -> dict:
    holdings = client_holdings(db, client_id)
    goods_value = ledger.sum_by_currency((h.currency, h.on_hand * h.unit_price) for h in holdings)
    return {
        "balance": ledger.balance(db, client_id),
        "holdings": holdings,
        "goods_value": {k: v.quantize(Decimal("0.01")) for k, v in goods_value.items()},
        "pending": pending(db, client_id),
        "history": history(db, client_id, history_limit),
    }
