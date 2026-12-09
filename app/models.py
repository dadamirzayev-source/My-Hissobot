"""Таблицы базы данных MY HISSOBOT."""

import enum
import secrets
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

Money = Numeric(20, 2)
Qty = Numeric(18, 3)
Rate = Numeric(14, 2)


class Currency(str, enum.Enum):
    USD = "USD"
    UZS = "UZS"


class OpType(str, enum.Enum):
    GIVE_GOODS = "give_goods"  # я дал товар клиенту -> долг клиента растёт
    RECEIVE_MONEY = "receive_money"  # клиент заплатил деньгами -> долг уменьшается
    RECEIVE_GOODS = "receive_goods"  # клиент вернул/отдал товар -> долг уменьшается
    ADJUST = "adjust"  # ручная корректировка (+ или -)


OP_SIGN = {
    OpType.GIVE_GOODS: 1,
    OpType.RECEIVE_MONEY: -1,
    OpType.RECEIVE_GOODS: -1,
    OpType.ADJUST: 1,
}

OP_LABELS = {
    OpType.GIVE_GOODS: "Дал товар",
    OpType.RECEIVE_MONEY: "Получил деньги",
    OpType.RECEIVE_GOODS: "Получил товар",
    OpType.ADJUST: "Корректировка",
}


class OpStatus(str, enum.Enum):
    PENDING = "pending"  # ждёт подтверждения клиента
    CONFIRMED = "confirmed"
    DISPUTED = "disputed"  # клиент не согласен
    CANCELLED = "cancelled"  # отменена владельцем, в долг не входит


STATUS_LABELS = {
    OpStatus.PENDING: "ждёт подтверждения",
    OpStatus.CONFIRMED: "подтверждено",
    OpStatus.DISPUTED: "клиент не согласен",
    OpStatus.CANCELLED: "отменено",
}


def _invite_code() -> str:
    return secrets.token_urlsafe(6)


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    note: Mapped[str | None] = mapped_column(Text)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    invite_code: Mapped[str] = mapped_column(String(32), unique=True, default=_invite_code)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    operations: Mapped[list["Operation"]] = relationship(back_populates="client")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(200))
    unit: Mapped[str] = mapped_column(String(20), default="шт")

    category: Mapped[Category | None] = relationship(back_populates="products")


class Batch(Base):
    """Партия (поставка) из Китая. Закрытая часть: видит только владелец."""

    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    arrived_on: Mapped[date] = mapped_column(Date, default=date.today)
    cargo_cost_usd: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    note: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list["BatchItem"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class BatchItem(Base):
    __tablename__ = "batch_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[Decimal] = mapped_column(Qty)
    purchase_price_usd: Mapped[Decimal] = mapped_column(Money)  # цена закупки за 1 ед.
    # Карго на эту позицию целиком. Пусто -> карго партии делится по стоимости закупки.
    cargo_usd: Mapped[Decimal | None] = mapped_column(Money)
    sale_price: Mapped[Decimal | None] = mapped_column(Money)  # плановая цена продажи за 1 ед.
    sale_currency: Mapped[Currency] = mapped_column(Enum(Currency), default=Currency.UZS)

    batch: Mapped[Batch] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    on_date: Mapped[date] = mapped_column(Date, primary_key=True)
    usd_uzs: Mapped[Decimal] = mapped_column(Rate)
    source: Mapped[str] = mapped_column(String(20), default="cbu")


class Operation(Base):
    __tablename__ = "operations"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    op_date: Mapped[date] = mapped_column(Date, default=date.today)
    type: Mapped[OpType] = mapped_column(Enum(OpType))
    currency: Mapped[Currency] = mapped_column(Enum(Currency))
    amount: Mapped[Decimal] = mapped_column(Money)  # всегда > 0, кроме ADJUST
    rate: Mapped[Decimal | None] = mapped_column(Rate)  # курс ЦБ на дату операции
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[Decimal | None] = mapped_column(Qty)
    price: Mapped[Decimal | None] = mapped_column(Money)  # цена за 1 ед.
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[OpStatus] = mapped_column(Enum(OpStatus), default=OpStatus.CONFIRMED)
    client_comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    client: Mapped[Client] = relationship(back_populates="operations")
    product: Mapped[Product | None] = relationship()

    @property
    def signed_amount(self) -> Decimal:
        return OP_SIGN[self.type] * self.amount

    @property
    def label(self) -> str:
        return OP_LABELS[self.type]

    @property
    def status_label(self) -> str:
        return STATUS_LABELS[self.status]
