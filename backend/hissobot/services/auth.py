"""Вход владельца в приложение: пароль + подтверждение в Telegram-боте (Разрешить/Запретить).

После одобрения приложение получает токен сессии. В базе хранится только его SHA-256.
"""

import hashlib
import hmac
import secrets
import time
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from hissobot.config import settings
from hissobot.errors import DomainError, NotFound
from hissobot.models import LoginRequest, Owner, OwnerSession
from hissobot.services.common import now

_attempts: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    _, salt, h = stored.split("$")
    calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(calc.hex(), h)


def bootstrap_owners(db: Session) -> None:
    """Создаёт владельцев из OWNER_TELEGRAM_IDS и ставит пароль из OWNER_PASSWORD."""
    for tg in sorted(settings.owner_telegram_ids):
        o = db.scalars(select(Owner).where(Owner.telegram_id == tg)).first()
        if o is None:
            o = Owner(telegram_id=tg, name="Владелец")
            db.add(o)
        pw = settings.owner_password
        if pw and not verify_password(pw, o.env_password_hash):
            # в .env новый пароль (или первый запуск) — применяем его один раз
            o.password_hash = hash_password(pw)
            o.env_password_hash = hash_password(pw)
    db.commit()


MIN_PASSWORD = 6


def change_password(db: Session, telegram_id: int, new_password: str) -> None:
    """Смена пароля владельцем из бота (личность подтверждена его Telegram-аккаунтом)."""
    pw = (new_password or "").strip()
    if len(pw) < MIN_PASSWORD:
        raise DomainError(f"Пароль слишком короткий: нужно не меньше {MIN_PASSWORD} символов")
    if len(pw) > 100 or any(c.isspace() for c in pw):
        raise DomainError("Пароль не должен содержать пробелов и быть длиннее 100 символов")
    o = db.scalars(select(Owner).where(Owner.telegram_id == telegram_id).with_for_update()).first()
    if o is None:
        raise DomainError("Нет доступа")
    o.password_hash = hash_password(pw)
    db.commit()


def owners(db: Session) -> list[Owner]:
    return list(db.scalars(select(Owner).order_by(Owner.id)).all())


def is_owner(db: Session, telegram_id: int) -> bool:
    return db.scalars(select(Owner.id).where(Owner.telegram_id == telegram_id)).first() is not None


def _rate_limited(ip: str) -> bool:
    t = time.time()
    hits = [x for x in _attempts.get(ip, []) if t - x < 600]
    _attempts[ip] = hits
    return len(hits) >= 10


def start_login(db: Session, password: str, device: str = "", ip: str = "") -> LoginRequest:
    if _rate_limited(ip):
        raise DomainError("Слишком много попыток. Подождите 10 минут", 429)
    match = next((o for o in owners(db) if verify_password(password or "", o.password_hash)), None)
    if match is None:
        _attempts.setdefault(ip, []).append(time.time())
        raise DomainError("Неверный пароль", 401)
    req = LoginRequest(id=secrets.token_urlsafe(24), owner_id=match.id, device=(device or "")[:200],
                       ip=(ip or "")[:64], status="pending", created_at=now())
    if settings.login_without_bot:
        req.status = "approved"
        req.decided_at = now()
    db.add(req)
    db.commit()
    return req


def decide_login(db: Session, request_id: str, approve: bool, telegram_id: int) -> LoginRequest | None:
    if not is_owner(db, telegram_id):
        return None
    req = db.scalars(select(LoginRequest).where(LoginRequest.id == request_id).with_for_update()).first()
    if req is None or req.status != "pending":
        db.rollback()
        return req
    if now() - req.created_at > timedelta(seconds=settings.login_ttl_seconds):
        req.status = "expired"
    else:
        req.status = "approved" if approve else "denied"
    req.decided_at = now()
    db.commit()
    return req


def poll_login(db: Session, request_id: str) -> tuple[str, str | None]:
    """Возвращает (статус, токен). Токен выдаётся один раз."""
    req = db.scalars(select(LoginRequest).where(LoginRequest.id == request_id).with_for_update()).first()
    if req is None:
        raise NotFound("Запрос входа не найден")
    if req.status == "pending" and now() - req.created_at > timedelta(seconds=settings.login_ttl_seconds):
        req.status = "expired"
    if req.status != "approved":
        status = req.status
        db.commit()
        return status, None
    token = secrets.token_urlsafe(32)
    db.add(OwnerSession(owner_id=req.owner_id, token_hash=_h(token), device=req.device, created_at=now(),
                        expires_at=now() + timedelta(days=settings.session_days)))
    req.status = "used"
    db.commit()
    return "approved", token


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def owner_by_token(db: Session, token: str) -> Owner | None:
    if not token:
        return None
    s = db.scalars(select(OwnerSession).where(OwnerSession.token_hash == _h(token))).first()
    if s is None or s.revoked_at is not None or s.expires_at < now():
        return None
    return db.get(Owner, s.owner_id)


def logout(db: Session, token: str) -> None:
    db.execute(update(OwnerSession).where(OwnerSession.token_hash == _h(token)).values(revoked_at=now()))
    db.commit()


def issue_token_for_tests(db: Session, owner_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.add(OwnerSession(owner_id=owner_id, token_hash=_h(token), device="test", created_at=now(),
                        expires_at=now() + timedelta(days=1)))
    db.commit()
    return token


# ---------- PIN для мини-приложения в Telegram ----------

PIN_TRIES = 5
PIN_LOCK = timedelta(minutes=15)
PIN_SESSION = timedelta(hours=12)


def owner_by_telegram(db: Session, telegram_id: int) -> Owner | None:
    return db.scalars(select(Owner).where(Owner.telegram_id == telegram_id)).first()


def _check_pin_format(pin: str) -> str:
    pin = (pin or "").strip()
    if not (pin.isdigit() and len(pin) == 4):
        raise DomainError("PIN — 4 цифры")
    return pin


def pin_login(db: Session, owner: Owner, pin: str) -> str:
    """Проверяет PIN (или задаёт его при первом входе) и выдаёт токен на 12 часов."""
    pin = _check_pin_format(pin)
    owner = db.scalars(select(Owner).where(Owner.id == owner.id).with_for_update()).first()
    if owner.pin_locked_until and owner.pin_locked_until > now():
        mins = int((owner.pin_locked_until - now()).total_seconds() // 60) + 1
        db.rollback()
        raise DomainError(f"Слишком много ошибок. Попробуйте через {mins} мин.", 429)
    if owner.pin_hash is None:
        owner.pin_hash = hash_password(pin)
    elif not verify_password(pin, owner.pin_hash):
        owner.pin_fails = (owner.pin_fails or 0) + 1
        left = PIN_TRIES - owner.pin_fails
        if left <= 0:
            owner.pin_fails, owner.pin_locked_until = 0, now() + PIN_LOCK
            db.commit()
            raise DomainError("Слишком много ошибок. Вход закрыт на 15 минут.", 429)
        db.commit()
        raise DomainError(f"Неверный PIN. Осталось попыток: {left}", 401)
    owner.pin_fails, owner.pin_locked_until = 0, None
    token = secrets.token_urlsafe(32)
    db.add(OwnerSession(owner_id=owner.id, token_hash=_h(token), device="Telegram мини-приложение", created_at=now(),
                        expires_at=now() + PIN_SESSION))
    db.commit()
    return token


def reset_pin(db: Session, telegram_id: int) -> None:
    o = owner_by_telegram(db, telegram_id)
    if o is None:
        raise DomainError("Нет доступа", 403)
    o.pin_hash, o.pin_fails, o.pin_locked_until = None, 0, None
    db.commit()
