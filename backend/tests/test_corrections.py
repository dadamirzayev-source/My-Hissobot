"""Владелец исправляет подтверждённое — только с паролем; клиент получает уведомление."""
from decimal import Decimal as D

from hissobot.services import ledger, payouts, reports, transfers


def test_fix_payout_currency_with_password(api, db, setup, notifier):
    a = setup["a"]
    p = payouts.create(db, a, "4000000", "USD", "kartaga utkazdim")
    payouts.client_decide(db, p.id, a, True)
    assert ledger.balance(db, a)["USD"] == D("4000000")

    r = api.post(f"/api/payouts/{p.id}/correct", json={"password": "wrong", "amount": "4000000", "currency": "UZS"})
    assert r.status_code == 403 and "пароль" in r.json()["detail"]
    db.expire_all()
    assert ledger.balance(db, a)["USD"] == D("4000000")

    r = api.post(f"/api/payouts/{p.id}/correct",
                 json={"password": "secret", "amount": "4000000", "currency": "UZS", "comment": "ошибся валютой"})
    assert r.status_code == 200, r.text
    assert r.json()["currency"] == "UZS"
    db.expire_all()
    bal = ledger.balance(db, a)
    assert bal["USD"] == D("0") and bal["UZS"] == D("4000000")
    assert ("corrected", f"payout:{p.id}") in notifier.events
    assert any("исправил" in e.text for e in reports.history(db, a))
    # второе исправление считается от уже исправленного
    r = api.post(f"/api/payouts/{p.id}/correct", json={"password": "secret", "amount": "3500000", "currency": "UZS"})
    assert r.status_code == 200
    db.expire_all()
    assert ledger.balance(db, a)["UZS"] == D("3500000") and ledger.balance(db, a)["USD"] == D("0")


def test_fix_payment(api, db, setup):
    a = setup["a"]
    p = api.post(f"/api/clients/{a}/payments", json={"amount": "100", "currency": "USD"}).json()
    r = api.post(f"/api/payments/{p['id']}/correct", json={"password": "secret", "amount": "1200000", "currency": "UZS"})
    assert r.status_code == 200, r.text
    db.expire_all()
    bal = ledger.balance(db, a)
    assert bal["USD"] == D("0") and bal["UZS"] == D("-1200000")


def test_fix_confirmed_transfer_qty_price_and_stock(api, db, setup):
    from hissobot.models import Product
    a, cup = setup["a"], setup["cup"]
    stock0 = db.get(Product, cup).stock_qty
    tr = api.post("/api/transfers", json={"client_id": a, "items": [{"product_id": cup, "qty": "5", "price": "10"}]}).json()
    transfers.client_decide(db, tr["id"], a, True)
    item = tr["items"][0]["id"]
    # не подтверждённую так исправить нельзя — только подтверждённую
    r = api.post(f"/api/transfers/{tr['id']}/correct",
                 json={"password": "secret", "items": [{"item_id": item, "qty": "3", "price": "12"}]})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert ledger.balance(db, a)["USD"] == D("36.00")
    assert db.get(Product, cup).stock_qty == stock0 - 3
    t = transfers.get_transfer(db, tr["id"])
    assert t.status == "confirmed" and t.items[0].qty == D("3")


def test_cannot_fix_pending(api, db, setup):
    a = setup["a"]
    p = payouts.create(db, a, "10", "USD")
    r = api.post(f"/api/payouts/{p.id}/correct", json={"password": "secret", "amount": "5", "currency": "USD"})
    assert r.status_code == 400


def test_owner_edits_pending_payout(api, db, setup, notifier):
    a = setup["a"]
    p = api.post(f"/api/clients/{a}/payouts", json={"amount": "300", "currency": "USD"}).json()
    r = api.patch(f"/api/payouts/{p['id']}", json={"amount": "3500000", "currency": "UZS"})
    assert r.status_code == 200, r.text
    assert r.json()["currency"] == "UZS" and r.json()["status"] == "pending"
    assert ("payout_edited", p["id"]) in notifier.events
    payouts.client_decide(db, p["id"], a, True)
    db.expire_all()
    assert ledger.balance(db, a)["UZS"] == D("3500000") and ledger.balance(db, a)["USD"] == D("0")
    assert api.patch(f"/api/payouts/{p['id']}", json={"amount": "1", "currency": "UZS"}).status_code == 400
