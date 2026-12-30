"""Таблицы MY HISSOBOT 2.0.

Деньги: NUMERIC(14,2). Количество: NUMERIC(14,3). Никаких float.
Журналы склада (stock_movements) и баланса (ledger_entries) только пополняются;
уникальный source_key не даёт записать одно и то же событие дважды.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Integer,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from hissobot.db import Base

Money = Numeric(14, 2)
Qty = Numeric(14, 3)

CUR_CHECK = "currency IN ('USD','UZS')"


class Owner(Base):
    __tablename__ = "owners"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), default="Владелец")
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # пароль из OWNER_PASSWORD, который уже применён: чтобы перезапуск сервера
    # не затирал пароль, сменённый в боте (а новый пароль в .env — применялся)
    env_password_hash: Mapped[str | None] = mapped_column(String(255))
    # PIN для мини-приложения в Telegram; после 5 ошибок вход закрыт на 15 минут
    pin_hash: Mapped[str | None] = mapped_column(String(255))
    pin_fails: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    pin_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OwnerSession(Base):
    __tablename__ = "owner_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("owners.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    device: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginRequest(Base):
    __tablename__ = "login_requests"
    __table_args__ = (CheckConstraint("status IN ('pending','approved','denied','used','expired')", name="login_status"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("owners.id"))
    device: Mapped[str] = mapped_column(String(200), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    note: Mapped[str | None] = mapped_column(Text)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    telegram_username: Mapped[str | None] = mapped_column(String(100))
    lang: Mapped[str | None] = mapped_column(String(2))  # язык бота клиента: ru | uz
    linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    # regular — постоянный клиент; one_time — разовый (взял товар один раз и остался должен)
    kind: Mapped[str] = mapped_column(String(10), default="regular", server_default="regular")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClientInvite(Base):
    __tablename__ = "client_invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_by_telegram_id: Mapped[int | None] = mapped_column(BigInteger)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(CUR_CHECK, name="products_currency"),
        CheckConstraint("price >= 0", name="products_price_nonneg"),
        CheckConstraint("stock_qty >= 0", name="products_stock_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(200))
    sku: Mapped[str | None] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(20), default="шт")
    price: Mapped[Decimal] = mapped_column(Money)  # текущая цена продажи
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    cost_price: Mapped[Decimal | None] = mapped_column(Money)  # закупка+карго, видит только владелец
    description: Mapped[str | None] = mapped_column(Text)
    photo: Mapped[str | None] = mapped_column(String(200))  # имя файла в MEDIA_DIR
    # Кэш суммы журнала склада; меняется только вместе с записью в журнал, в одной транзакции.
    stock_qty: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    category: Mapped[Category | None] = relationship()


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("kind IN ('restock','transfer','return','adjustment','purchase')", name="stock_kind"),
        CheckConstraint("qty_change <> 0", name="stock_nonzero"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    qty_change: Mapped[Decimal] = mapped_column(Qty)
    kind: Mapped[str] = mapped_column(String(12))
    source_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    comment: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(20), default="owner")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship()


class Transfer(Base):
    """Передача товара. direction='out' — владелец отдал клиенту (долг клиента растёт),
    'in' — владелец купил у клиента (товар приходит на склад, долг клиента уменьшается / владелец должен).
    Меняет склад и баланс только после подтверждения клиентом."""

    __tablename__ = "transfers"
    __table_args__ = (
        CheckConstraint("status IN ('pending','confirmed','rejected','cancelled')", name="transfer_status"),
        CheckConstraint("direction IN ('out','in')", name="transfer_direction"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    direction: Mapped[str] = mapped_column(String(3), default="out", server_default="out")
    # кто должен подтвердить: client — клиент (по умолчанию), owner — владелец (если клиент изменил сделку)
    awaiting: Mapped[str] = mapped_column(String(6), default="client", server_default="client")
    created_by: Mapped[str] = mapped_column(String(6), default="owner", server_default="owner")  # owner | client
    status: Mapped[str] = mapped_column(String(10), default="pending")
    owner_comment: Mapped[str | None] = mapped_column(Text)
    client_comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    client: Mapped[Client] = relationship()
    items: Mapped[list["TransferItem"]] = relationship(
        back_populates="transfer", order_by="TransferItem.id", cascade="all, delete-orphan"
    )


class TransferItem(Base):
    __tablename__ = "transfer_items"
    __table_args__ = (
        CheckConstraint(CUR_CHECK, name="transfer_items_currency"),
        CheckConstraint("qty > 0", name="transfer_items_qty_pos"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("transfers.id"), index=True)
    # None — товар не из каталога (название вписано вручную, склад не меняется)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(200))  # снимок названия
    unit: Mapped[str] = mapped_column(String(20), default="шт")
    qty: Mapped[Decimal] = mapped_column(Qty)
    unit_price: Mapped[Decimal] = mapped_column(Money)  # цена на момент передачи
    currency: Mapped[str] = mapped_column(String(3))
    line_total: Mapped[Decimal] = mapped_column(Money)

    transfer: Mapped[Transfer] = relationship(back_populates="items")


class ReturnRequest(Base):
    __tablename__ = "return_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name="return_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    client_comment: Mapped[str | None] = mapped_column(Text)
    owner_comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    client: Mapped[Client] = relationship()
    items: Mapped[list["ReturnItem"]] = relationship(
        back_populates="request", order_by="ReturnItem.id", cascade="all, delete-orphan"
    )


class ReturnItem(Base):
    __tablename__ = "return_items"
    __table_args__ = (CheckConstraint("qty > 0", name="return_items_qty_pos"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    return_request_id: Mapped[int] = mapped_column(ForeignKey("return_requests.id"), index=True)
    transfer_item_id: Mapped[int] = mapped_column(ForeignKey("transfer_items.id"), index=True)
    qty: Mapped[Decimal] = mapped_column(Qty)
    unit_price: Mapped[Decimal] = mapped_column(Money)  # = исходная цена строки передачи
    currency: Mapped[str] = mapped_column(String(3))
    line_total: Mapped[Decimal] = mapped_column(Money)

    request: Mapped[ReturnRequest] = relationship(back_populates="items")
    transfer_item: Mapped[TransferItem] = relationship()


class PaymentRequest(Base):
    __tablename__ = "payment_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name="payment_status"),
        CheckConstraint(CUR_CHECK, name="payment_currency"),
        CheckConstraint("amount > 0", name="payment_amount_pos"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_by: Mapped[str] = mapped_column(String(10), default="client")  # client | owner
    client_comment: Mapped[str | None] = mapped_column(Text)
    owner_comment: Mapped[str | None] = mapped_column(Text)
    receipt: Mapped[str | None] = mapped_column(String(100))  # файл фото чека в media/receipts
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    client: Mapped[Client] = relationship()


class ClientPrice(Base):
    """Договорная цена товара для конкретного клиента (отдельно для передачи и для покупки у клиента)."""

    __tablename__ = "client_prices"
    __table_args__ = (
        UniqueConstraint("client_id", "product_id", "direction", name="client_price_uniq"),
        CheckConstraint("direction IN ('out','in')", name="client_price_direction"),
        CheckConstraint("price >= 0", name="client_price_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    direction: Mapped[str] = mapped_column(String(3), default="out")
    price: Mapped[Decimal] = mapped_column(Money)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Payout(Base):
    """Владелец отдал деньги клиенту. Баланс меняется после подтверждения клиентом."""

    __tablename__ = "payouts"
    __table_args__ = (
        CheckConstraint("status IN ('pending','confirmed','rejected','cancelled')", name="payout_status"),
        CheckConstraint(CUR_CHECK, name="payout_currency"),
        CheckConstraint("amount > 0", name="payout_amount_pos"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    # owner — владелец отдал, подтверждает клиент; client — клиент пишет «получил», подтверждает владелец
    created_by: Mapped[str] = mapped_column(String(6), default="owner", server_default="owner")
    owner_comment: Mapped[str | None] = mapped_column(Text)
    client_comment: Mapped[str | None] = mapped_column(Text)
    receipt: Mapped[str | None] = mapped_column(String(100))  # файл фото чека в media/receipts
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    client: Mapped[Client] = relationship()


class LedgerEntry(Base):
    """Движение по балансу клиента. amount > 0 — долг растёт, < 0 — уменьшается."""

    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint(CUR_CHECK, name="ledger_currency"),
        CheckConstraint("kind IN ('transfer','payment','return','adjustment','purchase','payout')", name="ledger_kind"),
        Index("ix_ledger_client_currency", "client_id", "currency"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"))
    currency: Mapped[str] = mapped_column(String(3))
    amount: Mapped[Decimal] = mapped_column(Money)
    kind: Mapped[str] = mapped_column(String(12))
    source_key: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class HistoryEvent(Base):
    """История, которую видят и владелец, и клиент (со всеми комментариями)."""

    __tablename__ = "history_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # transfer_created, payment_approved, ...
    ref_type: Mapped[str | None] = mapped_column(String(20))  # transfer | payment | return
    ref_id: Mapped[int | None] = mapped_column()
    actor: Mapped[str] = mapped_column(String(10))  # owner | client | system
    text: Mapped[str] = mapped_column(Text)
    text_uz: Mapped[str | None] = mapped_column(Text)  # тот же текст на узбекском (для клиента)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    on_date: Mapped[date] = mapped_column(Date, primary_key=True)
    usd_uzs: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    source: Mapped[str] = mapped_column(String(20), default="cbu")


class Investment(Base):
    """Проект, в который владелец вложил деньги. С долгами клиентов не смешивается."""

    __tablename__ = "investments"
    __table_args__ = (CheckConstraint("status IN ('active','done','loss')", name="investment_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    partner: Mapped[str | None] = mapped_column(String(200))
    share_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))  # ваша доля, %
    started_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    entries: Mapped[list["InvestmentEntry"]] = relationship(
        back_populates="investment", order_by="InvestmentEntry.on_date.desc(), InvestmentEntry.id.desc()",
        cascade="all, delete-orphan")


class InvestmentEntry(Base):
    """Движение денег по проекту: in — вложил; return — вернулось вложенное; profit — прибыль."""

    __tablename__ = "investment_entries"
    __table_args__ = (
        CheckConstraint("kind IN ('in','return','profit')", name="investment_entry_kind"),
        CheckConstraint(CUR_CHECK, name="investment_entry_currency"),
        CheckConstraint("amount > 0", name="investment_entry_amount_pos"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    investment_id: Mapped[int] = mapped_column(ForeignKey("investments.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    on_date: Mapped[date] = mapped_column(Date)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    investment: Mapped[Investment] = relationship(back_populates="entries")
