"""Клиент-поставщик: владелец покупает у клиента товар и отдаёт ему деньги.
Баланс в обе стороны: плюс — клиент должен владельцу, минус — владелец должен клиенту."""

from decimal import Decimal

from hissobot.models import Product
from hissobot.services import ledger, payouts, reports, stock, transfers
from hissobot.services.holdings import client_holdings

from .test_full_cycle import tg  # noqa: F401 — фикстура бота

D = Decimal


def bal(db, cid):
    db.expire_all()
    return ledger.balance(db, cid)["USD"]


def stock_of(db, pid):
    db.expire_all()
    return D(db.get(Product, pid).stock_qty)


def test_purchase_from_client_nets_against_debt(db, setup):
    a, cup = setup["a"], setup["cup"]
    t = transfers.create_transfer(db, a, [{"product_id": cup, "qty": "10"}])  # клиент должен 100
    transfers.client_decide(db, t.id, a, True)
    assert bal(db, a) == D("100.00")

    # владелец покупает у клиента 30 чашек по 8$ = 240$
    p = transfers.create_transfer(db, a, [{"product_id": cup, "qty": "30", "price": "8"}], "Купил партию",
                                  direction="in")
    assert bal(db, a) == D("100.00") and stock_of(db, cup) == D("90")  # до подтверждения ничего не меняется
    assert stock.reserved_map(db, [cup]).get(cup, 0) == 0  # покупка не резервирует склад
    transfers.client_decide(db, p.id, a, True)
    assert bal(db, a) == D("-140.00")  # теперь владелец должен клиенту 140
    assert stock_of(db, cup) == D("120")
    # купленный товар не считается «на руках» у клиента
    assert sum(h.on_hand for h in client_holdings(db, a)) == D("10")

    # повторное подтверждение ничего не дублирует
    assert transfers.client_decide(db, p.id, a, True).changed is False
    assert bal(db, a) == D("-140.00") and stock_of(db, cup) == D("120")

    # владелец отдаёт деньги — после подтверждения клиентом долг владельца уменьшается
    po = payouts.create(db, a, "100", "USD", "Наличными")
    assert bal(db, a) == D("-140.00")
    assert [x.id for x in reports.pending(db, a)["payouts"]] == [po.id]
    payouts.client_decide(db, po.id, a, True, "Получил")
    assert bal(db, a) == D("-40.00")
    assert payouts.client_decide(db, po.id, a, True).changed is False
    assert bal(db, a) == D("-40.00")

    # отклонённая выдача денег не меняет баланс
    po2 = payouts.create(db, a, "40", "USD")
    payouts.client_decide(db, po2.id, a, False, "Не получал")
    assert bal(db, a) == D("-40.00")

    hist = reports.history(db, a)
    comments = [e.comment for e in hist]
    assert "Купил партию" in comments and "Получил" in comments and "Наличными" in comments


def test_other_client_cannot_confirm_purchase_or_payout(db, setup):
    import pytest

    from hissobot.errors import Forbidden

    p = transfers.create_transfer(db, setup["a"], [{"product_id": setup["cup"], "qty": "1"}], direction="in")
    po = payouts.create(db, setup["a"], "5", "USD")
    with pytest.raises(Forbidden):
        transfers.client_decide(db, p.id, setup["b"], True)
    with pytest.raises(Forbidden):
        payouts.client_decide(db, po.id, setup["b"], True)
    assert payouts.cancel(db, po.id).changed is True
    assert bal(db, setup["a"]) == D("0.00")


async def test_supplier_flow_in_bot_and_api(api, db, setup, tg, notifier):  # noqa: F811
    session, user = tg
    from .conftest import CLIENT_TG

    a, cup = setup["a"], setup["cup"]
    r = api.post("/api/transfers", json={"client_id": a, "direction": "in",
                                         "items": [{"product_id": cup, "qty": "5", "price": "7"}]})
    assert r.status_code == 200 and r.json()["direction"] == "in"
    tid = r.json()["id"]
    assert ("transfer_created", tid) in notifier.events

    client = user(CLIENT_TG)
    await client.say("🕓 Мои заявки")
    assert "Владелец покупает у вас товар" in "\n".join(session.texts(CLIENT_TG))
    assert f"t:ok:{tid}" in session.buttons()
    await client.press(f"t:ok:{tid}")
    assert "отдали товар" in session.texts(CLIENT_TG)[-1]
    assert bal(db, a) == D("-35.00")

    r = api.post(f"/api/clients/{a}/payouts", json={"amount": "35", "currency": "USD", "comment": "Расчёт"})
    assert r.status_code == 200
    pid = r.json()["id"]
    assert ("payout_created", pid) in notifier.events
    await client.press(f"o:ok:{pid}")
    assert ("payout_decided", pid) in notifier.events
    assert bal(db, a) == D("0.00")
    await client.say("Всё верно")  # комментарий клиента к решению
    db.expire_all()
    assert payouts.get(db, pid).client_comment == "Всё верно"

    card = api.get(f"/api/clients/{a}").json()
    assert card["balance"]["USD"] == "0.00"
    assert any(e["comment"] == "Всё верно" for e in card["history"])
    assert api.get(f"/api/payouts?client_id={a}").json()[0]["status"] == "confirmed"


