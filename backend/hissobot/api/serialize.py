"""Превращение объектов в JSON. Деньги и количество — строками, чтобы не терять точность."""

from decimal import Decimal

from hissobot.config import settings
from hissobot.models import (
    Client,
    HistoryEvent,
    PaymentRequest,
    Payout,
    Product,
    ReturnRequest,
    StockMovement,
    Transfer,
)
from hissobot.money import CENT
from hissobot.services.holdings import Holding


def s(x) -> str | None:
    if x is None:
        return None
    return str(Decimal(x))


def m(x) -> str | None:
    if x is None:
        return None
    return str(Decimal(x).quantize(CENT))


def dt(v):
    return v.isoformat() if v else None


def money_map(d: dict) -> dict:
    return {k: m(v) for k, v in d.items()}


def photo_url(p: Product) -> str | None:
    if not p.photo:
        return None
    return f"{settings.public_url}/media/{p.photo}" if settings.public_url else f"/media/{p.photo}"


def product(p: Product, stock: dict | None = None) -> dict:
    out = {
        "id": p.id, "name": p.name, "sku": p.sku, "unit": p.unit, "category_id": p.category_id,
        "category": p.category.name if p.category else None,
        "price": m(p.price), "currency": p.currency, "cost_price": m(p.cost_price),
        "description": p.description, "photo_url": photo_url(p), "is_active": p.is_active,
        "stock": s(p.stock_qty),
    }
    if stock:
        out.update(reserved=s(stock["reserved"]), available=s(stock["available"]), at_clients=s(stock["at_clients"]))
    return out


def movement(mv: StockMovement) -> dict:
    return {"id": mv.id, "product_id": mv.product_id, "product": mv.product.name, "qty_change": s(mv.qty_change),
            "kind": mv.kind, "comment": mv.comment, "actor": mv.actor, "created_at": dt(mv.created_at)}


def client(c: Client, balance: dict | None = None) -> dict:
    out = {"id": c.id, "name": c.name, "phone": c.phone, "note": c.note,
           "telegram_linked": c.telegram_id is not None, "telegram_username": c.telegram_username,
           "lang": c.lang, "kind": c.kind or "regular",
           "archived": c.archived, "created_at": dt(c.created_at)}
    if balance is not None:
        out["balance"] = money_map(balance)
    return out


def transfer(t: Transfer, client_name: str | None = None) -> dict:
    return {
        "id": t.id, "client_id": t.client_id, "client": client_name, "status": t.status, "direction": t.direction,
        "awaiting": t.awaiting,
        "created_by": t.created_by,
        "owner_comment": t.owner_comment, "client_comment": t.client_comment,
        "created_at": dt(t.created_at), "decided_at": dt(t.decided_at),
        "items": [{"id": i.id, "product_id": i.product_id, "product": i.product_name, "unit": i.unit,
                   "qty": s(i.qty), "unit_price": m(i.unit_price), "currency": i.currency,
                   "line_total": m(i.line_total)} for i in t.items],
    }


def payment(p: PaymentRequest, client_name: str | None = None) -> dict:
    return {"type": "payment", "id": p.id, "client_id": p.client_id, "client": client_name,
            "amount": m(p.amount), "currency": p.currency, "status": p.status, "created_by": p.created_by,
            "client_comment": p.client_comment, "owner_comment": p.owner_comment, "has_receipt": bool(p.receipt),
            "created_at": dt(p.created_at), "decided_at": dt(p.decided_at)}


def payout(p: Payout, client_name: str | None = None) -> dict:
    return {"type": "payout", "id": p.id, "client_id": p.client_id, "client": client_name,
            "amount": m(p.amount), "currency": p.currency, "status": p.status, "created_by": p.created_by,
            "client_comment": p.client_comment, "owner_comment": p.owner_comment, "has_receipt": bool(p.receipt),
            "created_at": dt(p.created_at), "decided_at": dt(p.decided_at)}


def return_request(r: ReturnRequest, client_name: str | None = None) -> dict:
    return {"type": "return", "id": r.id, "client_id": r.client_id, "client": client_name, "status": r.status,
            "client_comment": r.client_comment, "owner_comment": r.owner_comment,
            "created_at": dt(r.created_at), "decided_at": dt(r.decided_at),
            "items": [{"id": i.id, "transfer_item_id": i.transfer_item_id, "product": i.transfer_item.product_name,
                       "unit": i.transfer_item.unit, "qty": s(i.qty), "unit_price": m(i.unit_price),
                       "currency": i.currency, "line_total": m(i.line_total)} for i in r.items]}


def holding(h: Holding) -> dict:
    return {"transfer_item_id": h.transfer_item_id, "transfer_id": h.transfer_id, "product_id": h.product_id,
            "product": h.product_name, "unit": h.unit, "unit_price": m(h.unit_price), "currency": h.currency,
            "received": s(h.received), "returned": s(h.returned), "pending_return": s(h.pending_return),
            "on_hand": s(h.on_hand), "returnable": s(h.returnable), "received_at": dt(h.received_at)}


def event(e: HistoryEvent) -> dict:
    return {"id": e.id, "kind": e.kind, "actor": e.actor, "text": e.text, "text_uz": e.text_uz, "comment": e.comment,
            "ref_type": e.ref_type, "ref_id": e.ref_id, "created_at": dt(e.created_at)}


def report(rep: dict) -> dict:
    p = rep["pending"]
    return {
        "balance": money_map(rep["balance"]),
        "goods_value": money_map(rep["goods_value"]),
        "holdings": [holding(h) for h in rep["holdings"]],
        "pending": {"transfers": [transfer(t) for t in p["transfers"]],
                    "payments": [payment(x) for x in p["payments"]],
                    "returns": [return_request(x) for x in p["returns"]],
                    "payouts": [payout(x) for x in p["payouts"]]},
        "history": [event(e) for e in rep["history"]],
    }
