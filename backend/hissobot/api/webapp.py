"""Telegram Mini App для клиентов: приложение открывается кнопкой в боте.

Вход — через Telegram: приложение присылает initData, подписанную токеном бота
(https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app).
Клиент видит только свои данные и может делать то же, что в боте:
«Отдал» / «Получил» деньги или товар, подтвердить сделку, написать комментарий, приложить чек.
"""

import hashlib
import hmac
import json
import os
import time
from decimal import Decimal
from urllib.parse import parse_qsl

from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from hissobot.api import serialize as js
from hissobot.config import settings
from hissobot.db import get_db
from hissobot.errors import DomainError
from hissobot.models import Client, PaymentRequest, Payout, ReturnRequest, Transfer
from hissobot.money import fmt_money, fmt_qty
from hissobot.services import clients, payments, payouts, rates, receipts, reports, transfers
from hissobot.services.comments import add_client_comment
from hissobot.services.notify import Notifier

INIT_DATA_MAX_AGE = 7 * 24 * 3600
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "webapp")


def check_init_data(init_data: str, bot_token: str, max_age: int = INIT_DATA_MAX_AGE) -> dict:
    """Проверяет подпись initData и возвращает пользователя Telegram {'id': ..., ...}."""
    if not init_data or not bot_token:
        raise DomainError("Откройте приложение из Telegram-бота", 401)
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    got = pairs.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not got or not hmac.compare_digest(want, got):
        raise DomainError("Откройте приложение из Telegram-бота", 401)
    if time.time() - int(pairs.get("auth_date") or 0) > max_age:
        raise DomainError("Сессия устарела, откройте приложение заново", 401)
    try:
        user = json.loads(pairs.get("user") or "{}")
    except ValueError:
        user = {}
    if not user.get("id"):
        raise DomainError("Откройте приложение из Telegram-бота", 401)
    return user


def current_client(x_telegram_init_data: str | None = Header(default=None), db: Session = Depends(get_db)) -> Client:
    user = check_init_data(x_telegram_init_data or "", settings.bot_token)
    c = clients.client_by_telegram(db, int(user["id"]))
    if c is None:
        raise DomainError("not_linked", 403)
    return c


def telegram_user(x_telegram_init_data: str | None = Header(default=None)) -> dict:
    return check_init_data(x_telegram_init_data or "", settings.bot_token)


def notifier(request: Request) -> Notifier:
    return getattr(request.app.state, "notifier", None) or Notifier()


tma = APIRouter(prefix="/api/tma")


# ---------- операции глазами клиента ----------

def _title(ref_type: str, obj) -> tuple[str, str, bool]:
    """(русский, узбекский, уменьшает ли долг клиента)"""
    if ref_type == "transfer":
        if obj.direction == "in":
            return "Вы отдали товар", "Siz tovar berdingiz", True
        return "Вы получили товар", "Siz tovar oldingiz", False
    if ref_type == "payment":
        return "Вы оплатили", "Siz to‘ladingiz", True
    if ref_type == "payout":
        return "Вам выдали деньги", "Sizga pul berildi", False
    return "Вы вернули товар", "Siz tovar qaytardingiz", True


def _waits(ref_type: str, obj) -> str | None:
    """Кто должен подтвердить: 'me' — клиент, 'shop' — владелец, None — уже решено."""
    if obj.status != "pending":
        return None
    if ref_type == "transfer":
        return "me" if obj.awaiting == "client" else "shop"
    if ref_type == "payout":
        return "me" if obj.created_by == "owner" else "shop"
    return "shop"


def _amount(ref_type: str, obj, lang: str) -> str:
    if ref_type in ("transfer", "return"):
        return transfers.totals_text(obj.items, lang)
    return fmt_money(obj.amount, obj.currency, lang)


def _items(ref_type: str, obj) -> list[str]:
    if ref_type == "transfer":
        return [f"{i.product_name} × {fmt_qty(i.qty)}" for i in obj.items]
    if ref_type == "return":
        return [f"{i.transfer_item.product_name} × {fmt_qty(i.qty)}" for i in obj.items]
    return []


MODELS = {"transfer": Transfer, "payment": PaymentRequest, "payout": Payout, "return": ReturnRequest}


