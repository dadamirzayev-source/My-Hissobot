"""Подтверждение входа в APK/веб через Telegram-бот владельца.

Запросы хранятся в памяти процесса (бот и веб работают в одном процессе).
"""

import secrets
import time
from dataclasses import dataclass, field

TTL_SECONDS = 180


@dataclass
class LoginRequest:
    id: str
    ip: str
    device: str
    created: float = field(default_factory=time.time)
    status: str = "pending"  # pending | approved | denied

    @property
    def expired(self) -> bool:
        return self.status == "pending" and time.time() - self.created > TTL_SECONDS


_requests: dict[str, LoginRequest] = {}


def create(ip: str, device: str) -> LoginRequest:
    _cleanup()
    req = LoginRequest(id=secrets.token_urlsafe(16), ip=ip, device=device[:120])
    _requests[req.id] = req
    return req


def get(req_id: str) -> LoginRequest | None:
    req = _requests.get(req_id)
    if req and req.expired:
        req.status = "expired"
    return req


def answer(req_id: str, approve: bool) -> LoginRequest | None:
    req = get(req_id)
    if req is None or req.status != "pending":
        return None
    req.status = "approved" if approve else "denied"
    return req


def consume(req_id: str) -> bool:
    """Одноразово использовать одобренный запрос."""
    req = _requests.get(req_id)
    if req and req.status == "approved":
        del _requests[req_id]
        return True
    return False


def _cleanup() -> None:
    now = time.time()
    for k in [k for k, r in _requests.items() if now - r.created > TTL_SECONDS * 2]:
        _requests.pop(k, None)
