"""Клиенты и одноразовые приглашения в Telegram-бот."""

import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from hissobot.config import settings
from hissobot.errors import DomainError, NotFound
from hissobot.models import Client, ClientInvite, Owner
from hissobot.services.common import add_history, clean_comment, now


def _name(name: str | None) -> str:
    name = (name or "").strip()
    if not name:
        raise DomainError("Укажите имя клиента")
    if len(name) > 200:
        raise DomainError("Имя слишком длинное")
    return name


def create_client(db: Session, name: str, phone: str | None = None, note: str | None = None,
                  kind: str = "regular", commit: bool = True) -> Client:
    c = Client(name=_name(name), phone=(phone or "").strip() or None, note=clean_comment(note), kind=kind, created_at=now())
    db.add(c)
    db.flush()
    add_history(db, c.id, "client_created", "owner", "Клиент добавлен", text_uz="Mijoz qo‘shildi")
    if commit:
        db.commit()
    return c


def update_client(db: Session, client_id: int, **fields) -> Client:
    c = get_client(db, client_id)
    if "name" in fields and fields["name"] is not None:
        c.name = _name(fields["name"])
    if "phone" in fields and fields["phone"] is not None:
        c.phone = fields["phone"].strip() or None
    if "note" in fields and fields["note"] is not None:
        c.note = clean_comment(fields["note"])
    if "archived" in fields and fields["archived"] is not None:
        c.archived = bool(fields["archived"])
    if fields.get("kind") is not None:
        if fields["kind"] not in ("regular", "one_time"):
            raise DomainError("Неизвестный тип клиента")
        if c.kind != fields["kind"]:
            c.kind = fields["kind"]
            text, text_uz = (("Клиент стал постоянным", "Doimiy mijoz bo‘ldi") if c.kind == "regular"
                             else ("Клиент переведён в разовые", "Bir martalik mijozlarga o‘tkazildi"))
            add_history(db, c.id, "client_kind", "owner", text, text_uz=text_uz)
    db.commit()
    return c


def get_client(db: Session, client_id: int) -> Client:
    c = db.get(Client, client_id)
    if c is None:
        raise NotFound("Клиент не найден")
    return c


def list_clients(db: Session, include_archived: bool = False) -> list[Client]:
    q = select(Client).order_by(Client.name)
    if not include_archived:
        q = q.where(Client.archived.is_(False))
    return list(db.scalars(q).all())


def client_by_telegram(db: Session, telegram_id: int) -> Client | None:
    return db.scalars(select(Client).where(Client.telegram_id == telegram_id, Client.archived.is_(False))).first()


def create_invite(db: Session, client_id: int) -> ClientInvite:
    """Новое одноразовое приглашение. Старые неиспользованные приглашения клиента перестают работать."""
    c = get_client(db, client_id)
    if c.telegram_id is not None:
        raise DomainError("Клиент уже подключён к Telegram. Чтобы подключить другой аккаунт, сначала отвяжите текущий")
    db.execute(
        update(ClientInvite)
        .where(ClientInvite.client_id == client_id, ClientInvite.used_at.is_(None))
        .values(revoked=True)
    )
    inv = ClientInvite(client_id=client_id, token=secrets.token_urlsafe(12), created_at=now(),
                       expires_at=now() + timedelta(days=settings.invite_days))
    db.add(inv)
    db.commit()
    return inv


def invite_link(inv: ClientInvite) -> str | None:
    if not settings.bot_username:
        return None
    return f"https://t.me/{settings.bot_username}?start=inv_{inv.token}"


def redeem_invite(db: Session, token: str, telegram_id: int, username: str | None = None) -> Client:
    inv = db.scalars(select(ClientInvite).where(ClientInvite.token == token).with_for_update()).first()
    if inv is None or inv.revoked:
        raise DomainError("Ссылка-приглашение недействительна. Попросите у владельца новую")
    c = db.scalars(select(Client).where(Client.id == inv.client_id).with_for_update()).first()
    if inv.used_at is not None:
        if inv.used_by_telegram_id == telegram_id and c.telegram_id == telegram_id:
            db.rollback()
            return c  # повторное нажатие той же ссылки тем же человеком
        raise DomainError("Эта ссылка уже использована. Попросите у владельца новую")
    if inv.expires_at < now():
        raise DomainError("Срок действия ссылки истёк. Попросите у владельца новую")
    if db.scalars(select(Owner).where(Owner.telegram_id == telegram_id)).first():
        raise DomainError("Это аккаунт владельца, его нельзя подключить как клиента")
    other = db.scalars(select(Client).where(Client.telegram_id == telegram_id)).first()
    if other is not None and other.id != c.id:
        raise DomainError("Ваш Telegram уже подключён к другому клиенту")
    if c.telegram_id is not None and c.telegram_id != telegram_id:
        raise DomainError("К этому клиенту уже подключён другой Telegram")
    c.telegram_id = telegram_id
    c.telegram_username = username
    c.linked_at = now()
    inv.used_at = now()
    inv.used_by_telegram_id = telegram_id
    add_history(db, c.id, "client_linked", "client", "Клиент подключил Telegram", text_uz="Mijoz Telegramni ulab oldi")
    db.commit()
    return c


def set_lang(db: Session, client_id: int, lang: str) -> Client:
    if lang not in ("ru", "uz"):
        raise DomainError("Неизвестный язык")
    c = get_client(db, client_id)
    c.lang = lang
    db.commit()
    return c


def unlink_telegram(db: Session, client_id: int) -> Client:
    c = get_client(db, client_id)
    if c.telegram_id is None:
        return c
    c.telegram_id = None
    c.telegram_username = None
    c.linked_at = None
    add_history(db, c.id, "client_unlinked", "owner", "Владелец отвязал Telegram клиента",
                text_uz="Mijozning Telegrami uzildi")
    db.commit()
    return c