def operations(db: Session, client_id: int, limit: int = 300) -> list[dict]:
    """История клиента, склеенная по операциям (как в приложении владельца), новые сверху."""
    events = reports.history(db, client_id, limit)
    out: list[dict] = []
    by_ref: dict = {}
    for e in reversed(events):  # от старых к новым, чтобы комментарии шли по порядку
        model = MODELS.get(e.ref_type or "")
        if not model or not e.ref_id:
            continue
        key = (e.ref_type, e.ref_id)
        op = by_ref.get(key)
        if op is None:
            obj = db.get(model, e.ref_id)
            if obj is None or obj.client_id != client_id:
                continue
            ru, uz, down = _title(e.ref_type, obj)
            op = {"ref_type": e.ref_type, "ref_id": e.ref_id, "title": ru, "title_uz": uz, "down": down,
                  "amount": _amount(e.ref_type, obj, "ru"), "amount_uz": _amount(e.ref_type, obj, "uz"),
                  "status": obj.status, "waits": _waits(e.ref_type, obj),
                  "has_receipt": bool(getattr(obj, "receipt", None)),
                  "can_receipt": e.ref_type == "payment" and obj.created_by == "client",
                  "items": _items(e.ref_type, obj), "created_at": js.dt(obj.created_at),
                  "money": e.ref_type in ("payment", "payout"), "comments": []}
            by_ref[key] = op
            out.append(op)
        note = (e.comment or "").strip()
        if note and not any(c["text"] == note for c in op["comments"]):
            op["comments"].append({"who": "me" if e.actor == "client" else "shop", "text": note})
    out.reverse()
    return out


def _total_usd(db: Session, bal: dict) -> tuple[dict | None, str | None]:
    rate = rates.latest(db)
    if not rate or not rate.usd_uzs:
        return None, None
    total = (Decimal(bal.get("USD", 0)) + Decimal(bal.get("UZS", 0)) / Decimal(rate.usd_uzs)).quantize(Decimal("0.01"))
    return {"usd_uzs": js.m(rate.usd_uzs), "date": rate.on_date.isoformat()}, js.m(total)


@tma.get("/me")
def me(c: Client = Depends(current_client), db: Session = Depends(get_db)):
    from hissobot.services import ledger

    bal = ledger.balance(db, c.id)
    rate, total = _total_usd(db, bal)
    ops = operations(db, c.id)
    return {"client": {"id": c.id, "name": c.name, "lang": c.lang or "ru"}, "shop": settings.shop_name,
            "balance": js.money_map(bal), "rate": rate, "total_usd": total, "operations": ops}


class LangIn(BaseModel):
    lang: str = Field(pattern="^(ru|uz)$")


@tma.post("/lang")
def set_lang(body: LangIn, c: Client = Depends(current_client), db: Session = Depends(get_db)):
    clients.set_lang(db, c.id, body.lang)
    return {"ok": True}


class MoneyIn(BaseModel):
    kind: str = Field(pattern="^(give|take)$")  # give — клиент отдал (оплата), take — клиент получил деньги
    amount: str
    currency: str
    comment: str | None = None


@tma.post("/money")
def money_op(body: MoneyIn, request: Request, bg: BackgroundTasks, c: Client = Depends(current_client),
             db: Session = Depends(get_db)):
    if body.kind == "give":
        p = payments.create_request(db, c.id, body.amount, body.currency, body.comment)
        bg.add_task(notifier(request).payment_created, p.id)
        return {"ref_type": "payment", "ref_id": p.id}
    po = payouts.client_report(db, c.id, body.amount, body.currency, body.comment)
    bg.add_task(notifier(request).client_took_money, po.id)
    return {"ref_type": "payout", "ref_id": po.id}


class GoodsItem(BaseModel):
    name: str
    qty: str
    price: str
    currency: str = "USD"


class GoodsIn(BaseModel):
    kind: str = Field(pattern="^(give|take)$")
    items: list[GoodsItem]
    comment: str | None = None


