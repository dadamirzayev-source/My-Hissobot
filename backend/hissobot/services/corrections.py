"""Исправление уже подтверждённых записей. Только владелец и только после ввода пароля.

Журнал баланса не переписывается: разница проводится отдельными строками 'adjustment',
поэтому в истории видно, что было и что стало."""
import secrets
import time
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from hissobot.errors import DomainError, Forbidden
from hissobot.models import LedgerEntry, Owner, PaymentRequest, Payout, ReturnItem, ReturnRequest, Transfer
from hissobot.money import check_currency, fmt_money, fmt_qty, line_total, money, qty as to_qty
from hissobot.services import ledger
from hissobot.services.auth import verify_password
from hissobot.services.common import add_history, clean_comment, lock_client
from hissobot.services.stock import apply_movement, lock_products
from hissobot.services.transfers import totals_text

ZERO = Decimal("0")


_fails: dict[int, list[float]] = {}


def check_password(owner: Owner, password: str | None) -> None:
    """Пароль владельца. После 5 ошибок за 10 минут — пауза."""
    t = time.monotonic()
    recent = [x for x in _fails.get(owner.id, []) if t - x < 600]
    if len(recent) >= 5:
        raise Forbidden("Слишком много неверных паролей. Попробуйте через 10 минут")
    if not verify_password(password or "", owner.password_hash):
        _fails[owner.id] = recent + [t]
        raise Forbidden("Неверный пароль")
    _fails.pop(owner.id, None)


def _effective(db: Session, client_id: int, keys: list[str], prefix: str) -> dict[str, Decimal]:
    rows = db.execute(
        select(LedgerEntry.currency, func.sum(LedgerEntry.amount))
        .where(LedgerEntry.client_id == client_id,
               or_(LedgerEntry.source_key.in_(keys), LedgerEntry.source_key.like(prefix + "%")))
        .group_by(LedgerEntry.currency)
    ).all()
    return {c: Decimal(s) for c, s in rows}


def _post_diff(db: Session, client_id: int, keys: list[str], prefix: str, want: dict[str, Decimal]) -> bool:
    have = _effective(db, client_id, keys, prefix)
    tok = secrets.token_hex(4)
    changed = False
    for cur in sorted(set(have) | set(want)):
        d = want.get(cur, ZERO) - have.get(cur, ZERO)
        if d != 0:
            ledger.post(db, client_id, cur, d, "adjustment", f"{prefix}{tok}:{cur}")
            changed = True
    return changed


def _money_args(amount, currency) -> tuple[Decimal, str]:
    a = money(amount, "Сумма")
    if a <= 0:
        raise DomainError("Сумма должна быть больше нуля")
    return a, check_currency(currency)


def correct_payment(db: Session, owner: Owner, payment_id: int, password: str, amount, currency,
                    comment: str | None = None) -> PaymentRequest:
    check_password(owner, password)
    a, cur = _money_args(amount, currency)
    p = db.scalars(select(PaymentRequest).where(PaymentRequest.id == payment_id).with_for_update()).first()
    if p is None:
        raise DomainError("Оплата не найдена", 404)
    if p.status != "approved":
        raise DomainError("Исправить можно только подтверждённую оплату. Неподтверждённую можно просто отклонить")
    lock_client(db, p.client_id)
    old = fmt_money(p.amount, p.currency)
    if a == Decimal(p.amount) and cur == p.currency:
        raise DomainError("Ничего не изменилось")
    p.amount, p.currency = a, cur
    _post_diff(db, p.client_id, [f"payment:{p.id}"], f"fix:payment:{p.id}:", {cur: -a})
    add_history(db, p.client_id, "payment_corrected", "owner",
                f"Владелец исправил оплату №{p.id}: {old} → {fmt_money(a, cur)}", clean_comment(comment), "payment", p.id,
                text_uz=f"Egasi to‘lov №{p.id} ni tuzatdi: {fmt_money(a, cur, 'uz')}")
    db.commit()
    return p