def test_manual_purchase_items_are_remembered_per_client(api, db, setup):
    a, b = setup["a"], setup["b"]
    item = {"name": "Ваза", "unit": "шт", "qty": "3", "price": "4", "currency": "USD"}
    t1 = api.post("/api/transfers", json={"client_id": a, "direction": "in", "items": [item]}).json()
    transfers.client_decide(db, t1["id"], a, True)
    api.post("/api/transfers", json={"client_id": a, "direction": "in", "items": [{**item, "price": "4.5"}]})
    got = api.get(f"/api/clients/{a}/items?direction=in").json()
    assert [(x["name"], x["price"], x["currency"]) for x in got] == [("Ваза", "4.50", "USD")]  # последняя цена
    assert api.get(f"/api/clients/{b}/items?direction=in").json() == []  # другому клиенту не видно
    assert all(p["name"] != "Ваза" for p in api.get("/api/products").json())  # в каталог не попадает


def test_purchase_in_uzs_goes_to_uzs_as_our_debt(db, setup):
    from decimal import Decimal as D
    from hissobot.services import ledger, transfers
    a = setup["a"]
    t = transfers.create_transfer(db, a, [
        {"name": "Akkum 70a", "qty": "3", "price": "400000", "currency": "UZS"},
        {"name": "Akkum 80a", "qty": "2", "price": "500000", "currency": "UZS"},
        {"name": "Akkum 100a", "qty": "3", "price": "600000", "currency": "UZS"}], direction="in")
    assert ledger.balance(db, a)["UZS"] == D("0") and ledger.balance(db, a)["USD"] == D("0")  # до подтверждения
    transfers.client_decide(db, t.id, a, True)
    bal = ledger.balance(db, a)
    assert bal["UZS"] == D("-4000000") and bal["USD"] == D("0")



async def test_client_gives_goods_and_money_in_bot(api, db, setup, tg, notifier):  # noqa: F811
    """Клиент: «📤 Отдал» → товар (название, штуки, валюта, цена) или деньги → подтверждает владелец."""
    session, user = tg
    from .conftest import CLIENT_TG, OWNER_TG

    a = setup["a"]
    client = user(CLIENT_TG)
    await client.say("/start")
    await client.say("📤 Отдал")
    await client.press("give:goods")
    await client.say("Akkum 70a")
    await client.say("2,5")  # дробное нельзя
    assert "целое" in session.texts(CLIENT_TG)[-1]
    await client.say("3")
    await client.press("gc:UZS")
    await client.say("400 000")
    await client.press("g:more")
    await client.say("Akkum 80a")
    await client.say("2")
    await client.press("gc:UZS")
    await client.say("500000")
    assert "Akkum 80a" in session.texts(CLIENT_TG)[-1]
    await client.press("g:send")
    await client.say("привёз сегодня")
    assert "Отправлено владельцу" in session.texts(CLIENT_TG)[-1]

    t = transfers.list_transfers(db, a, "pending")[0]
    assert t.created_by == "client" and t.direction == "in" and t.awaiting == "owner"
    assert ("client_gave_goods", t.id) in notifier.events
    assert sum(i.line_total for i in t.items) == D("2200000")
    db.expire_all()
    assert ledger.balance(db, a)["UZS"] == D("0")  # до подтверждения баланс не меняется

    owner = user(OWNER_TG)
    await owner.press(f"ot:ok:{t.id}")
    db.expire_all()
    assert transfers.get_transfer(db, t.id).status == "confirmed"
    assert ledger.balance(db, a)["UZS"] == D("-2200000")
    assert ("transfer_owner_decided", t.id) in notifier.events

    # деньги: та же кнопка, ветка «Деньги»
    await client.say("📤 Отдал")
    await client.press("give:money")
    await client.press("pc:USD")
    await client.say("50")
    await client.press("skip")
    assert "50" in session.texts(CLIENT_TG)[-1]


async def test_client_reports_received_goods_and_money(api, db, setup, tg, notifier):  # noqa: F811
    """Клиент: «📥 Получил» → товар или деньги → подтверждает владелец → долг клиента растёт."""
    session, user = tg
    from .conftest import CLIENT_TG, OWNER_TG

    a = setup["a"]
    client, owner = user(CLIENT_TG), user(OWNER_TG)
    await client.say("📥 Получил")
    await client.press("take:goods")
    await client.say("Gel 100a")
    await client.say("2")
    await client.press("gc:USD")
    await client.say("115")
    assert "Вы получили" in session.texts(CLIENT_TG)[-1]
    await client.press("g:send")
    await client.press("skip")
    assert "передача №" in session.texts(CLIENT_TG)[-1]
    t = transfers.list_transfers(db, a, "pending")[0]
    assert t.direction == "out" and t.created_by == "client" and t.awaiting == "owner"
    await owner.press(f"ot:ok:{t.id}")
    db.expire_all()
    assert ledger.balance(db, a)["USD"] == D("230.00")

    await client.say("📥 Получил")
    await client.press("take:money")
    await client.press("tc:UZS")
    await client.say("300 000")
    await client.say("на карту")
    assert "получили" in session.texts(CLIENT_TG)[-1]
    po = payouts.list_payouts(db, a, "pending")[0]
    assert po.created_by == "client"
    assert ("client_took_money", po.id) in notifier.events
    # клиент сам себе подтвердить не может, владелец в «Заявках» видит её
    await client.press(f"o:ok:{po.id}")
    db.expire_all()
    assert payouts.get(db, po.id).status == "pending"
    await owner.say("🔔 Заявки")
    assert f"po:ok:{po.id}" in session.buttons()
    r = api.get("/api/requests").json()
    assert any(x["type"] == "payout" and x["id"] == po.id for x in r)
    assert api.get("/api/dashboard").json()["wait_owner"] >= 1
    await owner.press(f"po:ok:{po.id}")
    db.expire_all()
    assert ledger.balance(db, a)["UZS"] == D("300000")
    assert ("payout_owner_decided", po.id) in notifier.events