@tma.post("/goods")
def goods_op(body: GoodsIn, request: Request, bg: BackgroundTasks, c: Client = Depends(current_client),
             db: Session = Depends(get_db)):
    t = transfers.client_goods(db, c.id, [i.model_dump() for i in body.items], body.comment,
                               "in" if body.kind == "give" else "out")
    bg.add_task(notifier(request).client_gave_goods, t.id)
    return {"ref_type": "transfer", "ref_id": t.id}


@tma.post("/confirm/{ref_type}/{rid}")
def confirm(ref_type: str, rid: int, request: Request, bg: BackgroundTasks, c: Client = Depends(current_client),
            db: Session = Depends(get_db)):
    """Клиент подтверждает то, что записал владелец. Отказаться нельзя — можно только написать комментарий."""
    if ref_type == "transfer":
        d, notify = transfers.client_decide(db, rid, c.id, True), notifier(request).transfer_decided
    elif ref_type == "payout":
        d, notify = payouts.client_decide(db, rid, c.id, True), notifier(request).payout_decided
    else:
        raise DomainError("Не найдено", 404)
    if not d.changed:
        raise DomainError("Эта запись уже обработана")
    bg.add_task(notify, rid)
    return {"ok": True}


class CommentIn(BaseModel):
    text: str


@tma.post("/comment/{ref_type}/{rid}")
def comment(ref_type: str, rid: int, body: CommentIn, request: Request, bg: BackgroundTasks,
            c: Client = Depends(current_client), db: Session = Depends(get_db)):
    add_client_comment(db, ref_type, rid, c.id, body.text)
    bg.add_task(notifier(request).comment_added, f"client_{ref_type}:{rid}")
    return {"ok": True}


def _own(db: Session, ref_type: str, rid: int, c: Client):
    if ref_type not in receipts.MODELS:
        raise DomainError("Не найдено", 404)
    r = receipts._get(db, ref_type, rid)
    if r.client_id != c.id:
        raise DomainError("Не найдено", 404)
    return r


@tma.get("/receipt/{ref_type}/{rid}")
def get_receipt(ref_type: str, rid: int, c: Client = Depends(current_client), db: Session = Depends(get_db)):
    _own(db, ref_type, rid, c)
    return FileResponse(receipts.path(db, ref_type, rid), media_type="image/jpeg")


@tma.post("/receipt/payment/{rid}")
async def upload_receipt(rid: int, request: Request, bg: BackgroundTasks, file: UploadFile = File(...),
                         c: Client = Depends(current_client), db: Session = Depends(get_db)):
    """Клиент прикладывает чек к своей оплате. Чек уходит владельцу в бот."""
    r = _own(db, "payment", rid, c)
    if r.created_by != "client":
        raise DomainError("Чек к этой оплате прикладывает владелец")
    receipts.save(db, "payment", rid, await file.read())
    bg.add_task(notifier(request).client_receipt_added, f"payment:{rid}")
    return {"ok": True}


# ---------- владелец: вход по Telegram + PIN, дальше обычный API владельца ----------

@tma.get("/whoami")
def whoami(user: dict = Depends(telegram_user), db: Session = Depends(get_db)):
    from hissobot.services import auth

    o = auth.owner_by_telegram(db, int(user["id"]))
    if o is not None:
        return {"role": "owner", "name": o.name, "has_pin": o.pin_hash is not None, "shop": settings.shop_name}
    c = clients.client_by_telegram(db, int(user["id"]))
    return {"role": "client" if c else None, "shop": settings.shop_name}


class PinIn(BaseModel):
    pin: str


@tma.post("/owner/login")
def owner_login(body: PinIn, user: dict = Depends(telegram_user), db: Session = Depends(get_db)):
    """PIN верный — токен владельца на 12 часов (тот же, что у APK, только короче)."""
    from hissobot.services import auth

    o = auth.owner_by_telegram(db, int(user["id"]))
    if o is None:
        raise DomainError("Нет доступа", 403)
    return {"token": auth.pin_login(db, o, body.pin)}


# ---------- сама страница ----------

page = APIRouter()


@page.get("/tma", include_in_schema=False)
@page.get("/tma/", include_in_schema=False)
def tma_page():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"), media_type="text/html",
                        headers={"Cache-Control": "no-cache"})
