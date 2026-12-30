"""Мини-приложение в Telegram для клиентов: вход по подписи Telegram, только свои данные."""
import hashlib
import hmac
import io
import json
import time
from urllib.parse import urlencode

import pytest
from PIL import Image

from hissobot.config import settings
from tests.conftest import CLIENT_TG, OTHER_TG

TOKEN = "123456:TEST-token"


def init_data(tg_id: int, token: str = TOKEN, age: int = 0) -> str:
    pairs = {"auth_date": str(int(time.time()) - age), "query_id": "AAH",
             "user": json.dumps({"id": tg_id, "first_name": "A"}, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)


@pytest.fixture
def tma(api, monkeypatch):
    monkeypatch.setattr(settings, "bot_token", TOKEN)

    def call(method, path, tg=CLIENT_TG, **kw):
        h = {"X-Telegram-Init-Data": init_data(tg), "Authorization": ""}
        return api.request(method, "/api/tma" + path, headers=h, **kw)
    return call


def test_page_served(api):
    r = api.get("/tma/")
    assert r.status_code == 200 and "telegram-web-app.js" in r.text


def test_auth(api, tma, setup, monkeypatch):
    assert tma("GET", "/me").status_code == 200
    bad = api.get("/api/tma/me", headers={"X-Telegram-Init-Data": init_data(CLIENT_TG, token="1:other")})
    assert bad.status_code == 401
    old = api.get("/api/tma/me", headers={"X-Telegram-Init-Data": init_data(CLIENT_TG, age=8 * 24 * 3600)})
    assert old.status_code == 401
    assert api.get("/api/tma/me", headers={"X-Telegram-Init-Data": ""}).status_code == 401
    assert tma("GET", "/me", tg=9999).status_code == 403  # не подключён


def test_client_flow(api, tma, setup, notifier, db):
    a = setup["a"]
    # владелец передал товар — у клиента сразу в истории и в долге
    t = api.post("/api/transfers", json={"client_id": a, "items": [{"product_id": setup["cup"], "qty": "3"}]}).json()
    me = tma("GET", "/me").json()
    op = me["operations"][0]
    assert op["ref_type"] == "transfer" and op["title"] == "Вы получили товар" and op["down"] is False
    assert op["items"] == ["Чашка × 3"] and op["waits"] is None
    assert me["balance"]["USD"] == "30.00" and me["total_usd"] is None
    # подтверждать уже нечего, чужой клиент — тем более
    assert tma("POST", f"/confirm/transfer/{t['id']}").status_code >= 400
    assert tma("POST", f"/confirm/transfer/{t['id']}", tg=OTHER_TG).status_code >= 400

    # «Отдал деньги» с чеком и комментарием
    r = tma("POST", "/money", json={"kind": "give", "amount": "20", "currency": "USD", "comment": "naqd"}).json()
    assert ("payment_created", r["ref_id"]) in notifier.events
    b = io.BytesIO(); Image.new("RGB", (900, 600), "white").save(b, "JPEG")
    up = tma("POST", f"/receipt/payment/{r['ref_id']}", files={"file": ("c.jpg", b.getvalue(), "image/jpeg")})
    assert up.status_code == 200
    assert ("client_receipt_added", f"payment:{r['ref_id']}") in notifier.events
    assert tma("GET", f"/receipt/payment/{r['ref_id']}").status_code == 200
    assert tma("GET", f"/receipt/payment/{r['ref_id']}", tg=OTHER_TG).status_code == 404
    pay = tma("GET", "/me").json()["operations"][0]
    assert pay["waits"] == "shop" and pay["has_receipt"] and pay["comments"] == [{"who": "me", "text": "naqd"}]

    # комментарий, «Получил деньги», «Отдал товар», язык
    assert tma("POST", f"/comment/payment/{r['ref_id']}", json={"text": "kartaga"}).status_code == 200
    assert tma("POST", "/money", json={"kind": "take", "amount": "5", "currency": "UZS"}).status_code == 200
    g = tma("POST", "/goods", json={"kind": "give", "items": [{"name": "Akkumulyator", "qty": "2", "price": "40", "currency": "USD"}]})
    assert g.status_code == 200 and ("client_gave_goods", g.json()["ref_id"]) in notifier.events
    assert tma("POST", "/lang", json={"lang": "uz"}).status_code == 200
    me = tma("GET", "/me").json()
    assert me["client"]["lang"] == "uz"
    assert [c["text"] for c in me["operations"][2]["comments"]] == ["naqd", "kartaga"]
    # другой клиент ничего этого не видит
    assert tma("GET", "/me", tg=OTHER_TG).json()["operations"] == []


def test_owner_pin_login(api, tma, setup, db):
    from tests.conftest import OWNER_TG
    who = tma("GET", "/whoami", tg=OWNER_TG).json()
    assert who["role"] == "owner" and who["has_pin"] is False
    assert tma("GET", "/whoami").json()["role"] == "client"
    assert tma("GET", "/whoami", tg=9999).json()["role"] is None
    # клиент не может войти как владелец
    assert tma("POST", "/owner/login", json={"pin": "1234"}).status_code == 403
    assert tma("POST", "/owner/login", tg=OWNER_TG, json={"pin": "12a4"}).status_code == 400
    # первый вход задаёт PIN
    tok = tma("POST", "/owner/login", tg=OWNER_TG, json={"pin": "1234"}).json()["token"]
    dash = api.get("/api/dashboard", headers={"Authorization": f"Bearer {tok}"})
    assert dash.status_code == 200
    assert api.get("/api/today", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    assert tma("GET", "/whoami", tg=OWNER_TG).json()["has_pin"] is True
    # неверный PIN: 5 ошибок — блокировка, даже верный PIN не пускает
    for left in (4, 3, 2, 1):
        r = tma("POST", "/owner/login", tg=OWNER_TG, json={"pin": "0000"})
        assert r.status_code == 401 and str(left) in r.json()["detail"]
    assert tma("POST", "/owner/login", tg=OWNER_TG, json={"pin": "0000"}).status_code == 429
    assert tma("POST", "/owner/login", tg=OWNER_TG, json={"pin": "1234"}).status_code == 429
    from hissobot.services import auth
    auth.reset_pin(db, OWNER_TG)
    assert tma("POST", "/owner/login", tg=OWNER_TG, json={"pin": "5678"}).status_code == 200
