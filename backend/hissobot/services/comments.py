"""Комментарий к уже принятому решению.

Решение (подтвердить/отклонить) применяется сразу по кнопке, а комментарий можно дописать следом.
Он сохраняется в заявке и в той же записи истории, что и решение.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.errors import DomainError, Forbidden, NotFound
from hissobot.models import HistoryEvent, PaymentRequest, Payout, ReturnRequest, Transfer
from hissobot.services.common import add_history, clean_comment

# ref_type -> (модель, поле комментария, кто комментирует, события-решения)
TARGETS = {
    "transfer": (Transfer, "client_comment", "client", ("transfer_confirmed", "transfer_rejected")),
    "payment": (PaymentRequest, "owner_comment", "owner", ("payment_approved", "payment_rejected")),
    "return": (ReturnRequest, "owner_comment", "owner", ("return_approved", "return_rejected")),
    "payout": (Payout, "client_comment", "client", ("payout_confirmed", "payout_rejected")),
}


def add_decision_comment(db: Session, ref_type: str, ref_id: int, comment: str | None,
                         client_id: int | None = None):
    model, field, actor, kinds = TARGETS[ref_type]
    comment = clean_comment(comment)
    if not comment:
        raise DomainError("Комментарий пустой")
    obj = db.scalars(select(model).where(model.id == ref_id).with_for_update()).first()
    if obj is None:
        raise NotFound("Заявка не найдена")
    if client_id is not None and obj.client_id != client_id:
        db.rollback()
        raise Forbidden("Это не ваша заявка")
    if obj.status == "pending":
        db.rollback()
        raise DomainError("Сначала нужно принять решение")
    if getattr(obj, field):
        db.rollback()
        raise DomainError("Комментарий уже добавлен")
    setattr(obj, field, comment)
    ev = db.scalars(
        select(HistoryEvent).where(HistoryEvent.ref_type == ref_type, HistoryEvent.ref_id == ref_id,
                                   HistoryEvent.kind.in_(kinds)).order_by(HistoryEvent.id.desc())
    ).first()
    if ev is not None and not ev.comment:
        ev.comment = comment
    else:
        add_history(db, obj.client_id, f"{ref_type}_comment", actor, "Комментарий к решению", comment, ref_type, ref_id,
                    text_uz="Qarorga izoh")
    db.commit()
    return obj


CLIENT_REFS = {"transfer": Transfer, "payout": Payout, "payment": PaymentRequest}


def add_client_comment(db: Session, ref_type: str, ref_id: int, client_id: int, comment: str | None):
    """Комментарий клиента к сделке без решения (клиент не отказывается — пишет, с чем не согласен).
    Сохраняется в истории; владелец получает уведомление."""
    model = CLIENT_REFS.get(ref_type)
    if model is None:
        raise DomainError("Неизвестная запись")
    comment = clean_comment(comment)
    if not comment:
        raise DomainError("Комментарий пустой")
    obj = db.get(model, ref_id)
    if obj is None:
        raise NotFound("Запись не найдена")
    if obj.client_id != client_id:
        raise Forbidden("Это не ваша запись")
    names = {"transfer": "сделке", "payout": "выдаче денег", "payment": "оплате"}
    names_uz = {"transfer": "bitim", "payout": "pul berish", "payment": "to‘lov"}
    add_history(db, obj.client_id, f"{ref_type}_client_comment", "client",
                f"Комментарий клиента к {names[ref_type]} №{ref_id}", comment, ref_type, ref_id,
                text_uz=f"Mijozning izohi ({names_uz[ref_type]} №{ref_id})")
    db.commit()
    return obj
