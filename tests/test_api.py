from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal, init_db
from app.main import create_app
from app.services.rates import save_rate


@pytest.fixture(scope="module")
def api():
    init_db()
    with SessionLocal() as db:
        save_rate(db, date(2026, 1, 1), D("12000"))
    return TestClient(create_app(run_background=False))


def test_auth(api):
    assert api.get("/api/dashboard").status_code == 401
    assert api.get("/api/dashboard", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert api.post("/api/login", json={"password": "wrong"}).status_code == 403


def test_pending_login(api):
    from app.services import login_requests

    app = api.app
    sent = []

    async def ask(req):
        sent.append(req)

    app.state.ask_login = ask
    try:
        r = api.post("/api/login", json={"password": "secret"}).json()
        assert r["status"] == "pending" and "token" not in r
        rid = r["request_id"]
        assert api.get("/api/login/status", params={"request_id": rid}).json() == {"status": "pending"}
        login_requests.answer(rid, True)
        r = api.get("/api/login/status", params={"request_id": rid}).json()
        assert r["status"] == "approved" and r["token"]
        # одноразово
        assert api.get("/api/login/status", params={"request_id": rid}).json()["status"] == "expired"
    finally:
        del app.state.ask_login


def test_full_flow(api):
    r = api.post("/api/login", json={"password": "secret"}).json()
    h = {"Authorization": f"Bearer {r['token']}"}
    cat = api.post("/api/categories", json={"name": "Кружки"}, headers=h).json()
    assert api.post("/api/categories", json={"name": "Кружки"}, headers=h).status_code == 400
    p = api.post("/api/products", json={"name": "Кружка", "category_id": cat["id"]}, headers=h).json()
    assert p["unit"] == "шт" and p["category_name"] == "Кружки"
    c = api.post("/api/clients", json={"name": "Бобур"}, headers=h).json()

    r = api.post(f"/api/clients/{c['id']}/ops", headers=h, json={
        "type": "give_goods", "currency": "UZS", "product_id": p["id"], "qty": "10", "price": "120 000",
        "date": "2026-12-02"})
    assert r.status_code == 200, r.text
    assert r.json()["amount"] == "1200000.00" and r.json()["product_name"] == "Кружка"
    give_id = r.json()["id"]
    r = api.post(f"/api/clients/{c['id']}/ops", headers=h, json={"type": "receive_money", "currency": "USD",
                                                                  "amount": "20"})
    op_id = r.json()["id"]
    bad = api.post(f"/api/clients/{c['id']}/ops", headers=h, json={"type": "receive_money", "currency": "USD"})
    assert bad.status_code == 400 and "сумму" in bad.json()["detail"]

    d = api.get(f"/api/clients/{c['id']}", headers=h).json()
    assert d["balance"]["uzs"] == "1200000.00" and d["balance"]["usd"] == "-20.00"
    assert d["invite_link"].startswith("https://t.me/test_bot?start=")
    assert len(d["history"]) == 2

    assert api.post(f"/api/ops/{op_id}/cancel", headers=h).json()["ok"]
    d = api.get(f"/api/clients/{c['id']}", headers=h).json()
    assert D(d["balance"]["usd"]) == 0

    dash = api.get("/api/dashboard", headers=h).json()
    assert any(x["name"] == "Бобур" for x in dash["clients"])

    b = api.post("/api/batches", headers=h, json={"name": "П2", "cargo_cost_usd": "50"}).json()
    api.post(f"/api/batches/{b['id']}/items", headers=h, json={"product_id": p["id"], "qty": "50",
                                                                "purchase_price_usd": "2", "sale_price": "36000"})
    bd = api.get(f"/api/batches/{b['id']}", headers=h).json()
    assert bd["items"][0]["landed_per_unit"] == "3.00"
    assert api.delete(f"/api/batch-items/{bd['items'][0]['id']}", headers=h).json()["ok"]
    assert api.get("/api/profit", headers=h).status_code == 200
    assert api.post("/api/rates", headers=h, json={"date": "2026-12-06", "usd_uzs": "12700"}).json()["ok"]
    assert any(x["usd_uzs"] == "12700.00" for x in api.get("/api/rates", headers=h).json()["rows"])
    # чтобы не влиять на отчёт о прибыли в других тестах
    api.post(f"/api/ops/{give_id}/cancel", headers=h)
