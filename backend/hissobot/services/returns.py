"""Возврат товара: клиент подаёт заявку, владелец одобряет или отклоняет.

Сумма возврата = количество × ИСХОДНАЯ цена строки передачи (не текущая цена каталога).
Вернуть можно не больше, чем на руках минус уже поданные заявки.
"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from hissobot.errors import DomainError, Forbidden, NotFound
from hissobot.models import ReturnItem, ReturnRequest
from hissobot.money import fmt_qty, line_total, qty as to_qty
from hissobot.services import ledger
from hissobot.services.common import add_history, clean_comment, lock_client, now
from hissobot.services.holdings import client_holdings
from hissobot.services.stock import apply_movement, lock_products
from hissobot.services.transfers import Decision, totals_text

ZERO = Decimal("0")


def create_request(db: Session, client_id: int, items: list[dict], comment: str | None = None) -> ReturnRequest:
    """items: [{"transfer_item_id": 5, "qty": "1"}] или [{"product_id": 2, "qty": "1"}]
    (во втором случае берутся самые ранние строки передач этого товара)."""
    if not items:
        raise DomainError("Укажите, что возвращаете")
    comment = clean_comment(comment)
    lock_client(db, client_id)  # одна заявка за раз — нельзя обойти лимит параллельными запросами
    holdings = {h.transfer_item_id: h for h in client_holdings(db, client_id)}
    left = {k: h.returnable for k, h in holdings.items()}

    lines: list[tuple[int, Decimal]] = []
    for it in items:
        q = to_qty(it["qty"])
        if q <= 0:
            raise DomainError("Количество должно быть больше нуля")
        if it.get("transfer_item_id"):
            tid = int(it["transfer_item_id"])
            h = holdings.get(tid)
            if h is None:
                raise DomainError("Этого товара нет у вас на руках")
            if q > left[tid]:
                raise DomainError(
                    f"«{h.product_name}»: можно вернуть не больше {fmt_qty(left[tid])} {h.unit}"
                )
            left[tid] -= q
            lines.append((tid, q))
        else:
            pid = int(it["product_id"])
            cand = [h for h in holdings.values() if h.product_id == pid]
            total = sum((left[h.transfer_item_id] for h in cand), ZERO)
            if not cand or q > total:
                name = cand[0].product_name if cand else "Товар"
                raise DomainError(f"«{name}»: можно вернуть не больше {fmt_qty(total)}")
            rest = q
            for h in cand:  # самые ранние сначала
                take = min(rest, left[h.transfer_item_id])
                if take > 0:
                    left[h.transfer_item_id] -= take
                    lines.append((h.transfer_item_id, take))
                    rest -= take
                if rest == 0:
                    break

    r = ReturnRequest(client_id=client_id, status="pending", client_comment=comment, created_at=now())
    for tid, q in lines:
        h = holdings[tid]
        r.items.append(ReturnItem(transfer_item_id=tid, qty=q, unit_price=h.unit_price, currency=h.currency,
                                  line_total=line_total(q, h.unit_price)))
    db.add(r)
    db.flush()
    add_history(db, client_id, "return_requested", "client",
                f"Клиент просит принять возврат: {describe(r, holdings)} на {totals_text(r.items)} (заявка №{r.id})",
                comment, "return", r.id,
                text_uz=f"Mijoz tovarni qaytarmoqchi: {describe(r, holdings)}, {totals_text(r.items, 'uz')} (ariza №{r.id})")
    db.commit()
    return r


def client_edit(db: Session, return_id: int, client_id: int, item_id: int, qty) -> ReturnRequest:
    """Клиент меняет количество в своей заявке на возврат, пока владелец её не принял."""
    q = to_qty(qty)
    if q <= 0:
        raise DomainError("Количество должно быть больше нуля")
    lock_client(db, client_id)
    r = _lock(db, return_id)
    if r.client_id != client_id:
        db.rollback()
        raise Forbidden("Это не ваша заявка")
    if r.status != "pending":
        db.rollback()
        raise DomainError("Заявка уже обработана — изменить нельзя")
    i = next((x for x in r.items if x.id == int(item_id)), None)
    if i is None:
        db.rollback()
        raise NotFound("Строка заявки не найдена")
    h = {x.transfer_item_id: x for x in client_holdings(db, client_id)}.get(i.transfer_item_id)
    limit = (h.returnable if h else ZERO) + Decimal(i.qty)
    if q > limit:
        db.rollback()
        raise DomainError(f"Можно вернуть не больше {fmt_qty(limit)}")
    old = fmt_qty(i.qty)
    i.qty, i.line_total = q, line_total(q, Decimal(i.unit_price))
    add_history(db, client_id, "return_edited", "client",
                f"Клиент изменил заявку на возврат №{r.id}: {i.transfer_item.product_name} {old} → {fmt_qty(q)}",
                None, "return", r.id,
                text_uz=f"Mijoz qaytarish arizasi №{r.id} ni o‘zgartirdi: {i.transfer_item.product_name} {fmt_qty(q)}")
    db.commit()
    return r


def describe(r: ReturnRequest, holdings: dict | None = None) -> str:
    parts = []
    for i in r.items:
        ti = holdings[i.transfer_item_id] if holdings and i.transfer_item_id in holdings else i.transfer_item
        parts.append(f"{ti.product_name} × {fmt_qty(i.qty)}")
    return ", ".join(parts)


def _lock(db: Session, rid: int) -> ReturnRequest:
    r = db.scalars(select(ReturnRequest).where(ReturnRequest.id == rid).with_for_update()).first()
    if r is None:
        raise NotFound("Заявка на возврат не найдена")
    return r


def owner_decide(db: Session, rid: int, approve: bool, comment: str | None = None) -> Decision:
    comment = clean_comment(comment)
    r = _lock(db, rid)
    if r.status != "pending":
        d = Decision(r, False)
        db.rollback()
        return d
    if approve:
        lock_client(db, r.client_id)
        holdings = {h.transfer_item_id: h for h in client_holdings(db, r.client_id)}
        for i in r.items:  # проверка ещё раз: на руках должно хватать
            h = holdings.get(i.transfer_item_id)
            if h is None or Decimal(i.qty) > h.on_hand:
                db.rollback()
                raise DomainError("Нельзя вернуть больше, чем клиент получил")
        products = lock_products(db, [i.transfer_item.product_id for i in r.items if i.transfer_item.product_id])
        for i in (i for i in r.items if i.transfer_item.product_id):  # товар не из каталога склад не меняет
            apply_movement(db, products[i.transfer_item.product_id], Decimal(i.qty), "return",
                           source_key=f"return_item:{i.id}", comment=f"Возврат №{r.id}", actor="owner")
        for cur, total in ledger.sum_by_currency((i.currency, Decimal(i.line_total)) for i in r.items).items():
            ledger.post(db, r.client_id, cur, -total, "return", f"return:{r.id}:{cur}")
        r.status = "approved"
        text, kind = f"Владелец принял возврат №{r.id}: {describe(r)} на {totals_text(r.items)}", "return_approved"
        text_uz = f"Egasi qaytarish №{r.id} ni qabul qildi: {describe(r)}, {totals_text(r.items, 'uz')}"
    else:
        r.status = "rejected"
        text, kind = f"Владелец отклонил возврат №{r.id}: {describe(r)}", "return_rejected"
        text_uz = f"Egasi qaytarish №{r.id} ni rad etdi: {describe(r)}"
    r.owner_comment = comment
    r.decided_at = now()
    add_history(db, r.client_id, kind, "owner", text, comment, "return", r.id, text_uz=text_uz)
    db.commit()
    return Decision(r, True)


def client_cancel(db: Session, rid: int, client_id: int) -> Decision:
    r = _lock(db, rid)
    if r.client_id != client_id:
        db.rollback()
        raise Forbidden("Это не ваша заявка")
    if r.status != "pending":
        d = Decision(r, False)
        db.rollback()
        return d
    r.status = "cancelled"
    r.decided_at = now()
    add_history(db, r.client_id, "return_cancelled", "client", f"Клиент отменил заявку на возврат №{r.id}",
                None, "return", r.id, text_uz=f"Mijoz qaytarish arizasi №{r.id} ni bekor qildi")
    db.commit()
    return Decision(r, True)


def get(db: Session, rid: int, client_id: int | None = None) -> ReturnRequest:
    r = db.scalars(select(ReturnRequest).options(selectinload(ReturnRequest.items)).where(ReturnRequest.id == rid)).first()
    if r is None or (client_id is not None and r.client_id != client_id):
        raise NotFound("Заявка на возврат не найдена")
    return r


def list_requests(db: Session, status: str | None = None, client_id: int | None = None, limit: int = 100):
    q = select(ReturnRequest).options(selectinload(ReturnRequest.items)).order_by(ReturnRequest.id.desc()).limit(limit)
    if status:
        q = q.where(ReturnRequest.status == status)
    if client_id:
        q = q.where(ReturnRequest.client_id == client_id)
    return list(db.scalars(q).all())