def correct_payout(db: Session, owner: Owner, payout_id: int, password: str, amount, currency,
                   comment: str | None = None) -> Payout:
    check_password(owner, password)
    a, cur = _money_args(amount, currency)
    p = db.scalars(select(Payout).where(Payout.id == payout_id).with_for_update()).first()
    if p is None:
        raise DomainError("Запись не найдена", 404)
    if p.status != "confirmed":
        raise DomainError("Исправить можно только подтверждённую запись. Неподтверждённую можно отменить")
    lock_client(db, p.client_id)
    old = fmt_money(p.amount, p.currency)
    if a == Decimal(p.amount) and cur == p.currency:
        raise DomainError("Ничего не изменилось")
    p.amount, p.currency = a, cur
    _post_diff(db, p.client_id, [f"payout:{p.id}"], f"fix:payout:{p.id}:", {cur: a})
    add_history(db, p.client_id, "payout_corrected", "owner",
                f"Владелец исправил «отдал деньги» №{p.id}: {old} → {fmt_money(a, cur)}", clean_comment(comment),
                "payout", p.id, text_uz=f"Egasi pul berish №{p.id} ni tuzatdi: {fmt_money(a, cur, 'uz')}")
    db.commit()
    return p


def correct_transfer(db: Session, owner: Owner, transfer_id: int, password: str, changes: list[dict],
                     comment: str | None = None) -> Transfer:
    """changes: [{"item_id": 5, "qty": "2", "price": "10", "currency": "UZS"}] — любые поля можно не указывать."""
    check_password(owner, password)
    if not changes:
        raise DomainError("Нечего исправлять")
    t = db.scalars(select(Transfer).where(Transfer.id == transfer_id).with_for_update()).first()
    if t is None:
        raise DomainError("Сделка не найдена", 404)
    if t.status != "confirmed":
        raise DomainError("Исправить можно только подтверждённую сделку. Неподтверждённую можно изменить обычным способом")
    lock_client(db, t.client_id)
    items = {i.id: i for i in t.items}
    returned = dict(db.execute(
        select(ReturnItem.transfer_item_id, func.sum(ReturnItem.qty))
        .join(ReturnRequest, ReturnRequest.id == ReturnItem.return_request_id)
        .where(ReturnItem.transfer_item_id.in_(items.keys()), ReturnRequest.status.in_(("approved", "pending")))
        .group_by(ReturnItem.transfer_item_id)
    ).all())
    products = lock_products(db, [i.product_id for i in t.items if i.product_id])
    tok = secrets.token_hex(4)
    notes = []
    for ch in changes:
        i = items.get(int(ch.get("item_id") or 0))
        if i is None:
            raise DomainError("Строка сделки не найдена")
        q = to_qty(ch["qty"]) if ch.get("qty") not in (None, "") else Decimal(i.qty)
        price = money(ch["price"], "Цена") if ch.get("price") not in (None, "") else Decimal(i.unit_price)
        cur = check_currency(ch["currency"]) if ch.get("currency") else i.currency
        if q <= 0:
            raise DomainError("Количество должно быть больше нуля. Лишнюю строку поставьте в 1 и исправьте цену")
        if price < 0:
            raise DomainError("Цена не может быть отрицательной")
        back = Decimal(returned.get(i.id) or 0)
        if q < back:
            raise DomainError(f"«{i.product_name}»: клиент уже вернул {fmt_qty(back)}, меньше поставить нельзя")
        if q == Decimal(i.qty) and price == Decimal(i.unit_price) and cur == i.currency:
            continue
        delta = q - Decimal(i.qty)
        if delta and i.product_id:
            sign = -1 if t.direction == "out" else 1
            apply_movement(db, products[i.product_id], sign * delta, "adjustment",
                           source_key=f"fix:ti:{i.id}:{tok}", comment=f"Исправление сделки №{t.id}")
        notes.append(f"{i.product_name}: {fmt_qty(i.qty)} × {fmt_money(i.unit_price, i.currency)} → "
                     f"{fmt_qty(q)} × {fmt_money(price, cur)}")
        i.qty, i.unit_price, i.currency, i.line_total = q, price, cur, line_total(q, price)
    if not notes:
        raise DomainError("Ничего не изменилось")
    sign = -1 if t.direction == "in" else 1
    kind = "purchase" if t.direction == "in" else "transfer"
    want = {c: sign * v for c, v in ledger.sum_by_currency((i.currency, Decimal(i.line_total)) for i in t.items).items()}
    old_keys = [f"{kind}:{t.id}:{c}" for c in ("USD", "UZS")]
    _post_diff(db, t.client_id, old_keys, f"fix:transfer:{t.id}:", want)
    name = "покупку" if t.direction == "in" else "передачу"
    add_history(db, t.client_id, "transfer_corrected", "owner",
                f"Владелец исправил {name} №{t.id}: " + "; ".join(notes) + f". Итого {totals_text(t.items)}",
                clean_comment(comment), "transfer", t.id,
                text_uz=f"Egasi №{t.id} ni tuzatdi. Jami {totals_text(t.items, 'uz')}")
    db.commit()
    return t
