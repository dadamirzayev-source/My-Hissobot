"""Веб-программа владельца."""

import hmac
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.db import SessionLocal
from app.models import (
    OP_LABELS,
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

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.globals.update(fmt=ledger.fmt, OP_LABELS=OP_LABELS, Currency=Currency, OpType=OpType,
                             OpStatus=OpStatus)

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class NeedLogin(Exception):
    pass


def require_owner(request: Request):
    if not request.session.get("owner"):
        raise NeedLogin()


def dec(value: str | None) -> Decimal | None:
    if value is None:
        return None
    value = value.replace(" ", "").replace(" ", "").replace(",", ".")
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        raise HTTPException(400, f"Неверное число: {value}")


def opt_int(value: str | None) -> int | None:
    return int(value) if value else None


def opt_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def back(url: str, msg: str | None = None, err: str | None = None) -> RedirectResponse:
    if msg:
        url += ("&" if "?" in url else "?") + "msg=" + msg
    if err:
        url += ("&" if "?" in url else "?") + "err=" + err
    return RedirectResponse(url, status_code=303)


def render(request: Request, name: str, **ctx):
    ctx.setdefault("msg", request.query_params.get("msg"))
    ctx.setdefault("err", request.query_params.get("err"))
    return templates.TemplateResponse(request, name, ctx)


# ---------- APK ----------

APK_PATH = Path(__file__).resolve().parents[2] / "apk" / "MY-HISSOBOT.apk"


@router.get("/app.apk")
def download_apk():
    if not APK_PATH.exists():
        raise HTTPException(404, "APK ещё не собран")
    return FileResponse(APK_PATH, media_type="application/vnd.android.package-archive",
                        filename="MY-HISSOBOT.apk")


# ---------- вход ----------


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    return render(request, "login.html")


@router.post("/login")
async def login(request: Request, password: str = Form(...)):
    if not (settings.owner_password and hmac.compare_digest(password, settings.owner_password)):
        return back("/login", err="Неверный пароль")
    ask = getattr(request.app.state, "ask_login", None)
    if ask is None:  # бот не настроен: только пароль
        request.session["owner"] = True
        return RedirectResponse("/", status_code=303)
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0]
    req = login_requests.create(ip=ip, device=request.headers.get("user-agent", ""))
    try:
        await ask(req)
    except Exception:
        return back("/login", err="Не удалось отправить запрос в бот")
    request.session["login_req"] = req.id
    return RedirectResponse("/login/wait", status_code=303)


@router.get("/login/wait", response_class=HTMLResponse)
def login_wait(request: Request):
    if not request.session.get("login_req"):
        return RedirectResponse("/login", status_code=303)
    return render(request, "login_wait.html")


@router.get("/login/status")
def login_status(request: Request):
    req_id = request.session.get("login_req")
    req = login_requests.get(req_id) if req_id else None
    if req is None:
        return JSONResponse({"status": "expired"})
    if req.status == "approved" and login_requests.consume(req_id):
        request.session.pop("login_req", None)
        request.session["owner"] = True
        return JSONResponse({"status": "approved"})
    if req.status in ("denied", "expired"):
        request.session.pop("login_req", None)
    return JSONResponse({"status": req.status})


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# ---------- главная и клиенты ----------

owner = APIRouter(dependencies=[Depends(require_owner)])


@owner.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    rows = ledger.all_balances(db)
    today_rate = rate_on(db, date.today())
    attention = db.scalars(
        select(Operation)
        .options(selectinload(Operation.client), selectinload(Operation.product))
        .where(Operation.status == OpStatus.DISPUTED)
        .order_by(Operation.id.desc())
    ).all()
    return render(request, "dashboard.html", rows=rows, total=ledger.total_balance(rows),
                  rate=today_rate, attention=attention)


@owner.post("/clients")
def create_client(name: str = Form(...), phone: str = Form(""), note: str = Form(""),
                  db: Session = Depends(get_db)):
    c = Client(name=name.strip(), phone=phone.strip() or None, note=note.strip() or None)
    db.add(c)
    db.commit()
    return back(f"/clients/{c.id}", msg="Клиент добавлен")


