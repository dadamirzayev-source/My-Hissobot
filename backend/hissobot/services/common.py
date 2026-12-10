from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.errors import DomainError, NotFound
from hissobot.models import Client, HistoryEvent

MAX_COMMENT = 1000


def now() -> datetime:
    return datetime.now(UTC)


def clean_comment(text: str | None) -> str | None:
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    if len(text) > MAX_COMMENT:
        raise DomainError(f"Комментарий слишком длинный (больше {MAX_COMMENT} символов)")
    return text


def add_history(
    db: Session,
    client_id: int,
    kind: str,
    actor: str,
    text: str,
    comment: str | None = None,
    ref_type: str | None = None,
    ref_id: int | None = None,
    text_uz: str | None = None,
) -> HistoryEvent:
    ev = HistoryEvent(
        client_id=client_id, kind=kind, actor=actor, text=text, text_uz=text_uz, comment=comment,
        ref_type=ref_type, ref_id=ref_id, created_at=now(),
    )
    db.add(ev)
    return ev


def lock_client(db: Session, client_id: int) -> Client:
    """Блокирует строку клиента до конца транзакции (сериализует его операции)."""
    c = db.scalars(select(Client).where(Client.id == client_id).with_for_update()).first()
    if c is None:
        raise NotFound("Клиент не найден")
    return c
