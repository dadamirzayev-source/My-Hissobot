"""Владелец отдал деньги клиенту (например, за купленный у него товар).

Записывает владелец, клиент подтверждает получение в боте. До подтверждения баланс не меняется.
После подтверждения: долг клиента растёт на сумму (или уменьшается долг владельца перед клиентом).
"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.errors import DomainError, Forbidden, NotFound
from hissobot.models import Payout
from hissobot.money import check_currency, fmt_money, money
from hissobot.services import ledger
from hissobot.services.common import add_history, clean_comment, lock_client, now
from hissobot.services.transfers import Decision


def create(db: Session, client_id: int, amount, currency: str, comment: str | None = None) -> Payout:
    a = money(amount, "Сумма")
    if a <= 0:
        raise DomainError("Сумма должна быть больше нуля")
    cur, comment = check_currency(currency), clean_comment(comment)
    c = lock_client(db, client_id)
    if c.archived:
        raise NotFound("Клиент не найден")
    if c.telegram_id is None:
        raise DomainError("Клиент ещё не подключил Telegram: отправьте ему приглашение")
    p = Payout(client_id=client_id, amount=a, currency=cur, status="pending", owner_comment=comment, created_at=now())
    db.add(p)
    db.flush()
    add_history(db, client_id, "payout_created", "owner",
                f"Владелец отдал клиенту {fmt_money(a, cur)} (№{p.id}) — ждёт подтверждения клиента",
                comment, "payout", p.id,
                text_uz=f"Egasi mijozga {fmt_money(a, cur, 'uz')} berdi (№{p.id}) — mijoz tasdig‘ini kutmoqda")
    db.commit()
    return p


def client_report(db: Session, client_id: int, amount, currency: str, comment: str | None = None) -> Payout:
    """Клиент в боте пишет «получил деньги от владельца». Баланс меняется после подтверждения владельцем."""
    a = money(amount, "Сумма")
    if a <= 0:
        raise DomainError("Сумма должна быть больше нуля")
    cur, comment = check_currency(currency), clean_comment(comment)
    c = lock_client(db, client_id)
    if c.archived:
        raise NotFound("Клиент не найден")
    p = Payout(client_id=client_id, amount=a, currency=cur, status="pending", created_by="client",
               client_comment=comment, created_at=now())
    db.add(p)
    db.flush()
    add_history(db, client_id, "payout_created", "client",
                f"Клиент получил от владельца {fmt_money(a, cur)} (№{p.id}) — ждёт подтверждения владельца",
                comment, "payout", p.id,
                text_uz=f"Mijoz egasidan {fmt_money(a, cur, 'uz')} oldi (№{p.id}) — egasi tasdig‘ini kutmoqda")
    db.commit()
    return p


def owner_decide(db: Session, payout_id: int, accept: bool, comment: str | None = None) -> Decision:
    """Владелец подтверждает или отклоняет «получил деньги», которое записал клиент."""
    comment = clean_comment(comment)
    p = _lock(db, payout_id)
    if p.status != "pending":
        d = Decision(p, False)
        db.rollback()
        return d
    if p.created_by != "client":
        db.rollback()
        raise DomainError("Эту запись подтверждает клиент")
    amount = fmt_money(p.amount, p.currency)
    if accept:
        ledger.post(db, p.client_id, p.currency, Decimal(p.amount), "payout", f"payout:{p.id}")
        p.status = "confirmed"
        kind, text = "payout_confirmed", f"Владелец подтвердил: клиент получил {amount} (№{p.id})"
        text_uz = f"Egasi tasdiqladi: mijoz {fmt_money(p.amount, p.currency, 'uz')} oldi (№{p.id})"
    else:
        p.status = "rejected"
        kind, text = "payout_rejected", f"Владелец не подтвердил выдачу {amount} (№{p.id})"
        text_uz = f"Egasi {fmt_money(p.amount, p.currency, 'uz')} berilganini tasdiqlamadi (№{p.id})"
    p.owner_comment = comment
    p.decided_at = now()
    add_history(db, p.client_id, kind, "owner", text, comment, "payout", p.id, text_uz=text_uz)
    db.commit()
    return Decision(p, True)


def get(db: Session, payout_id: int, client_id: int | None = None) -> Payout:
    p = db.get(Payout, payout_id)
    if p is None or (client_id is not None and p.client_id != client_id):
        raise NotFound("Запись о выдаче денег не найдена")
    return p


def _lock(db: Session, payout_id: int) -> Payout:
    p = db.scalars(select(Payout).where(Payout.id == payout_id).with_for_update()).first()
    if p is None:
        raise NotFound("Запись о выдаче денег не найдена")
    return p


def client_decide(db: Session, payout_id: int, client_id: int, accept: bool, comment: str | None = None) -> Decision:
    comment = clean_comment(comment)
    p = _lock(db, payout_id)
    if p.client_id != client_id:
        db.rollback()
        raise Forbidden("Это не ваша запись")
    if p.status != "pending":
        d = Decision(p, False)
        db.rollback()
        return d
    if p.created_by == "client":
        db.rollback()
        raise DomainError("Это вы записали — подтверждает владелец")
    amount = fmt_money(p.amount, p.currency)
    if accept:
        ledger.post(db, p.client_id, p.currency, Decimal(p.amount), "payout", f"payout:{p.id}")
        p.status = "confirmed"
        kind, text = "payout_confirmed", f"Клиент подтвердил, что получил {amount} (№{p.id})"
        text_uz = f"Mijoz {fmt_money(p.amount, p.currency, 'uz')} olganini tasdiqladi (№{p.id})"
    else:
        p.status = "rejected"
        kind, text = "payout_rejected", f"Клиент не подтвердил получение {amount} (№{p.id})"
        text_uz = f"Mijoz {fmt_money(p.amount, p.currency, 'uz')} olganini tasdiqlamadi (№{p.id})"
    p.client_comment = comment
    p.decided_at = now()
    add_history(db, p.client_id, kind, "client", text, comment, "payout", p.id, text_uz=text_uz)
    db.commit()
    return Decision(p, True)


def edit(db: Session, payout_id: int, amount, currency: str, comment: str | None = None) -> Payout:
    """Владелец меняет сумму/валюту, пока клиент не подтвердил."""
    a = money(amount, "Сумма")
    if a <= 0:
        raise DomainError("Сумма должна быть больше нуля")
    cur = check_currency(currency)
    p = _lock(db, payout_id)
    if p.created_by == "client":
        db.rollback()
        raise DomainError("Это записал клиент — подтвердите или отклоните")
    if p.status != "pending":
        db.rollback()
        raise DomainError("Клиент уже ответил — так изменить нельзя. Подтверждённое исправляется через ✏️ в истории")
    if a == Decimal(p.amount) and cur == p.currency:
        db.rollback()
        raise DomainError("Ничего не изменилось")
    old = fmt_money(p.amount, p.currency)
    p.amount, p.currency = a, cur
    add_history(db, p.client_id, "payout_edited", "owner",
                f"Владелец изменил «отдал деньги» №{p.id}: {old} → {fmt_money(a, cur)} — ждёт подтверждения клиента",
                clean_comment(comment), "payout", p.id,
                text_uz=f"Egasi pul berish №{p.id} ni o‘zgartirdi: {fmt_money(a, cur, 'uz')} — mijoz tasdig‘ini kutmoqda")
    db.commit()
    return p


def cancel(db: Session, payout_id: int, comment: str | None = None) -> Decision:
    comment = clean_comment(comment)
    p = _lock(db, payout_id)
    if p.created_by == "client" and p.status == "pending":
        db.rollback()
        raise DomainError("Это записал клиент — подтвердите или отклоните")
    if p.status != "pending":
        d = Decision(p, False)
        db.rollback()
        if d.status == "cancelled":
            return d
        raise DomainError("Отменить можно только то, что клиент ещё не подтвердил")
    p.status = "cancelled"
    p.decided_at = now()
    add_history(db, p.client_id, "payout_cancelled", "owner",
                f"Владелец отменил запись о выдаче {fmt_money(p.amount, p.currency)} (№{p.id})", comment, "payout", p.id,
                text_uz=f"Egasi {fmt_money(p.amount, p.currency, 'uz')} berilgani haqidagi yozuvni bekor qildi (№{p.id})")
    db.commit()
    return Decision(p, True)


def list_payouts(db: Session, client_id: int | None = None, status: str | None = None, limit: int = 100):
    q = select(Payout).order_by(Payout.id.desc()).limit(limit)
    if client_id:
        q = q.where(Payout.client_id == client_id)
    if status:
        q = q.where(Payout.status == status)
    return list(db.scalars(q).all())
