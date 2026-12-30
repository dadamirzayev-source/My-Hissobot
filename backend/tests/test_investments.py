"""Инвестиции: проекты, вложил / получил (возврат или прибыль), итоги в $ и в копии."""
from datetime import date

from hissobot.models import ExchangeRate


def test_investment_flow(api, db, owner):
    db.add(ExchangeRate(on_date=date(2026, 12, 30), usd_uzs="12000", source="cbu"))
    db.commit()
    p = api.post("/api/investments", json={"name": "Магазин на рынке", "partner": "Фаррух", "share_pct": "40",
                                           "started_on": "2026-03-15", "note": "аренда"}).json()
    iid = p["id"]
    assert p["status"] == "active" and p["share_pct"] == "40.00"
    api.post(f"/api/investments/{iid}/entries", json={"kind": "in", "amount": "3000", "currency": "USD", "on_date": "2026-03-15"})
    api.post(f"/api/investments/{iid}/entries", json={"kind": "in", "amount": "24000000", "currency": "UZS", "on_date": "2026-04-02"})
    api.post(f"/api/investments/{iid}/entries", json={"kind": "return", "amount": "1200", "currency": "USD"})
    r = api.post(f"/api/investments/{iid}/entries", json={"kind": "profit", "amount": "300", "currency": "USD", "comment": "за декабрь"})
    d = r.json()
    t = d["totals"]
    assert t["invested_usd"] == "5000.00" and t["returned_usd"] == "1200.00" and t["profit_usd"] == "300.00"
    assert t["left_usd"] == "3800.00" and len(d["entries"]) == 4
    lst = api.get("/api/investments").json()
    assert lst["totals"]["left_usd"] == "3800.00" and lst["totals"]["active_count"] == 1
    assert api.get("/api/dashboard").json()["investments"]["left_usd"] == "3800.00"
    # ошибочную запись можно удалить
    eid = [e for e in d["entries"] if e["kind"] == "profit"][0]["id"]
    assert api.delete(f"/api/investments/{iid}/entries/{eid}").json()["totals"]["profit_usd"] == "0.00"
    # завершённый проект не считается в «ещё в проектах»
    api.patch(f"/api/investments/{iid}", json={"status": "done"})
    assert api.get("/api/investments").json()["totals"]["left_usd"] == "0.00"


def test_investment_validation(api, owner):
    assert api.post("/api/investments", json={"name": ""}).status_code == 400
    iid = api.post("/api/investments", json={"name": "X"}).json()["id"]
    assert api.post(f"/api/investments/{iid}/entries", json={"kind": "in", "amount": "-5"}).status_code == 400
    assert api.post(f"/api/investments/{iid}/entries", json={"kind": "gift", "amount": "5"}).status_code == 400
    assert api.patch(f"/api/investments/{iid}", json={"share_pct": "150"}).status_code == 400
