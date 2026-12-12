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
    direction="in" — владелец покупает товар у клиента. Записывается сразу (без подтверждения клиента)."""
    if direction not in ("out", "in"):
        raise DomainError("Неизвестный тип операции")
    if not items:
        raise DomainError("Добавьте хотя бы один товар")
    client = db.get(Client, client_id)
    if client is None or client.archived:
        raise NotFound("Клиент не найден")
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
    # владелец записывает — сразу проводится (склад и баланс); клиент получает уведомление и может оставить комментарий
    _apply(db, t, True, "owner")
    t.decided_at = now()
    verb, verb_uz = ("Купил у клиента", "Mijozdan sotib olindi") if direction == "in" else ("Передал клиенту", "Mijozga berildi")
    add_history(db, client_id, "transfer_confirmed", "owner",
                f"{verb}: {_name(t).lower()} на {totals_text(t.items)}", comment, "transfer", t.id,
                text_uz=f"{verb_uz}: {_name(t, 'uz')}, {totals_text(t.items, 'uz')}")
    db.commit()
    return t


def client_goods(db: Session, client_id: int, items: list[dict], comment: str | None = None,
                 direction: str = "in") -> Transfer:
    """Клиент в боте пишет, что отдал владельцу товар (direction='in', покупка у клиента)
    или получил от владельца товар (direction='out'). Название, штуки, цена за штуку вписаны вручную,
    склад не меняется. Подтверждает владелец."""
    if direction not in ("in", "out"):
        raise DomainError("Неизвестный тип операции")
    if not items:
        raise DomainError("Добавьте хотя бы один товар")
    client = db.get(Client, client_id)
    if client is None or client.archived:
        raise NotFound("Клиент не найден")
    comment = clean_comment(comment)
    t = Transfer(client_id=client_id, status="pending", direction=direction, awaiting="owner", created_by="client",
                 client_comment=comment, created_at=now())
    for it in items:
        name = (it.get("name") or "").strip()[:200]
        if not name:
            raise DomainError("Напишите название товара")
        q = to_qty(it.get("qty"))
        if q <= 0:
            raise DomainError("Количество должно быть больше нуля")
        price = money(it.get("price"), "Цена")
        if price < 0:
            raise DomainError("Цена не может быть отрицательной")
        t.items.append(TransferItem(product_id=None, product_name=name, unit="шт", qty=q, unit_price=price,
                                    currency=check_currency(it.get("currency") or "USD"), line_total=line_total(q, price)))
    db.add(t)
    db.flush()
    if direction == "in":
        text = f"Клиент отдал товар (покупка №{t.id}) на {totals_text(t.items)} — ждёт подтверждения владельца"
        text_uz = f"Mijoz tovar berdi (xarid №{t.id}), {totals_text(t.items, 'uz')} — tasdiq kutilmoqda"
    else:
        text = f"Клиент получил товар (передача №{t.id}) на {totals_text(t.items)} — ждёт подтверждения владельца"
        text_uz = f"Mijoz tovar oldi (№{t.id}), {totals_text(t.items, 'uz')} — tasdiq kutilmoqda"
    add_history(db, client_id, "transfer_created", "client", text, comment, "transfer", t.id, text_uz=text_uz)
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


def _apply(db: Session, t: Transfer, accept: bool, actor: str) -> tuple[str, str, str]:
    """Применить решение по сделке. Возвращает (kind, text, text_uz) для истории."""
    who_ru, who_uz = ("Клиент", "Mijoz") if actor == "client" else ("Владелец", "Nano Energy")
    if accept and t.direction == "in":
        # покупка у клиента: товар приходит на склад, долг клиента уменьшается (или владелец становится должен)
        products = lock_products(db, [i.product_id for i in t.items if i.product_id])
        for i in (i for i in t.items if i.product_id):
            apply_movement(db, products[i.product_id], Decimal(i.qty), "purchase",
                           source_key=f"purchase_item:{i.id}", comment=f"Покупка №{t.id} у клиента", actor=actor)
        for cur, total in ledger.sum_by_currency((i.currency, Decimal(i.line_total)) for i in t.items).items():
            ledger.post(db, t.client_id, cur, -total, "purchase", f"purchase:{t.id}:{cur}")
        t.status = "confirmed"
        return ("transfer_confirmed", f"{who_ru} подтвердил покупку №{t.id} на {totals_text(t.items)}",
                f"{who_uz} xarid №{t.id} ni tasdiqladi: {totals_text(t.items, 'uz')}")
    if accept:
        products = lock_products(db, [i.product_id for i in t.items if i.product_id])
        for i in (i for i in t.items if i.product_id):
            apply_movement(db, products[i.product_id], -Decimal(i.qty), "transfer",
                           source_key=f"transfer_item:{i.id}", comment=f"Передача №{t.id}", actor=actor)
        for cur, total in ledger.sum_by_currency((i.currency, Decimal(i.line_total)) for i in t.items).items():
            ledger.post(db, t.client_id, cur, total, "transfer", f"transfer:{t.id}:{cur}")
        t.status = "confirmed"
        return ("transfer_confirmed", f"{who_ru} подтвердил передачу №{t.id} на {totals_text(t.items)}",
                f"{who_uz} tovar berish №{t.id} ni tasdiqladi: {totals_text(t.items, 'uz')}")
    t.status = "rejected"
    return "transfer_rejected", f"{who_ru} отклонил: {_name(t).lower()}", f"{who_uz} rad etdi: {_name(t, 'uz')}"


def client_decide(db: Session, transfer_id: int, client_id: int, accept: bool, comment: str | None = None) -> Decision:
    """Клиент подтверждает сделку (accept=True) или отказывается."""
    comment = clean_comment(comment)
    t = _lock(db, transfer_id)
    if t.client_id != client_id:
        db.rollback()
        raise Forbidden("Это не ваша передача")
    if t.status != "pending":
        d = Decision(t, False)
        db.rollback()
        return d
    if t.awaiting != "client":
        db.rollback()
        raise DomainError("Вы изменили сделку — теперь её должен подтвердить владелец")
    kind, text, text_uz = _apply(db, t, accept, "client")
    t.client_comment = comment
    t.decided_at = now()
    add_history(db, t.client_id, kind, "client", text, comment, "transfer", t.id, text_uz=text_uz)
    db.commit()
    return Decision(t, True)


def owner_decide(db: Session, transfer_id: int, accept: bool, comment: str | None = None) -> Decision:
    """Владелец подтверждает сделку, которую изменил клиент."""
    comment = clean_comment(comment)
    t = _lock(db, transfer_id)
    if t.status != "pending":
        d = Decision(t, False)
        db.rollback()
        return d
    if t.awaiting != "owner":
        db.rollback()
        raise DomainError("Сделка ждёт подтверждения клиента")
    kind, text, text_uz = _apply(db, t, accept, "owner")
    t.decided_at = now()
    add_history(db, t.client_id, kind, "owner", text, comment, "transfer", t.id, text_uz=text_uz)
    db.commit()
    return Decision(t, True)


def edit_items(db: Session, transfer_id: int, changes: list[dict], by: str, client_id: int | None = None) -> Transfer:
    """Изменить количество и/или цену строк сделки до подтверждения.
    changes: [{"item_id": 5, "qty": "3", "price": "9.50"}]. После изменения сделку подтверждает другая сторона."""
    if by != "owner":
        raise Forbidden("Изменить сделку может только владелец")
    t = _lock(db, transfer_id)
    if t.status != "pending":
        db.rollback()
        raise DomainError("Сделка уже подтверждена или закрыта — изменить нельзя")
    if not changes:
        db.rollback()
        raise DomainError("Нет изменений")
    items = {i.id: i for i in t.items}
    notes_ru, notes_uz = [], []
    for ch in changes:
        i = items.get(int(ch["item_id"]))
        if i is None:
            db.rollback()
            raise NotFound("Строка сделки не найдена")
        q = to_qty(ch["qty"]) if ch.get("qty") not in (None, "") else Decimal(i.qty)
        pr = money(ch["price"], "Цена") if ch.get("price") not in (None, "") else Decimal(i.unit_price)
        if q <= 0:
            db.rollback()
            raise DomainError("Количество должно быть больше нуля")
        if pr < 0:
            db.rollback()
            raise DomainError("Цена не может быть отрицательной")
        if q == Decimal(i.qty) and pr == Decimal(i.unit_price):
            continue
        if t.direction == "out" and i.product_id and q > Decimal(i.qty):
            p = lock_products(db, [i.product_id])[i.product_id]
            free = Decimal(p.stock_qty) - reserved_map(db, [p.id]).get(p.id, ZERO) + Decimal(i.qty)
            if q > free:
                db.rollback()
                raise DomainError(f"«{p.name}»: на складе можно взять только {fmt_qty(free)} {p.unit}")
        notes_ru.append(f"{i.product_name}: {fmt_qty(i.qty)} × {fmt_money(i.unit_price, i.currency)} → "
                        f"{fmt_qty(q)} × {fmt_money(pr, i.currency)}")
        notes_uz.append(f"{i.product_name}: {fmt_qty(i.qty)} × {fmt_money(i.unit_price, i.currency, 'uz')} → "
                        f"{fmt_qty(q)} × {fmt_money(pr, i.currency, 'uz')}")
        i.qty, i.unit_price, i.line_total = q, pr, line_total(q, pr)
        if by == "owner" and i.product_id:
            from hissobot.models import Product
            prices.remember(db, t.client_id, db.get(Product, i.product_id), t.direction, pr)
    if not notes_ru:
        db.rollback()
        raise DomainError("Ничего не изменилось")
    t.awaiting = "owner" if by == "client" else "client"
    who_ru, who_uz = ("Клиент", "Mijoz") if by == "client" else ("Владелец", "Nano Energy")
    wait_ru = "ждёт подтверждения владельца" if by == "client" else "ждёт подтверждения клиента"
    wait_uz = "tasdiq kutilmoqda" if by == "client" else "mijoz tasdig‘ini kutmoqda"
    add_history(db, t.client_id, "transfer_edited", by,
                f"{who_ru} изменил {_name(t).lower()}: " + "; ".join(notes_ru) + f". Итого {totals_text(t.items)} — {wait_ru}",
                None, "transfer", t.id,
                text_uz=f"{who_uz} o‘zgartirdi ({_name(t, 'uz')}): " + "; ".join(notes_uz)
                + f". Jami {totals_text(t.items, 'uz')} — {wait_uz}")
    db.commit()
    return t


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
                comment, "transfer", t.id, text_uz=f"Bekor qilindi: {_name(t, 'uz')}")
    db.commit()
    return Decision(t, True)


def list_transfers(db: Session, client_id: int | None = None, status: str | None = None, limit: int = 100):
    q = select(Transfer).options(selectinload(Transfer.items)).order_by(Transfer.id.desc()).limit(limit)
    if client_id:
        q = q.where(Transfer.client_id == client_id)
    if status:
        q = q.where(Transfer.status == status)
    return list(db.scalars(q).all())
