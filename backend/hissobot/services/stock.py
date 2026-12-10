"""Склад: журнал движений и остатки.

Остаток = сумма журнала stock_movements по товару (кэш в products.stock_qty).
Зарезервировано = количество в передачах, которые ждут подтверждения клиента.
Можно передать = остаток − зарезервировано.
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hissobot.errors import DomainError, NotFound
from hissobot.models import Product, StockMovement, Transfer, TransferItem
from hissobot.money import fmt_qty, qty as to_qty
from hissobot.services.common import clean_comment, now

ZERO = Decimal("0")


def lock_products(db: Session, ids) -> dict[int, Product]:
    ids = sorted(set(ids))
    rows = db.scalars(select(Product).where(Product.id.in_(ids)).order_by(Product.id).with_for_update()).all()
    found = {p.id: p for p in rows}
    for i in ids:
        if i not in found:
            raise NotFound(f"Товар №{i} не найден")
    return found


def reserved_map(db: Session, product_ids=None) -> dict[int, Decimal]:
    q = (
        select(TransferItem.product_id, func.coalesce(func.sum(TransferItem.qty), 0))
        .join(Transfer, Transfer.id == TransferItem.transfer_id)
        .where(Transfer.status == "pending", Transfer.direction == "out")
        .group_by(TransferItem.product_id)
    )
    if product_ids is not None:
        q = q.where(TransferItem.product_id.in_(list(product_ids)))
    return {pid: Decimal(v) for pid, v in db.execute(q).all()}


def apply_movement(
    db: Session, product: Product, change: Decimal, kind: str,
    source_key: str | None = None, comment: str | None = None, actor: str = "owner",
) -> StockMovement:
    """Пишет строку журнала и меняет кэш остатка. Товар должен быть заблокирован."""
    new_qty = Decimal(product.stock_qty) + change
    if new_qty < 0:
        raise DomainError(
            f"«{product.name}»: на складе {fmt_qty(product.stock_qty)} {product.unit}, нельзя списать {fmt_qty(-change)}"
        )
    m = StockMovement(
        product_id=product.id, qty_change=change, kind=kind, source_key=source_key,
        comment=comment, actor=actor, created_at=now(),
    )
    db.add(m)
    product.stock_qty = new_qty
    return m


def restock(db: Session, product_id: int, qty, comment: str | None = None) -> StockMovement:
    q = to_qty(qty)
    if q <= 0:
        raise DomainError("Количество должно быть больше нуля")
    p = lock_products(db, [product_id])[product_id]
    m = apply_movement(db, p, q, "restock", comment=clean_comment(comment))
    db.commit()
    return m


def adjust(db: Session, product_id: int, change, comment: str | None) -> StockMovement:
    """Корректировка (+/−): пересчёт, порча, ошибка. Комментарий обязателен."""
    c = to_qty(change)
    if c == 0:
        raise DomainError("Изменение не может быть нулевым")
    comment = clean_comment(comment)
    if not comment:
        raise DomainError("Для корректировки нужен комментарий (причина)")
    p = lock_products(db, [product_id])[product_id]
    if c < 0:
        reserved = reserved_map(db, [product_id]).get(product_id, ZERO)
        if Decimal(p.stock_qty) + c < reserved:
            raise DomainError(
                f"Нельзя списать: {fmt_qty(reserved)} {p.unit} зарезервировано в передачах, ждущих подтверждения"
            )
    m = apply_movement(db, p, c, "adjustment", comment=comment)
    db.commit()
    return m


def stock_rows(db: Session, include_inactive: bool = False) -> list[dict]:
    from hissobot.services.holdings import on_hand_by_product

    q = select(Product).order_by(Product.name)
    if not include_inactive:
        q = q.where(Product.is_active.is_(True))
    products = db.scalars(q).all()
    reserved = reserved_map(db)
    at_clients = on_hand_by_product(db)
    out = []
    for p in products:
        r = reserved.get(p.id, ZERO)
        out.append({
            "product": p,
            "stock": Decimal(p.stock_qty),
            "reserved": r,
            "available": Decimal(p.stock_qty) - r,
            "at_clients": at_clients.get(p.id, ZERO),
        })
    return out


def journal_sum(db: Session, product_id: int) -> Decimal:
    v = db.scalar(select(func.coalesce(func.sum(StockMovement.qty_change), 0)).where(StockMovement.product_id == product_id))
    return Decimal(v)


def movements(db: Session, product_id: int | None = None, limit: int = 200) -> list[StockMovement]:
    q = select(StockMovement).order_by(StockMovement.id.desc()).limit(limit)
    if product_id:
        q = q.where(StockMovement.product_id == product_id)
    return list(db.scalars(q).all())
