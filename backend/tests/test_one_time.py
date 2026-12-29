"""Разовые клиенты: «Разовый долг» одним окном, список, «Сделать постоянным»."""
from datetime import date

from hissobot.models import ExchangeRate


def test_one_time_debt_flow(api, db, setup):
    db.add(ExchangeRate(on_date=date(2026, 12, 29), usd_uzs="12000", source="cbu"))
    db.commit()
    r = api.post("/api/clients/one-time", json={"name": "Санжар", "phone": "+998900000000", "item": "Инвертор 5 кВт",
                                                "qty": "1", "price": "650", "currency": "USD", "paid": "500",
                                                "comment": "Обещал отдать в январе"})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["kind"] == "one_time" and c["balance"]["USD"] == "150.00" and not c["telegram_linked"]
    row = [x for x in api.get("/api/clients").json() if x["id"] == c["id"]][0]
    assert row["what"] == "Инвертор 5 кВт" and row["total_usd"] == "150.00" and row["last_op_at"]
    regular = [x for x in api.get("/api/clients").json() if x["id"] == setup["a"]][0]
    assert regular["kind"] == "regular"
    card = api.get(f"/api/clients/{c['id']}").json()
    kinds = [e["kind"] for e in card["history"]]
    assert "transfer_confirmed" in kinds and "payment_recorded" in kinds
    # остаток оплатил — долг 0
    api.post(f"/api/clients/{c['id']}/payments", json={"amount": "1800000", "currency": "UZS"})
    row = [x for x in api.get("/api/clients").json() if x["id"] == c["id"]][0]
    assert row["total_usd"] == "0.00"
    # сделать постоянным — история остаётся
    r = api.patch(f"/api/clients/{c['id']}", json={"kind": "regular"})
    assert r.json()["kind"] == "regular"
    assert any(e["kind"] == "client_kind" for e in api.get(f"/api/clients/{c['id']}").json()["history"])


def test_one_time_validation_creates_nothing(api, setup):
    before = len(api.get("/api/clients").json())
    bad = api.post("/api/clients/one-time", json={"name": "X", "item": "Аккумулятор", "price": "100", "paid": "150"})
    assert bad.status_code == 400 and "больше" in bad.json()["detail"]
    assert api.post("/api/clients/one-time", json={"name": "X", "item": "", "price": "100"}).status_code == 400
    assert api.post("/api/clients/one-time", json={"name": "X", "item": "A", "qty": "1.5", "price": "100"}).status_code == 400
    assert len(api.get("/api/clients").json()) == before
