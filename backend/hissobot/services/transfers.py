"""Передача товара клиенту (direction="out") или покупка у клиента ("in").
Создаёт владелец, подтверждает или отклоняет клиент."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from hissobot.errors import DomainError, Forbidden, NotFound
from hissobot.models import Client, Transfer, TransferItem
from hissobot.money import check_currency, fmt_money, fmt_qty, line_total, money, qty as to_qty
from hissobot.services import ledger, prices
from hissobot.services.common import add_history, clean_comment, now
from hissobot.services.stock import apply_movement, lock_products, reserved_map

ZERO = Decimal("0")


@dataclass
class Decision:
    obj: object
    changed: bool  # False — заявка уже была обработана раньше, ничего не записано
    status: str = ""

    def __post_init__(self):
        self.status = self.obj.status


def totals_text(items, lang: str = "ru") -> str:
    sums = ledger.sum_by_currency((i.currency, Decimal(i.line_total)) for i in items)
    return ", ".join(fmt_money(v, c, lang) for c, v in sorted(sums.items()))


def _name(t, lang: str = "ru") -> str:
    if t.direction == "in":
        return f"Покупка №{t.id}" if lang == "ru" else f"Xarid №{t.id}"
    return f"Передача №{t.id}" if lang == "ru" else f"Tovar berish №{t.id}"


def create_transfer(db: Session, client_id: int, items: list[dict], comment: str | None = None,
                    direction: str = "out") -> Transfer:
    """items: [{"product_id": 1, "qty": "2", "price": "10.50" (необязательно)}]
    или товар не из каталога: {"name": "Ваза", "unit": "шт", "qty": "2", "price": "5", "currency": "USD"}.
    direction="in" — владелец покупает товар у клиента: склад не проверяется, товар придёт после подтверждения."""
    if direction not in ("out", "in"):
        raise DomainError("Неизвестный тип операции")
    if not items:
        raise DomainError("Добавьте хотя бы один товар")
    client = db.get(Client, client_id)
    if client is None or client.archived:
        raise NotFound("Клиент не найден")
    if client.telegram_id is None:
        raise DomainError("Клиент ещё не подключил Telegram: отправьте ему приглашение")
    comment = clean_comment(comment)

    wanted: dict[int, Decimal] = {}
    parsed = []
    for it in items:
        q = to_qty(it.get("qty"))
        if q <= 0:
            raise DomainError("Количество должно быть больше нуля")
        price = it.get("price")
        price = money(price, "Цена") if price not in (None, "") else None
        if price is not None and price < 0:
            raise DomainError("Цена не может быть отрицательной")
        if it.get("product_id") not in (None, ""):
            pid = int(it["product_id"])
            parsed.append((pid, q, price, None))
            wanted[pid] = wanted.get(pid, ZERO) + q
        else:  # товар не из каталога: название, единица, цена и валюта вписаны вручную
            name = (it.get("name") or "").strip()
            if not name:
                raise DomainError("Выберите товар из каталога или напишите его название")
            if price is None:
                raise DomainError(f"«{name}»: укажите цену за единицу")
            unit = (it.get("unit") or "шт").strip()[:20] or "шт"
            parsed.append((None, q, price, (name[:200], unit, check_currency(it.get("currency") or "USD"))))

    products = lock_products(db, wanted.keys()) if wanted else {}
    reserved = reserved_map(db, wanted.keys()) if direction == "out" and wanted else {}
    for pid, q in wanted.items() if direction == "out" else ():
        p = products[pid]
        if not p.is_active:
            raise DomainError(f"Товар «{p.name}» скрыт из каталога")
        available = Decimal(p.stock_qty) - reserved.get(pid, ZERO)
        if q > available:
            raise DomainError(
                f"«{p.name}»: можно передать только {fmt_qty(available)} {p.unit} (на складе {fmt_qty(p.stock_qty)})"
            )

    agreed = prices.client_prices(db, client_id, direction)
    t = Transfer(client_id=client_id, status="pending", direction=direction, owner_comment=comment, created_at=now())
    for pid, q, price, free in parsed:
        if pid is None:
            name, unit, cur = free
            t.items.append(TransferItem(product_id=None, product_name=name, unit=unit, qty=q, unit_price=price,
                                        currency=cur, line_total=line_total(q, price)))
            continue
        p = products[pid]
        if price is None:
            price = agreed.get(pid, prices.standard_price(p, direction))
        else:
            prices.remember(db, client_id, p, direction, price)  # договорная цена клиента
        t.items.append(TransferItem(
            product_id=pid, product_name=p.name, unit=p.unit, qty=q, unit_price=price,
            currency=p.currency, line_total=line_total(q, price),
        ))
    db.add(t)
    db.flush()
    add_history(db, client_id, "transfer_created", "owner",
                f"{_name(t)} на {totals_text(t.items)} — ждёт подтверждения клиента",
                comment, "transfer", t.id,
                text_uz=f"{_name(t, 'uz')}, {totals_text(t.items, 'uz')} — mijoz tasdig‘ini kutmoqda")
    db.commit()
    return t


def get_transfer(db: Session, transfer_id: int, client_id: int | None = None) -> Transfer:
    t = db.scalars(select(Transfer).options(selectinload(Transfer.items)).where(Transfer.id == transfer_id)).first()
    if t is None or (client_id is not None and t.client_id != client_id):
        raise NotFound("Передача не найдена")
    return t


def _lock(db: Session, transfer_id: int) -> Transfer:
    t = db.scalars(select(Transfer).where(Transfer.id == transfer_id).with_for_update()).first()
    if t is None:
        raise NotFound("Передача не найдена")
    return t


def client_decide(db: Session, transfer_id: int, client_id: int, accept: bool, comment: str | None = None) -> Decision:
    """Клиент подтверждает получение (accept=True) или отказывается."""
    comment = clean_comment(comment)
    t = _lock(db, transfer_id)
    if t.client_id != client_id:
        db.rollback()
        raise Forbidden("Это не ваша передача")
    if t.status != "pending":
        d = Decision(t, False)
        db.rollback()
        return d
    if accept and t.direction == "in":
        # покупка у клиента: товар приходит на склад, долг клиента уменьшается (или владелец становится должен)
        products = lock_products(db, [i.product_id for i in t.items if i.product_id])
        for i in (i for i in t.items if i.product_id):
            apply_movement(db, products[i.product_id], Decimal(i.qty), "purchase",
                           source_key=f"purchase_item:{i.id}", comment=f"Покупка №{t.id} у клиента", actor="client")
        for cur, total in ledger.sum_by_currency((i.currency, Decimal(i.line_total)) for i in t.items).items():
            ledger.post(db, t.client_id, cur, -total, "purchase", f"purchase:{t.id}:{cur}")
        t.status = "confirmed"
        text = f"Клиент подтвердил продажу владельцу (покупка №{t.id}) на {totals_text(t.items)}"
        text_uz = f"Mijoz egasiga sotganini tasdiqladi (xarid №{t.id}): {totals_text(t.items, 'uz')}"
        kind = "transfer_confirmed"
    elif accept:
        products = lock_products(db, [i.product_id for i in t.items if i.product_id])
        for i in (i for i in t.items if i.product_id):
            apply_movement(db, products[i.product_id], -Decimal(i.qty), "transfer",
                           source_key=f"transfer_item:{i.id}", comment=f"Передача №{t.id}", actor="client")
        for cur, total in ledger.sum_by_currency((i.currency, Decimal(i.line_total)) for i in t.items).items():
            ledger.post(db, t.client_id, cur, total, "transfer", f"transfer:{t.id}:{cur}")
        t.status = "confirmed"
        text = f"Клиент подтвердил получение по передаче №{t.id} на {totals_text(t.items)}"
        text_uz = f"Mijoz tovar berish №{t.id} bo‘yicha qabul qilganini tasdiqladi: {totals_text(t.items, 'uz')}"
        kind = "transfer_confirmed"
    else:
        t.status = "rejected"
        text = f"Клиент отклонил: {_name(t).lower()}"
        text_uz = f"Mijoz rad etdi: {_name(t, 'uz')}"
        kind = "transfer_rejected"
    t.client_comment = comment
    t.decided_at = now()
    add_history(db, t.client_id, kind, "client", text, comment, "transfer", t.id, text_uz=text_uz)
    db.commit()
    return Decision(t, True)


def cancel_transfer(db: Session, transfer_id: int, comment: str | None = None) -> Decision:
    comment = clean_comment(comment)
    t = _lock(db, transfer_id)
    if t.status != "pending":
        d = Decision(t, False)
        db.rollback()
        if d.status == "cancelled":
            return d
        raise DomainError("Отменить можно только то, что клиент ещё не подтвердил")
    t.status = "cancelled"
    t.decided_at = now()
    add_history(db, t.client_id, "transfer_cancelled", "owner", f"Владелец отменил: {_name(t).lower()}",
                comment, "transfer", t.id, text_uz=f"Egasi bekor qildi: {_name(t, 'uz')}")
    db.commit()
    return Decision(t, True)


def list_transfers(db: Session, client_id: int | None = None, status: str | None = None, limit: int = 100):
    q = select(Transfer).options(selectinload(Transfer.items)).order_by(Transfer.id.desc()).limit(limit)
    if client_id:
        q = q.where(Transfer.client_id == client_id)
    if status:
        q = q.where(Transfer.status == status)
    return list(db.scalars(q).all())
