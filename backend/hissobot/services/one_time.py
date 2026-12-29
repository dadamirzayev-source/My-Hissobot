"""Разовые клиенты: человек один раз взял товар (инвертор, аккумулятор) и остался должен.

Одним действием: новый клиент (тип one_time) + выдача товара + оплата, если заплатил сразу.
Telegram такому клиенту не нужен. Кто всё оплатил, в списке уходит в «Архив: всё оплатили»."""

from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from hissobot.errors import DomainError
from hissobot.models import Client
from hissobot.money import check_currency
from hissobot.services import clients, payments, transfers


def _dec(v, what: str) -> Decimal:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise DomainError(f"Неверное число: {what}") from None


def create_debt(db: Session, name: str, phone: str | None, item: str, qty, price, currency: str,
                paid=0, comment: str | None = None) -> Client:
    # сначала всё проверяем, чтобы не создать клиента без сделки
    item = (item or "").strip()
    if not item:
        raise DomainError("Напишите, что взял клиент")
    q, pr, pd = _dec(qty, "количество"), _dec(price, "цена"), _dec(paid or 0, "оплата")
    if q <= 0 or q != q.to_integral_value():
        raise DomainError("Количество — целое число штук")
    if pr <= 0:
        raise DomainError("Укажите цену")
    if pd < 0:
        raise DomainError("Оплата не может быть меньше нуля")
    if pd > q * pr:
        raise DomainError("Заплатил больше, чем стоит товар")
    cur = check_currency(currency)
    c = clients.create_client(db, name, phone, comment, kind="one_time")
    transfers.create_transfer(db, c.id, [{"name": item, "unit": "шт", "qty": str(q), "price": str(pr), "currency": cur}],
                              comment)
    if pd > 0:
        payments.owner_record(db, c.id, str(pd), cur, "сразу" if not comment else None)
    db.refresh(c)
    return c
