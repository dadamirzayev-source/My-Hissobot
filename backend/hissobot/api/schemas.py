from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    password: str
    device: str = ""


class CategoryIn(BaseModel):
    name: str


class ProductIn(BaseModel):
    name: str | None = None
    category_id: int | None = None
    sku: str | None = None
    unit: str | None = None
    price: Decimal | None = None
    currency: str | None = None
    cost_price: Decimal | None = None
    description: str | None = None
    is_active: bool | None = None


class StockIn(BaseModel):
    product_id: int
    qty: Decimal
    comment: str | None = None


class ClientIn(BaseModel):
    name: str | None = None
    phone: str | None = None
    note: str | None = None
    archived: bool | None = None
    kind: str | None = None  # regular | one_time


class OneTimeDebtIn(BaseModel):
    """Разовый долг: новый клиент + выдача одного товара + сколько заплатил сразу."""
    name: str
    phone: str | None = None
    item: str
    qty: Decimal = Decimal("1")
    price: Decimal
    currency: str = "USD"
    paid: Decimal = Decimal("0")
    comment: str | None = None


class TransferItemIn(BaseModel):
    product_id: int | None = None  # None — товар не из каталога, тогда нужны name и price
    qty: Decimal
    price: Decimal | None = None
    name: str | None = None
    unit: str | None = None
    currency: str | None = None


class TransferIn(BaseModel):
    client_id: int
    items: list[TransferItemIn] = Field(min_length=1)
    comment: str | None = None
    direction: str = "out"  # out — отдал клиенту, in — купил у клиента


class ItemEditIn(BaseModel):
    item_id: int
    qty: Decimal | None = None
    price: Decimal | None = None


class TransferEditIn(BaseModel):
    items: list[ItemEditIn] = Field(min_length=1)


class CommentIn(BaseModel):
    comment: str | None = None


class DecisionIn(BaseModel):
    approve: bool
    comment: str | None = None


class FixItemIn(BaseModel):
    item_id: int
    qty: Decimal | None = None
    price: Decimal | None = None
    currency: str | None = None


class CorrectIn(BaseModel):
    """Исправление подтверждённой записи: нужен пароль владельца."""
    password: str
    amount: Decimal | None = None
    currency: str | None = None
    items: list[FixItemIn] | None = None
    comment: str | None = None


class PaymentIn(BaseModel):
    amount: Decimal
    currency: str
    comment: str | None = None


def dt(v: datetime | None) -> str | None:
    return v.isoformat() if v else None