@owner.get("/clients/{client_id}", response_class=HTMLResponse)
def client_page(client_id: int, request: Request, db: Session = Depends(get_db)):
    client = db.get(Client, client_id)
    if not client:
        raise HTTPException(404)
    products = db.scalars(select(Product).options(selectinload(Product.category)).order_by(Product.name)).all()
    invite = None
    if settings.bot_username:
        invite = f"https://t.me/{settings.bot_username}?start={client.invite_code}"
    return render(request, "client.html", client=client, balance=ledger.client_balance(db, client_id),
                  history=ledger.client_history(db, client_id), products=products,
                  rate=rate_on(db, date.today()), invite=invite, today=date.today())


@owner.post("/clients/{client_id}/edit")
def edit_client(client_id: int, name: str = Form(...), phone: str = Form(""), note: str = Form(""),
                db: Session = Depends(get_db)):
    c = db.get(Client, client_id)
    c.name, c.phone, c.note = name.strip(), phone.strip() or None, note.strip() or None
    db.commit()
    return back(f"/clients/{client_id}", msg="Сохранено")


@owner.post("/clients/{client_id}/ops")
async def add_operation(client_id: int, request: Request, db: Session = Depends(get_db)):
    f = await request.form()
    try:
        op = ledger.create_operation(
            db,
            client_id=client_id,
            type=OpType(f["type"]),
            currency=Currency(f["currency"]),
            amount=dec(f.get("amount")),
            product_id=opt_int(f.get("product_id")),
            qty=dec(f.get("qty")),
            price=dec(f.get("price")),
            op_date=opt_date(f.get("op_date")),
            note=(f.get("note") or "").strip(),
        )
    except ledger.LedgerError as e:
        return back(f"/clients/{client_id}", err=str(e))
    notifier = getattr(request.app.state, "notify_client", None)
    if notifier:
        await notifier(op.id)
    return back(f"/clients/{client_id}", msg="Операция сохранена")


@owner.post("/ops/{op_id}/cancel")
def cancel_op(op_id: int, db: Session = Depends(get_db)):
    op = ledger.cancel_operation(db, op_id)
    return back(f"/clients/{op.client_id}", msg="Операция отменена")


@owner.post("/ops/{op_id}/confirm")
def confirm_op(op_id: int, db: Session = Depends(get_db)):
    op = db.get(Operation, op_id)
    op.status = OpStatus.CONFIRMED
    db.commit()
    return back(f"/clients/{op.client_id}", msg="Отмечено как подтверждённое")


# ---------- категории и товары ----------


@owner.get("/catalog", response_class=HTMLResponse)
def catalog(request: Request, db: Session = Depends(get_db)):
    cats = db.scalars(select(Category).options(selectinload(Category.products)).order_by(Category.name)).all()
    no_cat = db.scalars(select(Product).where(Product.category_id.is_(None)).order_by(Product.name)).all()
    return render(request, "catalog.html", cats=cats, no_cat=no_cat)


@owner.post("/categories")
def create_category(name: str = Form(...), db: Session = Depends(get_db)):
    name = name.strip()
    if db.scalar(select(Category).where(Category.name == name)):
        return back("/catalog", err="Такая категория уже есть")
    db.add(Category(name=name))
    db.commit()
    return back("/catalog", msg="Категория добавлена")


@owner.post("/products")
def create_product(name: str = Form(...), category_id: str = Form(""), unit: str = Form("шт"),
                   db: Session = Depends(get_db)):
    db.add(Product(name=name.strip(), category_id=opt_int(category_id), unit=unit.strip() or "шт"))
    db.commit()
    return back("/catalog", msg="Товар добавлен")


# ---------- партии (закрытая часть) ----------


@owner.get("/batches", response_class=HTMLResponse)
def batches(request: Request, db: Session = Depends(get_db)):
    rows = db.scalars(select(Batch).options(selectinload(Batch.items)).order_by(Batch.arrived_on.desc())).all()
    return render(request, "batches.html", batches=rows, today=date.today())


