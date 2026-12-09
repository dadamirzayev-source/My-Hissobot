"""Учёт: операции, долги клиентов, себестоимость и прибыль."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Batch,
    BatchItem,
    Client,
    Currency,
    Operation,
    OpStatus,
    OpType,
    Product,
)
from app.services.rates import rate_on

ZERO = Decimal("0")
CENT = Decimal("0.01")


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


class LedgerError(ValueError):
    pass


# ---------- операции ----------


def create_operation(
    db: Session,
    *,
    client_id: int,
    type: OpType,
    currency: Currency,
    amount: Decimal | None = None,
    product_id: int | None = None,
    qty: Decimal | None = None,
    price: Decimal | None = None,
    op_date: date | None = None,
    note: str | None = None,
    rate: Decimal | None = None,
) -> Operation:
    client = db.get(Client, client_id)
    if client is None:
        raise LedgerError("Клиент не найден")
    op_date = op_date or date.today()

    if type in (OpType.GIVE_GOODS, OpType.RECEIVE_GOODS) and qty is not None and price is not None:
        if qty <= 0 or price < 0:
            raise LedgerError("Количество и цена должны быть больше нуля")
        amount = q2(qty * price)
    if amount is None:
        raise LedgerError("Укажите сумму или количество и цену")
    if type != OpType.ADJUST and amount <= 0:
        raise LedgerError("Сумма должна быть больше нуля")
    if type == OpType.GIVE_GOODS and product_id is None:
        raise LedgerError("Выберите товар")

    if rate is None:
        rate = rate_on(db, op_date)

    # Клиент подтверждает получение товара в боте (если он подключён к боту)
    status = OpStatus.CONFIRMED
    if type == OpType.GIVE_GOODS and client.telegram_id:
        status = OpStatus.PENDING

    op = Operation(
        client_id=client_id,
        type=type,
        currency=currency,
        amount=q2(amount),
        product_id=product_id,
        qty=qty,
        price=price,
        op_date=op_date,
        note=note or None,
        rate=rate,
        status=status,
    )
    db.add(op)
    db.commit()
    db.refresh(op)
    return op


def cancel_operation(db: Session, op_id: int) -> Operation:
    op = db.get(Operation, op_id)
    if op is None:
        raise LedgerError("Операция не найдена")
    op.status = OpStatus.CANCELLED
    db.commit()
    return op


def client_answer(db: Session, op_id: int, telegram_id: int, agree: bool, comment: str | None = None) -> Operation:
    op = db.get(Operation, op_id)
    if op is None or op.client.telegram_id != telegram_id:
        raise LedgerError("Операция не найдена")
    if op.status not in (OpStatus.PENDING, OpStatus.DISPUTED):
        raise LedgerError("Операция уже обработана")
    op.status = OpStatus.CONFIRMED if agree else OpStatus.DISPUTED
    op.client_comment = comment
    db.commit()
    return op


# ---------- долги ----------


@dataclass
class Balance:
    usd: Decimal = ZERO
    uzs: Decimal = ZERO

    def add(self, currency: Currency, value: Decimal) -> None:
        if currency == Currency.USD:
            self.usd += value
        else:
            self.uzs += value

    def in_usd(self, rate: Decimal | None) -> Decimal | None:
        """Общий долг в долларах по курсу (только для справки)."""
        if not rate:
            return None
        return q2(self.usd + self.uzs / rate)


def _active(ops):
    return [o for o in ops if o.status != OpStatus.CANCELLED]


def client_balance(db: Session, client_id: int) -> Balance:
    ops = db.scalars(select(Operation).where(Operation.client_id == client_id)).all()
    bal = Balance()
    for op in _active(ops):
        bal.add(op.currency, op.signed_amount)
    return bal


def all_balances(db: Session) -> list[tuple[Client, Balance]]:
    clients = db.scalars(
        select(Client).options(selectinload(Client.operations)).order_by(Client.name)
    ).all()
    result = []
    for c in clients:
        bal = Balance()
        for op in _active(c.operations):
            bal.add(op.currency, op.signed_amount)
        result.append((c, bal))
    return result


def total_balance(rows: list[tuple[Client, Balance]]) -> Balance:
    total = Balance()
    for _, b in rows:
        total.usd += b.usd
        total.uzs += b.uzs
    return total


def client_history(db: Session, client_id: int, limit: int | None = None) -> list[Operation]:
    stmt = (
        select(Operation)
        .options(selectinload(Operation.product))
        .where(Operation.client_id == client_id)
        .order_by(Operation.op_date.desc(), Operation.id.desc())
    )
    if limit:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


# ---------- себестоимость (закрытая часть) ----------


@dataclass
class ItemCost:
    item: BatchItem
    cargo_total: Decimal
    cargo_per_unit: Decimal
    landed_per_unit: Decimal  # закупка + карго за 1 ед., USD
    sale_per_unit_usd: Decimal | None
    margin_per_unit_usd: Decimal | None


def batch_costs(batch: Batch, rate: Decimal | None) -> list[ItemCost]:
    """Делит карго партии на позиции.

    Если у позиции карго указано вручную, берётся оно. Остаток карго партии
    делится между остальными позициями пропорционально сумме закупки.
    """
    items = batch.items
    explicit = sum((i.cargo_usd for i in items if i.cargo_usd is not None), ZERO)
    rest = max(batch.cargo_cost_usd - explicit, ZERO)
    auto_items = [i for i in items if i.cargo_usd is None]
    auto_value = sum((i.qty * i.purchase_price_usd for i in auto_items), ZERO)

    out = []
    for i in items:
        if i.cargo_usd is not None:
            cargo = i.cargo_usd
        elif auto_value > 0:
            cargo = rest * (i.qty * i.purchase_price_usd) / auto_value
        elif auto_items:
            cargo = rest / len(auto_items)
        else:
            cargo = ZERO
        per_unit = cargo / i.qty if i.qty else ZERO
        landed = i.purchase_price_usd + per_unit
        sale_usd = None
        if i.sale_price is not None:
            if i.sale_currency == Currency.USD:
                sale_usd = i.sale_price
            elif rate:
                sale_usd = i.sale_price / rate
        margin = q2(sale_usd - landed) if sale_usd is not None else None
        out.append(
            ItemCost(
                item=i,
                cargo_total=q2(cargo),
                cargo_per_unit=q2(per_unit),
                landed_per_unit=q2(landed),
                sale_per_unit_usd=q2(sale_usd) if sale_usd is not None else None,
                margin_per_unit_usd=margin,
            )
        )
    return out


def average_cost_by_product(db: Session) -> dict[int, Decimal]:
    """Средняя себестоимость 1 ед. товара (USD) по всем партиям."""
    batches = db.scalars(select(Batch).options(selectinload(Batch.items))).all()
    qty: dict[int, Decimal] = defaultdict(lambda: ZERO)
    value: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for b in batches:
        for c in batch_costs(b, None):
            qty[c.item.product_id] += c.item.qty
            value[c.item.product_id] += c.item.qty * c.landed_per_unit
    return {pid: value[pid] / qty[pid] for pid in qty if qty[pid] > 0}


@dataclass
class ProductProfit:
    product: Product
    qty: Decimal = ZERO
    revenue_usd: Decimal = ZERO
    cost_usd: Decimal = ZERO
    no_cost: bool = False  # товара нет ни в одной партии
    no_rate: int = 0  # операций в сумах без курса

    @property
    def profit_usd(self) -> Decimal:
        return q2(self.revenue_usd - self.cost_usd)


@dataclass
class ProfitReport:
    rows: list[ProductProfit] = field(default_factory=list)

    @property
    def revenue_usd(self) -> Decimal:
        return q2(sum((r.revenue_usd for r in self.rows), ZERO))

    @property
    def cost_usd(self) -> Decimal:
        return q2(sum((r.cost_usd for r in self.rows), ZERO))

    @property
    def profit_usd(self) -> Decimal:
        return q2(self.revenue_usd - self.cost_usd)


def profit_report(db: Session, date_from: date | None = None, date_to: date | None = None) -> ProfitReport:
    """Прибыль по выданному товару: выручка (в USD по курсу дня) минус себестоимость."""
    avg = average_cost_by_product(db)
    stmt = (
        select(Operation)
        .options(selectinload(Operation.product))
        .where(Operation.type == OpType.GIVE_GOODS, Operation.status != OpStatus.CANCELLED)
    )
    if date_from:
        stmt = stmt.where(Operation.op_date >= date_from)
    if date_to:
        stmt = stmt.where(Operation.op_date <= date_to)

    rows: dict[int, ProductProfit] = {}
    for op in db.scalars(stmt).all():
        if op.product is None:
            continue
        row = rows.setdefault(op.product_id, ProductProfit(product=op.product))
        if op.currency == Currency.USD:
            revenue = op.amount
        elif op.rate:
            revenue = op.amount / op.rate
        else:
            row.no_rate += 1
            continue
        q = op.qty or ZERO
        row.qty += q
        row.revenue_usd += revenue
        if op.product_id in avg:
            row.cost_usd += q * avg[op.product_id]
        else:
            row.no_cost = True
    for r in rows.values():
        r.revenue_usd = q2(r.revenue_usd)
        r.cost_usd = q2(r.cost_usd)
    report = ProfitReport(rows=sorted(rows.values(), key=lambda r: r.product.name))
    return report


# ---------- форматирование ----------


def fmt(value: Decimal | None, currency: Currency | str | None = None) -> str:
    if value is None:
        return "—"
    cur = currency.value if isinstance(currency, Currency) else currency
    if cur == "UZS":
        s = f"{value:,.0f}".replace(",", " ")
        return f"{s} сум"
    s = f"{abs(value):,.2f}".replace(",", " ")
    minus = "-" if value < 0 else ""
    return f"{minus}${s}" if cur == "USD" else f"{minus}{s}"
