from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal, init_db
from app.main import create_app
from app.models import Client
from app.services.rates import save_rate


@pytest.fixture(scope="module")
def web():
    init_db()
    with SessionLocal() as db:
        save_rate(db, date(2026, 1, 1), D("12000"))
    c = TestClient(create_app(run_background=False))
    return c


def test_login_required(web):
    r = web.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    r = web.post("/login", data={"password": "wrong"}, follow_redirects=False)
    assert "err=" in r.headers["location"]


def test_full_flow(web):
    assert web.post("/login", data={"password": "secret"}).status_code == 200
    web.post("/categories", data={"name": "Посуда"})
    r = web.get("/catalog")
    assert "Посуда" in r.text
    web.post("/products", data={"name": "Чайник", "category_id": "1", "unit": "шт"})
    r = web.post("/clients", data={"name": "Ахмад", "phone": "+998", "note": ""}, follow_redirects=False)
    cid = int(r.headers["location"].split("/")[2].split("?")[0])
    r = web.get(f"/clients/{cid}")
    assert "t.me/test_bot?start=" in r.text

    web.post(f"/clients/{cid}/ops", data={"type": "give_goods", "currency": "UZS", "product_id": "1",
                                          "qty": "10", "price": "180 000", "op_date": "2026-12-02"})
    web.post(f"/clients/{cid}/ops", data={"type": "receive_money", "currency": "USD", "amount": "50",
                                          "op_date": "2026-12-03"})
    r = web.get(f"/clients/{cid}")
    assert "1 800 000 сум" in r.text and "-$50.00" in r.text

    r = web.post("/batches", data={"name": "П1", "arrived_on": "2026-11-20", "cargo_cost_usd": "100"},
                 follow_redirects=False)
    bid = int(r.headers["location"].split("/")[2].split("?")[0])
    web.post(f"/batches/{bid}/items", data={"product_id": "1", "qty": "100", "purchase_price_usd": "10",
                                            "sale_price": "180000", "sale_currency": "UZS"})
    r = web.get(f"/batches/{bid}")
    assert "$11.00" in r.text

    r = web.get("/profit")
    assert "$150.00" in r.text and "$40.00" in r.text

    r = web.get("/")
    assert "Ахмад" in r.text
    web.post("/rates", data={"on_date": "2026-12-05", "usd_uzs": "12 600"})
    assert "12 600 сум" in web.get("/rates").text


def test_cancel(web):
    with SessionLocal() as db:
        cid = db.query(Client).first().id
    r = web.get(f"/clients/{cid}")
    assert r.status_code == 200
    web.post("/ops/1/cancel")
    assert "отменено" in web.get(f"/clients/{cid}").text


def test_login_needs_bot_confirmation():
    from app.services import login_requests

    app = create_app(run_background=False)
    asked = []

    async def ask(req):
        asked.append(req)

    app.state.ask_login = ask
    c = TestClient(app)
    r = c.post("/login", data={"password": "secret"}, follow_redirects=False)
    assert r.headers["location"] == "/login/wait"
    assert c.get("/", follow_redirects=False).status_code == 303  # ещё не вошёл
    assert c.get("/login/status").json()["status"] == "pending"
    login_requests.answer(asked[0].id, False)
    assert c.get("/login/status").json()["status"] == "denied"

    c.post("/login", data={"password": "secret"}, follow_redirects=False)
    login_requests.answer(asked[1].id, True)
    assert c.get("/login/status").json()["status"] == "approved"
    assert c.get("/", follow_redirects=False).status_code == 200
    # одобрение одноразовое
    assert login_requests.consume(asked[1].id) is False