@owner.post("/batches")
def create_batch(name: str = Form(...), arrived_on: str = Form(""), cargo_cost_usd: str = Form("0"),
                 note: str = Form(""), db: Session = Depends(get_db)):
    b = Batch(name=name.strip(), arrived_on=opt_date(arrived_on) or date.today(),
              cargo_cost_usd=dec(cargo_cost_usd) or Decimal("0"), note=note.strip() or None)
    db.add(b)
    db.commit()
    return back(f"/batches/{b.id}", msg="Партия создана")


@owner.get("/batches/{batch_id}", response_class=HTMLResponse)
def batch_page(batch_id: int, request: Request, db: Session = Depends(get_db)):
    b = db.scalars(
        select(Batch).options(selectinload(Batch.items).selectinload(BatchItem.product)).where(Batch.id == batch_id)
    ).first()
    if not b:
        raise HTTPException(404)
    rate = rate_on(db, date.today())
    costs = ledger.batch_costs(b, rate)
    products = db.scalars(select(Product).order_by(Product.name)).all()
    purchase = sum((c.item.qty * c.item.purchase_price_usd for c in costs), Decimal("0"))
    return render(request, "batch.html", batch=b, costs=costs, products=products, rate=rate,
                  purchase_total=ledger.q2(purchase))


@owner.post("/batches/{batch_id}/edit")
def edit_batch(batch_id: int, name: str = Form(...), arrived_on: str = Form(""), cargo_cost_usd: str = Form("0"),
               note: str = Form(""), db: Session = Depends(get_db)):
    b = db.get(Batch, batch_id)
    b.name = name.strip()
    b.arrived_on = opt_date(arrived_on) or b.arrived_on
    b.cargo_cost_usd = dec(cargo_cost_usd) or Decimal("0")
    b.note = note.strip() or None
    db.commit()
    return back(f"/batches/{batch_id}", msg="Сохранено")


@owner.post("/batches/{batch_id}/items")
def add_batch_item(batch_id: int, product_id: int = Form(...), qty: str = Form(...),
                   purchase_price_usd: str = Form(...), cargo_usd: str = Form(""), sale_price: str = Form(""),
                   sale_currency: str = Form("UZS"), db: Session = Depends(get_db)):
    q = dec(qty)
    if not q or q <= 0:
        return back(f"/batches/{batch_id}", err="Количество должно быть больше нуля")
    db.add(BatchItem(batch_id=batch_id, product_id=product_id, qty=q,
                     purchase_price_usd=dec(purchase_price_usd) or Decimal("0"), cargo_usd=dec(cargo_usd),
                     sale_price=dec(sale_price), sale_currency=Currency(sale_currency)))
    db.commit()
    return back(f"/batches/{batch_id}", msg="Товар добавлен в партию")


@owner.post("/batch-items/{item_id}/delete")
def delete_batch_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(BatchItem, item_id)
    batch_id = item.batch_id
    db.delete(item)
    db.commit()
    return back(f"/batches/{batch_id}", msg="Позиция удалена")


# ---------- прибыль ----------


@owner.get("/profit", response_class=HTMLResponse)
def profit(request: Request, date_from: str = "", date_to: str = "", db: Session = Depends(get_db)):
    rep = ledger.profit_report(db, opt_date(date_from), opt_date(date_to))
    return render(request, "profit.html", rep=rep, date_from=date_from, date_to=date_to)


# ---------- курс ----------


@owner.get("/rates", response_class=HTMLResponse)
def rates(request: Request, db: Session = Depends(get_db)):
    rows = db.scalars(select(ExchangeRate).order_by(ExchangeRate.on_date.desc()).limit(60)).all()
    return render(request, "rates.html", rows=rows, today=date.today())


@owner.post("/rates")
def set_rate(on_date: str = Form(...), usd_uzs: str = Form(...), db: Session = Depends(get_db)):
    save_rate(db, date.fromisoformat(on_date), dec(usd_uzs), source="manual")
    return back("/rates", msg="Курс сохранён")


@owner.post("/rates/refresh")
def refresh_rate(db: Session = Depends(get_db)):
    row = update_today(db)
    if row is None:
        return back("/rates", err="Не удалось получить курс ЦБ")
    return back("/rates", msg="Курс ЦБ обновлён")


router.include_router(owner)
