"""JSON API для Android-приложения.

Вход: пароль + подтверждение в Telegram-боте владельца (как в вебе).
После подтверждения приложение получает токен и шлёт его в заголовке
`Authorization: Bearer <токен>`.
"""

import hmac
import time
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import (
    OP_LABELS,
    STATUS_LABELS,
    Batch,
    BatchItem,
    Category,
    Client,
    Currency,
    ExchangeRate,
    Operation,
    OpStatus,
    OpType,
    Product,
)
from app.services import ledger, login_requests
from app.services.rates import rate_on, save_rate, update_today
from app.web.routes import get_db

TOKEN_MAX_AGE = 60 * 60 * 24 * 90  # 90 дней
_serializer = URLSafeTimedSerializer(settings.secret_key, salt="hissobot-api")

api = APIRouter(prefix="/api")


# ---------- токен ----------


def make_token() -> str:
    return _serializer.dumps({"owner": True})


def require_token(request: Request) -> None:
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not token:
        raise HTTPException(401, "Нужен вход")
    try:
        data = _serializer.loads(token, max_age=TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        raise HTTPException(401, "Вход устарел, войдите снова")
    if not data.get("owner"):
        raise HTTPException(401, "Нужен вход")


# ---------- защита от подбора пароля ----------

_fails: dict[str, list[float]] = defaultdict(list)
FAIL_WINDOW = 15 * 60
FAIL_LIMIT = 10


def _too_many(ip: str) -> bool:
    now = time.time()
    _fails[ip] = [t for t in _fails[ip] if now - t < FAIL_WINDOW]
    return len(_fails[ip]) >= FAIL_LIMIT


# ---------- помощники ----------


def s(x: Decimal | None) -> str | None:
    """Decimal -> строка без потери точности."""
    if x is None:
        return None
    return format(x, "f")


def dec(value) -> Decimal | None:
    if value is None:
        return None
    value = str(value).replace(" ", "").replace(" ", "").replace(",", ".")
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        raise HTTPException(400, f"Неверное число: {value}")


def opt_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(400, f"Неверная дата: {value}")


def bal_json(b: ledger.Balance, rate: Decimal | None) -> dict:
    return {"usd": s(b.usd), "uzs": s(b.uzs), "total_usd": s(b.in_usd(rate))}


def client_json(c: Client) -> dict:
    return {"id": c.id, "name": c.name, "phone": c.phone, "note": c.note, "bot_connected": bool(c.telegram_id)}


def op_json(op: Operation, with_client: bool = False) -> dict:
    d = {
        "id": op.id,
        "client_id": op.client_id,
        "date": op.op_date.isoformat(),
        "type": op.type.value,
        "type_label": OP_LABELS[op.type],
        "currency": op.currency.value,
        "amount": s(op.amount),
        "signed_amount": s(op.signed_amount),
        "rate": s(op.rate),
        "product_id": op.product_id,
        "product_name": op.product.name if op.product else None,
        "qty": s(op.qty),
        "price": s(op.price),
        "note": op.note,
        "status": op.status.value,
        "status_label": STATUS_LABELS[op.status],
        "client_comment": op.client_comment,
    }
    if with_client:
        d["client_name"] = op.client.name
    return d


def product_json(p: Product) -> dict:
    return {"id": p.id, "name": p.name, "unit": p.unit, "category_id": p.category_id,
            "category_name": p.category.name if p.category else None}


# ---------- вход ----------


class LoginIn(BaseModel):
    password: str


@api.post("/login")
async def api_login(body: LoginIn, request: Request):
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    if _too_many(ip):
        raise HTTPException(429, "Слишком много попыток. Подождите 15 минут.")
    if not (settings.owner_password and hmac.compare_digest(body.password, settings.owner_password)):
        _fails[ip].append(time.time())
        raise HTTPException(403, "Неверный пароль")
    ask = getattr(request.app.state, "ask_login", None)
    if ask is None:  # бот не настроен: только пароль
        return {"status": "approved", "token": make_token()}
    req = login_requests.create(ip=ip, device=request.headers.get("user-agent", "") or "Android")
    try:
        await ask(req)
    except Exception:
        raise HTTPException(502, "Не удалось отправить запрос в Telegram-бот")
    return {"status": "pending", "request_id": req.id}


@api.get("/login/status")
def api_login_status(request_id: str):
    req = login_requests.get(request_id)
    if req is None:
        return {"status": "expired"}
    if req.status == "approved" and login_requests.consume(request_id):
        return {"status": "approved", "token": make_token()}
    return {"status": req.status}


# ---------- всё ниже: только с токеном ----------

owner = APIRouter(dependencies=[Depends(require_token)])


@owner.get("/me")
def me():
    return {"ok": True}


@owner.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    rate = rate_on(db, date.today())
    rows = ledger.all_balances(db)
    total = ledger.total_balance(rows)
    attention = db.scalars(
        select(Operation)
        .options(selectinload(Operation.client), selectinload(Operation.product))
        .where(Operation.status.in_([OpStatus.DISPUTED, OpStatus.PENDING]))
        .order_by(Operation.id.desc())
        .limit(50)
    ).all()
    return {
        "rate": s(rate),
        "today": date.today().isoformat(),
        "total": bal_json(total, rate),
        "clients": [{**client_json(c), "balance": bal_json(b, rate)} for c, b in rows],
        "attention": [op_json(o, with_client=True) for o in attention],
    }


# ----- клиенты -----


class ClientIn(BaseModel):
    name: str
    phone: str | None = None
    note: str | None = None


@owner.post("/clients")
def create_client(body: ClientIn, db: Session = Depends(get_db)):
    if not body.name.strip():
        raise HTTPException(400, "Введите имя")
    c = Client(name=body.name.strip(), phone=(body.phone or "").strip() or None,
               note=(body.note or "").strip() or None)
    db.add(c)
    db.commit()
    return client_json(c)


@owner.get("/clients/{client_id}")
def client_detail(client_id: int, db: Session = Depends(get_db)):
    c = db.get(Client, client_id)
    if not c:
        raise HTTPException(404, "Клиент не найден")
    rate = rate_on(db, date.today())
    invite = f"https://t.me/{settings.bot_username}?start={c.invite_code}" if settings.bot_username else None
    return {
        "client": client_json(c),
        "balance": bal_json(ledger.client_balance(db, client_id), rate),
        "rate": s(rate),
        "invite_link": invite,
        "invite_code": c.invite_code,
        "history": [op_json(o) for o in ledger.client_history(db, client_id)],
    }


@owner.put("/clients/{client_id}")
def edit_client(client_id: int, body: ClientIn, db: Session = Depends(get_db)):
    c = db.get(Client, client_id)
    if not c:
        raise HTTPException(404, "Клиент не найден")
    if not body.name.strip():
        raise HTTPException(400, "Введите имя")
    c.name = body.name.strip()
    c.phone = (body.phone or "").strip() or None
    c.note = (body.note or "").strip() or None
    db.commit()
    return client_json(c)


class OpIn(BaseModel):
    type: str
    currency: str
    amount: str | None = None
    product_id: int | None = None
    qty: str | None = None
    price: str | None = None
    date: str | None = None
    note: str | None = None


@owner.post("/clients/{client_id}/ops")
async def add_operation(client_id: int, body: OpIn, request: Request, db: Session = Depends(get_db)):
    try:
        op = ledger.create_operation(
            db,
            client_id=client_id,
            type=OpType(body.type),
            currency=Currency(body.currency),
            amount=dec(body.amount),
            product_id=body.product_id,
            qty=dec(body.qty),
            price=dec(body.price),
            op_date=opt_date(body.date),
            note=(body.note or "").strip(),
        )
    except ValueError as e:  # LedgerError и неверный type/currency
        raise HTTPException(400, str(e))
    notifier = getattr(request.app.state, "notify_client", None)
    if notifier:
        await notifier(op.id)
    db.refresh(op, ["product"])
    return op_json(op)


@owner.post("/ops/{op_id}/cancel")
def cancel_op(op_id: int, db: Session = Depends(get_db)):
    try:
        op = ledger.cancel_operation(db, op_id)
    except ledger.LedgerError as e:
        raise HTTPException(404, str(e))
    return {"ok": True, "client_id": op.client_id}


@owner.post("/ops/{op_id}/confirm")
def confirm_op(op_id: int, db: Session = Depends(get_db)):
    op = db.get(Operation, op_id)
    if not op:
        raise HTTPException(404, "Операция не найдена")
    op.status = OpStatus.CONFIRMED
    db.commit()
    return {"ok": True, "client_id": op.client_id}


# ----- категории и товары -----


@owner.get("/catalog")
def catalog(db: Session = Depends(get_db)):
    cats = db.scalars(select(Category).order_by(Category.name)).all()
    products = db.scalars(select(Product).options(selectinload(Product.category)).order_by(Product.name)).all()
    return {"categories": [{"id": c.id, "name": c.name} for c in cats],
            "products": [product_json(p) for p in products]}


class NameIn(BaseModel):
    name: str


@owner.post("/categories")
def create_category(body: NameIn, db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Введите название")
    if db.scalar(select(Category).where(Category.name == name)):
        raise HTTPException(400, "Такая категория уже есть")
    c = Category(name=name)
    db.add(c)
    db.commit()
    return {"id": c.id, "name": c.name}


class ProductIn(BaseModel):
    name: str
    category_id: int | None = None
    unit: str | None = None


@owner.post("/products")
def create_product(body: ProductIn, db: Session = Depends(get_db)):
    if not body.name.strip():
        raise HTTPException(400, "Введите название")
    p = Product(name=body.name.strip(), category_id=body.category_id, unit=(body.unit or "").strip() or "шт")
    db.add(p)
    db.commit()
    db.refresh(p, ["category"])
    return product_json(p)


# ----- партии (закрытая часть) -----


def _purchase_total(b: Batch) -> Decimal:
    return ledger.q2(sum((i.qty * i.purchase_price_usd for i in b.items), Decimal("0")))


@owner.get("/batches")
def batches(db: Session = Depends(get_db)):
    rows = db.scalars(select(Batch).options(selectinload(Batch.items)).order_by(Batch.arrived_on.desc())).all()
    return [{"id": b.id, "name": b.name, "arrived_on": b.arrived_on.isoformat(), "cargo_cost_usd": s(b.cargo_cost_usd),
             "items_count": len(b.items), "purchase_total_usd": s(_purchase_total(b)), "note": b.note} for b in rows]


class BatchIn(BaseModel):
    name: str
    arrived_on: str | None = None
    cargo_cost_usd: str | None = None
    note: str | None = None


@owner.post("/batches")
def create_batch(body: BatchIn, db: Session = Depends(get_db)):
    if not body.name.strip():
        raise HTTPException(400, "Введите название")
    b = Batch(name=body.name.strip(), arrived_on=opt_date(body.arrived_on) or date.today(),
              cargo_cost_usd=dec(body.cargo_cost_usd) or Decimal("0"), note=(body.note or "").strip() or None)
    db.add(b)
    db.commit()
    return {"id": b.id}


@owner.get("/batches/{batch_id}")
def batch_detail(batch_id: int, db: Session = Depends(get_db)):
    b = db.scalars(
        select(Batch).options(selectinload(Batch.items).selectinload(BatchItem.product)).where(Batch.id == batch_id)
    ).first()
    if not b:
        raise HTTPException(404, "Партия не найдена")
    rate = rate_on(db, date.today())
    costs = ledger.batch_costs(b, rate)
    return {
        "id": b.id, "name": b.name, "arrived_on": b.arrived_on.isoformat(), "cargo_cost_usd": s(b.cargo_cost_usd),
        "note": b.note, "rate": s(rate), "purchase_total_usd": s(_purchase_total(b)),
        "items": [{
            "id": c.item.id, "product_id": c.item.product_id, "product_name": c.item.product.name,
            "unit": c.item.product.unit, "qty": s(c.item.qty), "purchase_price_usd": s(c.item.purchase_price_usd),
            "cargo_usd": s(c.item.cargo_usd), "cargo_total": s(c.cargo_total), "cargo_per_unit": s(c.cargo_per_unit),
            "landed_per_unit": s(c.landed_per_unit), "sale_price": s(c.item.sale_price),
            "sale_currency": c.item.sale_currency.value, "sale_per_unit_usd": s(c.sale_per_unit_usd),
            "margin_per_unit_usd": s(c.margin_per_unit_usd),
        } for c in costs],
    }


@owner.put("/batches/{batch_id}")
def edit_batch(batch_id: int, body: BatchIn, db: Session = Depends(get_db)):
    b = db.get(Batch, batch_id)
    if not b:
        raise HTTPException(404, "Партия не найдена")
    if not body.name.strip():
        raise HTTPException(400, "Введите название")
    b.name = body.name.strip()
    b.arrived_on = opt_date(body.arrived_on) or b.arrived_on
    b.cargo_cost_usd = dec(body.cargo_cost_usd) or Decimal("0")
    b.note = (body.note or "").strip() or None
    db.commit()
    return {"id": b.id}


class BatchItemIn(BaseModel):
    product_id: int
    qty: str
    purchase_price_usd: str
    cargo_usd: str | None = None
    sale_price: str | None = None
    sale_currency: str = "UZS"


@owner.post("/batches/{batch_id}/items")
def add_batch_item(batch_id: int, body: BatchItemIn, db: Session = Depends(get_db)):
    if not db.get(Batch, batch_id):
        raise HTTPException(404, "Партия не найдена")
    if not db.get(Product, body.product_id):
        raise HTTPException(400, "Выберите товар")
    q = dec(body.qty)
    if not q or q <= 0:
        raise HTTPException(400, "Количество должно быть больше нуля")
    try:
        cur = Currency(body.sale_currency)
    except ValueError:
        raise HTTPException(400, "Неверная валюта")
    item = BatchItem(batch_id=batch_id, product_id=body.product_id, qty=q,
                     purchase_price_usd=dec(body.purchase_price_usd) or Decimal("0"), cargo_usd=dec(body.cargo_usd),
                     sale_price=dec(body.sale_price), sale_currency=cur)
    db.add(item)
    db.commit()
    return {"id": item.id}


@owner.delete("/batch-items/{item_id}")
def delete_batch_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(BatchItem, item_id)
    if not item:
        raise HTTPException(404, "Позиция не найдена")
    db.delete(item)
    db.commit()
    return {"ok": True}


# ----- прибыль -----


@owner.get("/profit")
def profit(date_from: str = "", date_to: str = "", db: Session = Depends(get_db)):
    rep = ledger.profit_report(db, opt_date(date_from), opt_date(date_to))
    return {
        "revenue_usd": s(rep.revenue_usd), "cost_usd": s(rep.cost_usd), "profit_usd": s(rep.profit_usd),
        "rows": [{"product_id": r.product.id, "product_name": r.product.name, "unit": r.product.unit,
                  "qty": s(r.qty), "revenue_usd": s(r.revenue_usd), "cost_usd": s(r.cost_usd),
                  "profit_usd": s(r.profit_usd), "no_cost": r.no_cost, "no_rate": r.no_rate} for r in rep.rows],
    }


# ----- курс -----


@owner.get("/rates")
def rates(db: Session = Depends(get_db)):
    rows = db.scalars(select(ExchangeRate).order_by(ExchangeRate.on_date.desc()).limit(60)).all()
    return {"today": s(rate_on(db, date.today())),
            "rows": [{"date": r.on_date.isoformat(), "usd_uzs": s(r.usd_uzs), "source": r.source} for r in rows]}


class RateIn(BaseModel):
    date: str
    usd_uzs: str


@owner.post("/rates")
def set_rate(body: RateIn, db: Session = Depends(get_db)):
    value = dec(body.usd_uzs)
    if not value or value <= 0:
        raise HTTPException(400, "Курс должен быть больше нуля")
    save_rate(db, opt_date(body.date) or date.today(), value, source="manual")
    return {"ok": True}


@owner.post("/rates/refresh")
def refresh_rate(db: Session = Depends(get_db)):
    row = update_today(db)
    if row is None:
        raise HTTPException(502, "Не удалось получить курс ЦБ")
    return {"ok": True, "usd_uzs": s(row.usd_uzs)}


api.include_router(owner)
