"""HTTP API для приложения владельца. Все маршруты, кроме входа, требуют токен владельца."""

from decimal import Decimal

from fastapi.responses import FileResponse
from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hissobot.api import schemas as sc
from hissobot.api import serialize as js
from hissobot.db import get_db
from hissobot.errors import DomainError
from hissobot.models import Client, HistoryEvent, Owner, PaymentRequest, Payout, ReturnRequest, Transfer
from hissobot.services import (
    auth,
    catalog,
    clients,
    corrections,
    investments,
    ledger,
    payments,
    payouts,
    prices,
    one_time,
    rates,
    receipts,
    reports,
    returns,
    stock,
    transfers,
)
from hissobot.money import fmt_money, fmt_qty
from hissobot.services.notify import Notifier


def notifier(request: Request) -> Notifier:
    return getattr(request.app.state, "notifier", None) or Notifier()


def _token(authorization: str | None) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def current_owner(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> Owner:
    owner = auth.owner_by_token(db, _token(authorization))
    if owner is None:
        raise DomainError("Нужно войти заново", 401)
    return owner


public = APIRouter(prefix="/api")
api = APIRouter(prefix="/api", dependencies=[Depends(current_owner)])


# ---------- вход ----------

@public.get("/health")
def health():
    return {"ok": True}


@public.post("/auth/login")
def login(body: sc.LoginIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else ""
    req = auth.start_login(db, body.password, body.device, ip)
    if req.status == "pending":
        bg.add_task(notifier(request).login_requested, req.id)
    return {"request_id": req.id, "status": req.status,
            "message": "Подтвердите вход в Telegram-боте" if req.status == "pending" else None}


@public.get("/auth/login/{request_id}")
def login_status(request_id: str, db: Session = Depends(get_db)):
    status, token = auth.poll_login(db, request_id)
    return {"status": status, "token": token}


@api.post("/auth/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    auth.logout(db, _token(authorization))
    return {"ok": True}


@api.get("/me")
def me(owner: Owner = Depends(current_owner)):
    return {"id": owner.id, "name": owner.name, "telegram_id": owner.telegram_id}


@api.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    balances = ledger.all_balances(db)
    debt = {"USD": 0, "UZS": 0}
    prepaid = {"USD": 0, "UZS": 0}
    for b in balances.values():
        for cur, v in b.items():
            if v > 0:
                debt[cur] += v
            elif v < 0:
                prepaid[cur] += -v
    rate = rates.latest(db)
    count = lambda model: db.scalar(select(func.count()).select_from(model).where(model.status == "pending"))  # noqa: E731
    pend_tr = transfers.list_transfers(db, status="pending", limit=1000)
    pend_po = payouts.list_payouts(db, status="pending", limit=1000)
    wait_owner = (count(PaymentRequest) + count(ReturnRequest) + sum(1 for t in pend_tr if t.awaiting == "owner")
                  + sum(1 for p in pend_po if p.created_by == "client"))
    wait_client = sum(1 for p in pend_po if p.created_by == "owner") + sum(1 for t in pend_tr if t.awaiting == "client")

    def in_usd(m: dict):
        if rate is None or not rate.usd_uzs:
            return None
        return js.m(Decimal(m["USD"]) + (Decimal(m["UZS"]) / Decimal(rate.usd_uzs)).quantize(Decimal("0.01")))

    return {
        "debt": js.money_map(debt), "prepaid": js.money_map(prepaid),
        "debt_in_usd": in_usd(debt), "prepaid_in_usd": in_usd(prepaid),
        "wait_owner": wait_owner, "wait_client": wait_client,
        "pending_payments": count(PaymentRequest), "pending_returns": count(ReturnRequest),
        "pending_transfers": count(Transfer), "pending_payouts": count(Payout),
        "rate": {"usd_uzs": js.m(rate.usd_uzs), "date": rate.on_date.isoformat()} if rate else None,
        "investments": _invest_line(db),
    }


@api.get("/today")
def today(db: Session = Depends(get_db)):
    """Операции за сегодня (по Ташкенту) по всем клиентам — для главной мини-приложения."""
    from datetime import datetime, time as dtime
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Tashkent")
    start = datetime.combine(datetime.now(tz).date(), dtime.min, tz)
    events = db.scalars(select(HistoryEvent).where(HistoryEvent.ref_type.is_not(None), HistoryEvent.created_at >= start)
                        .order_by(HistoryEvent.id.desc()).limit(200)).all()
    names = _names(db)
    models = {"transfer": Transfer, "payment": PaymentRequest, "payout": Payout, "return": ReturnRequest}
    seen, out = set(), []
    for e in events:
        key = (e.ref_type, e.ref_id)
        model = models.get(e.ref_type)
        if key in seen or not model:
            continue
        seen.add(key)
        r = db.get(model, e.ref_id)
        if r is None:
            continue
        amount = transfers.totals_text(r.items) if e.ref_type in ("transfer", "return") else fmt_money(r.amount, r.currency)
        out.append({"ref_type": e.ref_type, "ref_id": e.ref_id, "client_id": r.client_id, "client": names.get(r.client_id),
                    "direction": getattr(r, "direction", None), "status": r.status, "amount": amount,
                    "created_at": js.dt(r.created_at)})
        if len(out) >= 20:
            break
    return out


def _invest_line(db: Session) -> dict:
    t = investments.overview(db)["totals"]
    return {"active": t["active_count"], "left": js.money_map(t["left"]), "left_usd": js.m(t["left_usd"]) if t["left_usd"] is not None else None}


# ---------- инвестиции ----------

def _inv(i, t: dict, entries: bool = False) -> dict:
    out = {"id": i.id, "name": i.name, "partner": i.partner, "share_pct": js.m(i.share_pct) if i.share_pct is not None else None,
           "started_on": i.started_on.isoformat() if i.started_on else None, "note": i.note, "status": i.status,
           "totals": _inv_totals(t)}
    if entries:
        out["entries"] = [{"id": e.id, "kind": e.kind, "amount": js.m(e.amount), "currency": e.currency,
                           "on_date": e.on_date.isoformat(), "comment": e.comment} for e in i.entries]
    return out


def _inv_totals(t: dict) -> dict:
    out = {}
    for k, v in t.items():
        if isinstance(v, dict):
            out[k] = js.money_map(v)
        elif isinstance(v, Decimal):
            out[k] = js.m(v)
        else:
            out[k] = v
    return out


@api.get("/investments")
def investment_list(db: Session = Depends(get_db)):
    ov = investments.overview(db)
    return {"totals": _inv_totals(ov["totals"]), "projects": [_inv(i, t) for i, t in ov["projects"]],
            "rate": js.m(ov["rate"]) if ov["rate"] else None}


@api.post("/investments")
def investment_create(body: dict, db: Session = Depends(get_db)):
    i = investments.save(db, None, body)
    return _inv(i, investments.totals(i.entries, investments.rate(db)), True)


@api.get("/investments/{iid}")
def investment_get(iid: int, db: Session = Depends(get_db)):
    i = investments.get(db, iid)
    return _inv(i, investments.totals(i.entries, investments.rate(db)), True)


@api.patch("/investments/{iid}")
def investment_edit(iid: int, body: dict, db: Session = Depends(get_db)):
    i = investments.save(db, iid, body)
    return _inv(i, investments.totals(i.entries, investments.rate(db)), True)


@api.post("/investments/{iid}/entries")
def investment_entry(iid: int, body: dict, db: Session = Depends(get_db)):
    investments.add_entry(db, iid, body.get("kind", ""), body.get("amount"), body.get("currency", "USD"),
                          body.get("on_date"), body.get("comment"))
    return investment_get(iid, db)


@api.delete("/investments/{iid}/entries/{eid}")
def investment_entry_delete(iid: int, eid: int, db: Session = Depends(get_db)):
    investments.delete_entry(db, iid, eid)
    db.expire_all()
    return investment_get(iid, db)


# ---------- каталог ----------

@api.get("/categories")
def categories(db: Session = Depends(get_db)):
    return [{"id": c.id, "name": c.name} for c in catalog.list_categories(db)]


@api.post("/categories")
def create_category(body: sc.CategoryIn, db: Session = Depends(get_db)):
    c = catalog.save_category(db, body.name)
    return {"id": c.id, "name": c.name}


@api.patch("/categories/{category_id}")
def edit_category(category_id: int, body: sc.CategoryIn, db: Session = Depends(get_db)):
    c = catalog.save_category(db, body.name, category_id)
    return {"id": c.id, "name": c.name}


@api.delete("/categories/{category_id}")
def delete_category(category_id: int, db: Session = Depends(get_db)):
    catalog.delete_category(db, category_id)
    return {"ok": True}


@api.get("/products")
def products(q: str | None = None, category_id: int | None = None, all: bool = False, db: Session = Depends(get_db)):
    st = {r["product"].id: r for r in stock.stock_rows(db, include_inactive=all)}
    return [js.product(p, st.get(p.id)) for p in catalog.list_products(db, q, category_id, include_inactive=all)]


@api.post("/products")
def create_product(body: sc.ProductIn, db: Session = Depends(get_db)):
    return js.product(catalog.save_product(db, body.model_dump()))


@api.get("/products/{product_id}")
def product(product_id: int, db: Session = Depends(get_db)):
    p = catalog.get_product(db, product_id)
    st = {r["product"].id: r for r in stock.stock_rows(db, include_inactive=True)}
    return js.product(p, st.get(p.id))


@api.patch("/products/{product_id}")
def edit_product(product_id: int, body: sc.ProductIn, db: Session = Depends(get_db)):
    return js.product(catalog.save_product(db, body.model_dump(exclude_unset=True), product_id))


@api.post("/backup/send")
def backup_send(request: Request, bg: BackgroundTasks):
    """«Копия сейчас»: бот присылает владельцу Excel и файл для восстановления."""
    bg.add_task(notifier(request).backup_now, None)
    return {"ok": True}


@api.post("/{ref_type}s/{rid}/receipt")
async def upload_receipt(ref_type: str, rid: int, request: Request, bg: BackgroundTasks,
                         file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Фото чека к оплате (ref_type=payment) или выдаче денег (payout). Сжимается на сервере."""
    if ref_type not in receipts.MODELS:
        raise DomainError("Не найдено", 404)
    content = await file.read()
    r = receipts.save(db, ref_type, rid, content)
    bg.add_task(notifier(request).receipt_added, f"{ref_type}:{rid}")
    return js.payment(r) if ref_type == "payment" else js.payout(r)


@api.get("/{ref_type}s/{rid}/receipt")
def get_receipt(ref_type: str, rid: int, db: Session = Depends(get_db)):
    if ref_type not in receipts.MODELS:
        raise DomainError("Не найдено", 404)
    return FileResponse(receipts.path(db, ref_type, rid), media_type="image/jpeg")


@api.post("/products/{product_id}/photo")
async def upload_photo(product_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    return js.product(catalog.save_photo(db, product_id, content, file.content_type or ""))


# ---------- склад ----------

@api.get("/stock")
def stock_list(db: Session = Depends(get_db)):
    return [js.product(r["product"], r) for r in stock.stock_rows(db)]


@api.post("/stock/restock")
def restock(body: sc.StockIn, db: Session = Depends(get_db)):
    mv = stock.restock(db, body.product_id, body.qty, body.comment)
    return js.movement(mv)


@api.post("/stock/adjust")
def adjust(body: sc.StockIn, db: Session = Depends(get_db)):
    return js.movement(stock.adjust(db, body.product_id, body.qty, body.comment))


@api.get("/stock/movements")
def movements(product_id: int | None = None, db: Session = Depends(get_db)):
    return [js.movement(mv) for mv in stock.movements(db, product_id)]


# ---------- клиенты ----------

def _what(db: Session, client_id: int) -> dict:
    """Что взял разовый клиент: товары последней выдачи и когда."""
    t = db.scalars(select(Transfer).where(Transfer.client_id == client_id, Transfer.direction == "out",
                                          Transfer.status == "confirmed").order_by(Transfer.id.desc())).first()
    if t is None:
        return {}
    return {"what": ", ".join(f"{i.product_name}{'' if i.qty == 1 else f' ×{fmt_qty(i.qty)}'}" for i in t.items),
            "what_at": js.dt(t.created_at)}


@api.get("/clients")
def client_list(archived: bool = False, db: Session = Depends(get_db)):
    balances = ledger.all_balances(db)
    zero = {"USD": Decimal(0), "UZS": Decimal(0)}
    rate = rates.latest(db)
    usd_uzs = Decimal(rate.usd_uzs) if rate and rate.usd_uzs else None
    # последняя операция (сделка или деньги) по каждому клиенту
    last_op = dict(db.execute(select(HistoryEvent.client_id, func.max(HistoryEvent.created_at))
                              .where(HistoryEvent.ref_type.is_not(None)).group_by(HistoryEvent.client_id)).all())
    out = []
    for c in clients.list_clients(db, archived):
        bal = balances.get(c.id, zero)
        d = js.client(c, bal)
        d["last_op_at"] = js.dt(last_op.get(c.id))
        d["total_usd"] = (js.m((Decimal(bal.get("USD", 0)) + Decimal(bal.get("UZS", 0)) / usd_uzs).quantize(Decimal("0.01")))
                          if usd_uzs else None)
        if c.kind == "one_time":
            d.update(_what(db, c.id))
        out.append(d)
    return out


@api.post("/clients/one-time")
def create_one_time(body: sc.OneTimeDebtIn, db: Session = Depends(get_db)):
    c = one_time.create_debt(db, body.name, body.phone, body.item, body.qty, body.price, body.currency,
                             body.paid, body.comment)
    return js.client(c, ledger.balance(db, c.id))


@api.post("/clients")
def create_client(body: sc.ClientIn, db: Session = Depends(get_db)):
    return js.client(clients.create_client(db, body.name or "", body.phone, body.note))


@api.get("/clients/{client_id}")
def client_card(client_id: int, db: Session = Depends(get_db)):
    c = clients.get_client(db, client_id)
    rep = reports.client_report(db, client_id)
    out = {"client": js.client(c), **js.report(rep)}
    if c.kind == "one_time":
        out["client"].update(_what(db, c.id))
    rate = rates.latest(db)
    bal = rep["balance"]
    out["rate"] = {"usd_uzs": js.m(rate.usd_uzs), "date": rate.on_date.isoformat()} if rate and rate.usd_uzs else None
    # итог в долларах по курсу ЦБ: плюс — клиент должен, минус — вы должны клиенту
    out["total_usd"] = (js.m((Decimal(bal.get("USD", 0)) + Decimal(bal.get("UZS", 0)) / Decimal(rate.usd_uzs))
                             .quantize(Decimal("0.01"))) if out["rate"] else None)
    # к строкам истории — сумма, статус и направление записи, на которую они ссылаются
    models = {"transfer": Transfer, "payment": PaymentRequest, "payout": Payout, "return": ReturnRequest}
    cache: dict = {}
    for e in out["history"]:
        model = models.get(e["ref_type"])
        if not model or not e["ref_id"]:
            continue
        key = (e["ref_type"], e["ref_id"])
        if key not in cache:
            cache[key] = db.get(model, e["ref_id"])
        r = cache[key]
        if r is None:
            continue
        if e["ref_type"] in ("transfer", "return"):
            e["amount"] = transfers.totals_text(r.items)
            e["amount_uz"] = transfers.totals_text(r.items, "uz")
        else:
            e["amount"] = fmt_money(r.amount, r.currency)
            e["amount_uz"] = fmt_money(r.amount, r.currency, "uz")
        e["ref_status"] = r.status
        e["has_receipt"] = bool(getattr(r, "receipt", None))
        e["direction"] = getattr(r, "direction", None)
    return out


@api.patch("/clients/{client_id}")
def edit_client(client_id: int, body: sc.ClientIn, db: Session = Depends(get_db)):
    return js.client(clients.update_client(db, client_id, **body.model_dump(exclude_unset=True)))


@api.post("/clients/{client_id}/invite")
def invite(client_id: int, db: Session = Depends(get_db)):
    inv = clients.create_invite(db, client_id)
    return {"token": inv.token, "link": clients.invite_link(inv), "expires_at": js.dt(inv.expires_at)}


@api.post("/clients/{client_id}/unlink")
def unlink(client_id: int, db: Session = Depends(get_db)):
    return js.client(clients.unlink_telegram(db, client_id))


@api.post("/clients/{client_id}/payments")
def record_payment(client_id: int, body: sc.PaymentIn, request: Request, bg: BackgroundTasks,
                   db: Session = Depends(get_db)):
    p = payments.owner_record(db, client_id, body.amount, body.currency, body.comment)
    bg.add_task(notifier(request).payment_decided, p.id)
    return js.payment(p)


# ---------- владелец отдал деньги клиенту ----------

@api.post("/clients/{client_id}/payouts")
def create_payout(client_id: int, body: sc.PaymentIn, request: Request, bg: BackgroundTasks,
                  db: Session = Depends(get_db)):
    p = payouts.create(db, client_id, body.amount, body.currency, body.comment)
    bg.add_task(notifier(request).payout_created, p.id)
    return js.payout(p, clients.get_client(db, client_id).name)


@api.get("/clients/{client_id}/prices")
def client_prices(client_id: int, direction: str = "out", db: Session = Depends(get_db)):
    """Договорные цены клиента: {product_id: цена}. Для товаров без договорной цены — цена из каталога."""
    clients.get_client(db, client_id)
    return {str(pid): js.m(v) for pid, v in prices.client_prices(db, client_id, direction).items()}


@api.get("/clients/{client_id}/items")
def client_items(client_id: int, direction: str = "in", db: Session = Depends(get_db)):
    """Товары не из каталога, которые уже были в сделках с этим клиентом, с последней ценой."""
    clients.get_client(db, client_id)
    return [{**x, "price": js.m(x["price"]), "last_at": js.dt(x["last_at"])}
            for x in prices.recent_free_items(db, client_id, direction)]


@api.get("/payouts")
def payout_list(status: str | None = None, client_id: int | None = None, db: Session = Depends(get_db)):
    names = _names(db)
    return [js.payout(p, names.get(p.client_id)) for p in payouts.list_payouts(db, client_id, status)]


@api.patch("/payouts/{payout_id}")
def edit_payout(payout_id: int, body: sc.PaymentIn, request: Request, bg: BackgroundTasks,
                db: Session = Depends(get_db)):
    """Владелец меняет сумму или валюту, пока клиент не подтвердил."""
    p = payouts.edit(db, payout_id, body.amount, body.currency, body.comment)
    bg.add_task(notifier(request).payout_edited, payout_id)
    return js.payout(p, _names(db).get(p.client_id))


@api.post("/payouts/{payout_id}/decision")
def decide_payout(payout_id: int, body: sc.DecisionIn, request: Request, bg: BackgroundTasks,
                  db: Session = Depends(get_db)):
    """Владелец подтверждает «получил деньги», которое записал клиент."""
    d = payouts.owner_decide(db, payout_id, body.approve, body.comment)
    if d.changed:
        bg.add_task(notifier(request).payout_owner_decided, payout_id)
    p = payouts.get(db, payout_id)
    return {"changed": d.changed, "request": js.payout(p, _names(db).get(p.client_id)),
            "message": None if d.changed else "Уже обработано"}


@api.post("/payouts/{payout_id}/cancel")
def cancel_payout(payout_id: int, body: sc.CommentIn, request: Request, bg: BackgroundTasks,
                  db: Session = Depends(get_db)):
    d = payouts.cancel(db, payout_id, body.comment)
    if d.changed:
        bg.add_task(notifier(request).payout_cancelled, payout_id)
    p = payouts.get(db, payout_id)
    return {"changed": d.changed, "payout": js.payout(p, _names(db).get(p.client_id))}


# ---------- исправление подтверждённого (только с паролем) ----------

def _money_body(body: sc.CorrectIn):
    if body.amount is None or not body.currency:
        raise DomainError("Укажите сумму и валюту")
    return body.amount, body.currency


@api.get("/payments/{payment_id}")
def payment_detail(payment_id: int, db: Session = Depends(get_db)):
    return js.payment(payments.get(db, payment_id))


@api.get("/payouts/{payout_id}")
def payout_detail(payout_id: int, db: Session = Depends(get_db)):
    p = payouts.get(db, payout_id)
    return js.payout(p, _names(db).get(p.client_id))


@api.post("/payments/{payment_id}/correct")
def correct_payment(payment_id: int, body: sc.CorrectIn, request: Request, bg: BackgroundTasks,
                    db: Session = Depends(get_db), owner: Owner = Depends(current_owner)):
    a, cur = _money_body(body)
    p = corrections.correct_payment(db, owner, payment_id, body.password, a, cur, body.comment)
    bg.add_task(notifier(request).corrected, f"payment:{payment_id}")
    return js.payment(p)


@api.post("/payouts/{payout_id}/correct")
def correct_payout(payout_id: int, body: sc.CorrectIn, request: Request, bg: BackgroundTasks,
                   db: Session = Depends(get_db), owner: Owner = Depends(current_owner)):
    a, cur = _money_body(body)
    p = corrections.correct_payout(db, owner, payout_id, body.password, a, cur, body.comment)
    bg.add_task(notifier(request).corrected, f"payout:{payout_id}")
    return js.payout(p, _names(db).get(p.client_id))


@api.post("/transfers/{transfer_id}/correct")
def correct_transfer(transfer_id: int, body: sc.CorrectIn, request: Request, bg: BackgroundTasks,
                     db: Session = Depends(get_db), owner: Owner = Depends(current_owner)):
    corrections.correct_transfer(db, owner, transfer_id, body.password,
                                 [i.model_dump(exclude_none=True) for i in body.items or []], body.comment)
    bg.add_task(notifier(request).corrected, f"transfer:{transfer_id}")
    t = transfers.get_transfer(db, transfer_id)
    return js.transfer(t, _names(db).get(t.client_id))


# ---------- передачи ----------

def _names(db: Session) -> dict[int, str]:
    return dict(db.execute(select(Client.id, Client.name)).all())


@api.post("/transfers")
def create_transfer(body: sc.TransferIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    t = transfers.create_transfer(db, body.client_id, [i.model_dump(exclude_none=True) for i in body.items], body.comment,
                                  body.direction)
    bg.add_task(notifier(request).transfer_created, t.id)
    return js.transfer(t, clients.get_client(db, t.client_id).name)


@api.get("/transfers")
def transfer_list(status: str | None = None, client_id: int | None = None, db: Session = Depends(get_db)):
    names = _names(db)
    return [js.transfer(t, names.get(t.client_id)) for t in transfers.list_transfers(db, client_id, status)]


@api.get("/transfers/{transfer_id}")
def transfer_detail(transfer_id: int, db: Session = Depends(get_db)):
    t = transfers.get_transfer(db, transfer_id)
    return js.transfer(t, _names(db).get(t.client_id))


@api.patch("/transfers/{transfer_id}")
def edit_transfer(transfer_id: int, body: sc.TransferEditIn, request: Request, bg: BackgroundTasks,
                  db: Session = Depends(get_db)):
    """Владелец меняет количество/цену до подтверждения — сделку снова подтверждает клиент."""
    transfers.edit_items(db, transfer_id, [i.model_dump(exclude_none=True) for i in body.items], "owner")
    bg.add_task(notifier(request).transfer_edited, transfer_id)
    t = transfers.get_transfer(db, transfer_id)
    return js.transfer(t, _names(db).get(t.client_id))


@api.post("/transfers/{transfer_id}/decision")
def decide_transfer(transfer_id: int, body: sc.DecisionIn, request: Request, bg: BackgroundTasks,
                    db: Session = Depends(get_db)):
    """Владелец подтверждает или отклоняет сделку, которую изменил клиент."""
    d = transfers.owner_decide(db, transfer_id, body.approve, body.comment)
    if d.changed:
        bg.add_task(notifier(request).transfer_owner_decided, transfer_id)
    t = transfers.get_transfer(db, transfer_id)
    return {"changed": d.changed, "transfer": js.transfer(t, _names(db).get(t.client_id)),
            "message": None if d.changed else "Сделка уже обработана"}


@api.post("/transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: int, body: sc.CommentIn, request: Request, bg: BackgroundTasks,
                    db: Session = Depends(get_db)):
    d = transfers.cancel_transfer(db, transfer_id, body.comment)
    if d.changed:
        bg.add_task(notifier(request).transfer_cancelled, transfer_id)
    t = transfers.get_transfer(db, transfer_id)
    return {"changed": d.changed, "transfer": js.transfer(t, _names(db).get(t.client_id))}


# ---------- заявки на оплату и возврат ----------

@api.get("/requests")
def request_list(status: str | None = "pending", client_id: int | None = None, db: Session = Depends(get_db)):
    names = _names(db)
    items = [js.payment(p, names.get(p.client_id)) for p in payments.list_requests(db, status, client_id)]
    items += [js.return_request(r, names.get(r.client_id)) for r in returns.list_requests(db, status, client_id)]
    if status in (None, "pending"):  # сделки, которые изменил клиент, — ждут подтверждения владельца
        items += [{**js.transfer(t, names.get(t.client_id)), "type": "transfer"}
                  for t in transfers.list_transfers(db, client_id, "pending") if t.awaiting == "owner"]
        items += [js.payout(p, names.get(p.client_id)) for p in payouts.list_payouts(db, client_id, "pending")
                  if p.created_by == "client"]
    items.sort(key=lambda x: x["created_at"] or "", reverse=True)
    return items


@api.post("/payments/{payment_id}/decision")
def decide_payment(payment_id: int, body: sc.DecisionIn, request: Request, bg: BackgroundTasks,
                   db: Session = Depends(get_db)):
    d = payments.owner_decide(db, payment_id, body.approve, body.comment)
    if d.changed:
        bg.add_task(notifier(request).payment_decided, payment_id)
    p = payments.get(db, payment_id)
    return {"changed": d.changed, "request": js.payment(p, _names(db).get(p.client_id)),
            "message": None if d.changed else "Заявка уже обработана"}


@api.post("/returns/{return_id}/decision")
def decide_return(return_id: int, body: sc.DecisionIn, request: Request, bg: BackgroundTasks,
                  db: Session = Depends(get_db)):
    d = returns.owner_decide(db, return_id, body.approve, body.comment)
    if d.changed:
        bg.add_task(notifier(request).return_decided, return_id)
    r = returns.get(db, return_id)
    return {"changed": d.changed, "request": js.return_request(r, _names(db).get(r.client_id)),
            "message": None if d.changed else "Заявка уже обработана"}
