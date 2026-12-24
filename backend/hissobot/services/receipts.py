"""Фото чека к оплате или выдаче денег. Фото уменьшаем и пересжимаем в JPEG,
чтобы чек занимал на сервере примерно 100–200 КБ. Чеки не раздаются по /media —
только владельцу через API и клиенту в боте."""

import io
import os
import secrets

from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from hissobot.config import settings
from hissobot.errors import DomainError
from hissobot.models import PaymentRequest, Payout

MAX_UPLOAD = 15 * 1024 * 1024
MAX_SIDE = 1280
QUALITY = 60
MODELS = {"payment": PaymentRequest, "payout": Payout}


def receipts_dir() -> str:
    return os.path.join(settings.media_dir, "receipts")


def compress(content: bytes) -> bytes:
    if len(content) > MAX_UPLOAD:
        raise DomainError("Фото слишком большое (больше 15 МБ)")
    try:
        img = Image.open(io.BytesIO(content))
        img = ImageOps.exif_transpose(img)
    except Exception:
        raise DomainError("Не удалось открыть фото чека. Пришлите JPG или PNG") from None
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=QUALITY, optimize=True, progressive=True)
    return out.getvalue()


def _get(db: Session, ref_type: str, rid: int):
    model = MODELS.get(ref_type)
    r = db.get(model, rid) if model else None
    if r is None:
        raise DomainError("Запись не найдена", 404)
    return r


def save(db: Session, ref_type: str, rid: int, content: bytes):
    r = _get(db, ref_type, rid)
    data = compress(content)
    os.makedirs(receipts_dir(), exist_ok=True)
    name = f"{ref_type}{r.id}_{secrets.token_hex(8)}.jpg"
    with open(os.path.join(receipts_dir(), name), "wb") as f:
        f.write(data)
    old, r.receipt = r.receipt, name
    db.commit()
    if old:
        try:
            os.remove(os.path.join(receipts_dir(), old))
        except OSError:
            pass
    return r


def path(db: Session, ref_type: str, rid: int) -> str:
    r = _get(db, ref_type, rid)
    if not r.receipt:
        raise DomainError("Чека нет", 404)
    p = os.path.join(receipts_dir(), r.receipt)
    if not os.path.exists(p):
        raise DomainError("Файл чека не найден", 404)
    return p
