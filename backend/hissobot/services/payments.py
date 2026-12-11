"""Оплаты: клиент сообщает об оплате (заявка), владелец подтверждает или отклоняет.

Владелец может и сам записать полученные деньги — тогда запись сразу подтверждена.
"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.errors import DomainError, Forbidden, NotFound
from hissobot.models import Client, PaymentRequest
from hissobot.money import check_currency, fmt_money, money
from hissobot.services import ledger
from hissobot.services.common import add_history, clean_comment, lock_client, now
from hissobot.services.transfers import Decision


def _amount(amount) -> Decimal:
    a = money(amount, "Сумма")
    if a <= 0:
        raise DomainError("Сумма должна быть больше нуля")
    return a


def create_request(db: Session, client_id: int, amount, currency: str, comment: str | None = None) -> PaymentRequest:
    a, cur, comment = _amount(amount), check_currency(currency), clean_comment(comment)
    lock_client(db, client_id)
    p = PaymentRequest(client_id=client_id, amount=a, currency=cur, status="pending",
                       created_by="client", client_comment=comment, created_at=now())
    db.add(p)
    db.flush()
    add_history(db, client_id, "payment_requested", "client",
                f"Клиент сообщил об оплате {fmt_money(a, cur)} (заявка №{p.id}) — ждёт подтверждения",
                comment, "payment", p.id,
                text_uz=f"Mijoz {fmt_money(a, cur, 'uz')} to‘lov qilganini bildirdi (ariza №{p.id}) — tasdiq kutilmoqda")
    db.commit()
    return p


def owner_record(db: Session, client_id: int, amount, currency: str, comment: str | None = None) -> PaymentRequest:
    """Владелец сам записывает полученные деньги."""
    a, cur, comment = _amount(amount), check_currency(currency), clean_comment(comment)
    c = lock_client(db, client_id)
    if c.archived:
        raise NotFound("Клиент не найден")
    p = PaymentRequest(client_id=client_id, amount=a, currency=cur, status="approved", created_by="owner",
                       owner_comment=comment, created_at=now(), decided_at=now())
    db.add(p)
    db.flush()
    ledger.post(db, client_id, cur, -a, "payment", f"payment:{p.id}")
    add_history(db, client_id, "payment_recorded", "owner",
                f"Владелец записал оплату {fmt_money(a, cur)} (№{p.id})", comment, "payment", p.id,
                text_uz=f"Egasi {fmt_money(a, cur, 'uz')} to‘lovni yozib qo‘ydi (№{p.id})")
    db.commit()
    return p


def _lock(db: Session, payment_id: int) -> PaymentRequest:
    p = db.scalars(select(PaymentRequest).where(PaymentRequest.id == payment_id).with_for_update()).first()
    if p is None:
        raise NotFound("Заявка на оплату не найдена")
    return p


def owner_decide(db: Session, payment_id: int, approve: bool, comment: str | None = None) -> Decision:
    comment = clean_comment(comment)
    p = _lock(db, payment_id)
    if p.status != "pending":
        d = Decision(p, False)
        db.rollback()
        return d
    if approve:
        ledger.post(db, p.client_id, p.currency, -Decimal(p.amount), "payment", f"payment:{p.id}")
        p.status = "approved"
        text, kind = f"Владелец подтвердил оплату {fmt_money(p.amount, p.currency)} (заявка №{p.id})", "payment_approved"
        text_uz = f"Egasi {fmt_money(p.amount, p.currency, 'uz')} to‘lovni tasdiqladi (ariza №{p.id})"
    else:
        p.status = "rejected"
        text, kind = f"Владелец отклонил оплату {fmt_money(p.amount, p.currency)} (заявка №{p.id})", "payment_rejected"
        text_uz = f"Egasi {fmt_money(p.amount, p.currency, 'uz')} to‘lovni rad etdi (ariza №{p.id})"
    p.owner_comment = comment
    p.decided_at = now()
    add_history(db, p.client_id, kind, "owner", text, comment, "payment", p.id, text_uz=text_uz)
    db.commit()
    return Decision(p, True)


def client_cancel(db: Session, payment_id: int, client_id: int) -> Decision:
    p = _lock(db, payment_id)
    if p.client_id != client_id:
        db.rollback()
        raise Forbidden("Это не ваша заявка")
    if p.status != "pending":
        d = Decision(p, False)
        db.rollback()
        return d
    p.status = "cancelled"
    p.decided_at = now()
    add_history(db, p.client_id, "payment_cancelled", "client", f"Клиент отменил заявку на оплату №{p.id}",
                None, "payment", p.id, text_uz=f"Mijoz to‘lov arizasi №{p.id} ni bekor qildi")
    db.commit()
    return Decision(p, True)


def client_edit(db: Session, payment_id: int, client_id: int, amount) -> PaymentRequest:
    """Клиент меняет сумму своей заявки, пока владелец её не подтвердил."""
    a = _amount(amount)
    p = _lock(db, payment_id)
    if p.client_id != client_id or p.created_by != "client":
        db.rollback()
        raise Forbidden("Изменить можно только свою заявку")
    if p.status != "pending":
        db.rollback()
        raise DomainError("Заявка уже обработана — изменить нельзя")
    if a == Decimal(p.amount):
        db.rollback()
        raise DomainError("Сумма не изменилась")
    old = fmt_money(p.amount, p.currency)
    p.amount = a
    add_history(db, p.client_id, "payment_edited", "client",
                f"Клиент изменил заявку на оплату №{p.id}: {old} → {fmt_money(a, p.currency)}", None, "payment", p.id,
                text_uz=f"Mijoz to‘lov arizasi №{p.id} ni o‘zgartirdi: {fmt_money(a, p.currency, 'uz')}")
    db.commit()
    return p


def get(db: Session, payment_id: int, client_id: int | None = None) -> PaymentRequest:
    p = db.get(PaymentRequest, payment_id)
    if p is None or (client_id is not None and p.client_id != client_id):
        raise NotFound("Заявка на оплату не найдена")
    return p


def list_requests(db: Session, status: str | None = None, client_id: int | None = None, limit: int = 100):
    q = select(PaymentRequest).order_by(PaymentRequest.id.desc()).limit(limit)
    if status:
        q = q.where(PaymentRequest.status == status)
    if client_id:
        q = q.where(PaymentRequest.client_id == client_id)
    return list(db.scalars(q).all())


def client_name(db: Session, client_id: int) -> str:
    c = db.get(Client, client_id)
    return c.name if c else f"Клиент №{client_id}"
