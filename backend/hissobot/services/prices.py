"""Договорные цены клиента.

Цена в передаче подставляется так: договорная цена клиента → иначе стандартная из каталога
(для покупки у клиента: себестоимость, если указана, иначе цена продажи).
Если владелец в передаче меняет цену товара из каталога, она запоминается для этого клиента.
Если ставит обратно стандартную — договорная цена удаляется.
"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.models import ClientPrice, Product
from hissobot.services.common import now


def standard_price(p: Product, direction: str = "out") -> Decimal:
    if direction == "in" and p.cost_price is not None and Decimal(p.cost_price) > 0:
        return Decimal(p.cost_price)
    return Decimal(p.price)


def client_prices(db: Session, client_id: int, direction: str = "out") -> dict[int, Decimal]:
    rows = db.scalars(select(ClientPrice).where(ClientPrice.client_id == client_id,
                                                ClientPrice.direction == direction)).all()
    return {r.product_id: Decimal(r.price) for r in rows}


def remember(db: Session, client_id: int, p: Product, direction: str, price: Decimal) -> None:
    """Запомнить цену, если она отличается от стандартной; стандартная — забыть договорную."""
    row = db.scalars(select(ClientPrice).where(ClientPrice.client_id == client_id, ClientPrice.product_id == p.id,
                                               ClientPrice.direction == direction)).first()
    if price == standard_price(p, direction):
        if row is not None:
            db.delete(row)
        return
    if row is None:
        db.add(ClientPrice(client_id=client_id, product_id=p.id, direction=direction, price=price, updated_at=now()))
    else:
        row.price, row.updated_at = price, now()
