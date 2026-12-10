"""Товары на руках у клиента — по каждой строке подтверждённой передачи.

На руках = получено (передача подтверждена) − возвращено (возврат одобрен).
Можно вернуть = на руках − в возвратах, которые ждут решения.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hissobot.models import ReturnItem, ReturnRequest, Transfer, TransferItem

ZERO = Decimal("0")


@dataclass
class Holding:
    transfer_item_id: int
    transfer_id: int
    product_id: int | None
    product_name: str
    unit: str
    unit_price: Decimal
    currency: str
    received: Decimal
    returned: Decimal
    pending_return: Decimal
    received_at: datetime | None

    @property
    def on_hand(self) -> Decimal:
        return self.received - self.returned

    @property
    def returnable(self) -> Decimal:
        return self.on_hand - self.pending_return


def _returned(db: Session, status: str, client_id: int | None = None) -> dict[int, Decimal]:
    q = (
        select(ReturnItem.transfer_item_id, func.sum(ReturnItem.qty))
        .join(ReturnRequest, ReturnRequest.id == ReturnItem.return_request_id)
        .where(ReturnRequest.status == status)
        .group_by(ReturnItem.transfer_item_id)
    )
    if client_id is not None:
        q = q.where(ReturnRequest.client_id == client_id)
    return {k: Decimal(v) for k, v in db.execute(q).all()}


def client_holdings(db: Session, client_id: int, only_on_hand: bool = True) -> list[Holding]:
    rows = db.execute(
        select(TransferItem, Transfer.decided_at)
        .join(Transfer, Transfer.id == TransferItem.transfer_id)
        .where(Transfer.client_id == client_id, Transfer.status == "confirmed", Transfer.direction == "out")
        .order_by(Transfer.decided_at, TransferItem.id)
    ).all()
    approved = _returned(db, "approved", client_id)
    pending = _returned(db, "pending", client_id)
    out = []
    for ti, decided_at in rows:
        h = Holding(
            transfer_item_id=ti.id, transfer_id=ti.transfer_id, product_id=ti.product_id,
            product_name=ti.product_name, unit=ti.unit, unit_price=Decimal(ti.unit_price),
            currency=ti.currency, received=Decimal(ti.qty),
            returned=approved.get(ti.id, ZERO), pending_return=pending.get(ti.id, ZERO),
            received_at=decided_at,
        )
        if h.on_hand > 0 or not only_on_hand:
            out.append(h)
    return out


def on_hand_by_product(db: Session) -> dict[int, Decimal]:
    """Сколько каждого товара сейчас на руках у всех клиентов вместе."""
    got = dict(
        db.execute(
            select(TransferItem.product_id, func.sum(TransferItem.qty))
            .join(Transfer, Transfer.id == TransferItem.transfer_id)
            .where(Transfer.status == "confirmed", Transfer.direction == "out")
            .group_by(TransferItem.product_id)
        ).all()
    )
    back = dict(
        db.execute(
            select(TransferItem.product_id, func.sum(ReturnItem.qty))
            .join(TransferItem, TransferItem.id == ReturnItem.transfer_item_id)
            .join(ReturnRequest, ReturnRequest.id == ReturnItem.return_request_id)
            .where(ReturnRequest.status == "approved")
            .group_by(TransferItem.product_id)
        ).all()
    )
    return {pid: Decimal(v) - Decimal(back.get(pid, 0)) for pid, v in got.items() if pid is not None}
