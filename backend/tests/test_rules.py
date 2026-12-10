"""Тесты из ТЗ: правила склада, баланса, возвратов, доступа и комментариев."""

from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from hissobot.errors import DomainError, Forbidden
from hissobot.models import HistoryEvent, LedgerEntry, Product, StockMovement
from hissobot.services import catalog, clients, ledger, payments, reports, returns, stock, transfers
from hissobot.services.holdings import client_holdings

D = Decimal


def bal(db, cid):
    db.expire_all()
    return ledger.balance(db, cid)


def stock_of(db, pid):
    db.expire_all()
    return D(db.get(Product, pid).stock_qty)


def give(db, s, qty="5", comment=None, confirm=True, client="a"):
    t = transfers.create_transfer(db, s[client], [{"product_id": s["cup"], "qty": qty}], comment)
    if confirm:
        transfers.client_decide(db, t.id, s[client], True)
    return t


# 1. Заявка не меняет баланс до подтверждения
def test_requests_do_not_change_balance_until_confirmed(db, setup):
    s = setup
    t = give(db, s, "5", confirm=False)
    assert bal(db, s["a"]) == {"USD": D("0"), "UZS": D("0")}
    assert stock_of(db, s["cup"]) == D("100")  # только резерв
    cup_row = next(r for r in stock.stock_rows(db) if r["product"].id == s["cup"])
    assert (cup_row["reserved"], cup_row["available"]) == (D("5"), D("95"))

    transfers.client_decide(db, t.id, s["a"], True)
    assert bal(db, s["a"])["USD"] == D("50.00")
    assert stock_of(db, s["cup"]) == D("95")

    payments.create_request(db, s["a"], "20", "USD", "перевёл на карту")
    returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "1"}])
    assert bal(db, s["a"])["USD"] == D("50.00")
    assert stock_of(db, s["cup"]) == D("95")
    assert client_holdings(db, s["a"])[0].on_hand == D("5")


def test_rejected_requests_change_nothing(db, setup):
    s = setup
    t = give(db, s, "5", confirm=False)
    transfers.client_decide(db, t.id, s["a"], False, "не заказывал")
    assert bal(db, s["a"])["USD"] == 0 and stock_of(db, s["cup"]) == D("100")
    give(db, s, "2")
    p = payments.create_request(db, s["a"], "20", "USD")
    payments.owner_decide(db, p.id, False, "деньги не пришли")
    r = returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "1"}])
    returns.owner_decide(db, r.id, False, "товар повреждён")
    assert bal(db, s["a"])["USD"] == D("20.00")
    assert stock_of(db, s["cup"]) == D("98")


# 2. Повторное подтверждение не дублирует запись
def test_repeated_confirmation_does_not_duplicate(db, setup):
    s = setup
    t = give(db, s, "5", confirm=False)
    assert transfers.client_decide(db, t.id, s["a"], True).changed is True
    assert transfers.client_decide(db, t.id, s["a"], True).changed is False
    assert transfers.client_decide(db, t.id, s["a"], False).changed is False  # и передумать нельзя

    p = payments.create_request(db, s["a"], "30", "USD")
    assert payments.owner_decide(db, p.id, True).changed is True
    assert payments.owner_decide(db, p.id, True).changed is False
    assert payments.owner_decide(db, p.id, False).changed is False

    r = returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "2"}])
    assert returns.owner_decide(db, r.id, True).changed is True
    assert returns.owner_decide(db, r.id, True).changed is False

    assert bal(db, s["a"])["USD"] == D("0.00")  # 50 − 30 − 2×10
    assert stock_of(db, s["cup"]) == D("97")
    assert db.scalar(select(func.count()).select_from(LedgerEntry)) == 3
    assert stock.journal_sum(db, s["cup"]) == stock_of(db, s["cup"])


def test_unique_source_key_is_last_line_of_defence(db, setup):
    s = setup
    t = give(db, s, "1")
    ledger.post(db, s["a"], "USD", D("10"), "transfer", f"transfer:{t.id}:USD")
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_repeated_confirmation_via_api(api, db, setup):
    s = setup
    t = give(db, s, "4")
    p = payments.create_request(db, s["a"], "10", "USD")
    r1 = api.post(f"/api/payments/{p.id}/decision", json={"approve": True, "comment": "ок"})
    r2 = api.post(f"/api/payments/{p.id}/decision", json={"approve": True, "comment": "ок"})
    assert r1.json()["changed"] is True and r2.json()["changed"] is False
    assert r2.json()["message"] == "Заявка уже обработана"
    assert bal(db, s["a"])["USD"] == D("30.00")
    assert t.id


# 3. Частичный возврат по исходной цене даже после изменения цены в каталоге
def test_partial_return_uses_original_price(db, setup):
    s = setup
    give(db, s, "5")  # 5 × $10
    catalog.save_product(db, {"price": "14.00"}, s["cup"])  # цена в каталоге выросла
    t2 = give(db, s, "1")  # 1 × $14
    assert bal(db, s["a"])["USD"] == D("64.00")
    assert t2.items[0].unit_price == D("14.00")

    catalog.save_product(db, {"price": "99.99"}, s["cup"])
    r = returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "2"}])  # берутся самые ранние: по $10
    assert [i.unit_price for i in r.items] == [D("10.00")]
    returns.owner_decide(db, r.id, True)
    assert bal(db, s["a"])["USD"] == D("44.00")  # 64 − 2×10

    # явный выбор строки по $14
    r2 = returns.create_request(db, s["a"], [{"transfer_item_id": t2.items[0].id, "qty": "0.5"}])
    returns.owner_decide(db, r2.id, True)
    assert bal(db, s["a"])["USD"] == D("37.00")  # 44 − 0.5×14
    assert stock_of(db, s["cup"]) == D("96.5")


def test_return_spanning_two_price_lines(db, setup):
    s = setup
    give(db, s, "2")
    catalog.save_product(db, {"price": "12.00"}, s["cup"])
    give(db, s, "2")
    r = returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "3"}])
    assert sorted((i.qty, i.unit_price) for i in r.items) == [(D("1"), D("12.00")), (D("2"), D("10.00"))]
    returns.owner_decide(db, r.id, True)
    assert bal(db, s["a"])["USD"] == D("12.00")  # 20+24 − (20+12)


# 4. Нельзя вернуть больше полученного
def test_cannot_return_more_than_received(db, setup):
    s = setup
    t = give(db, s, "3")
    with pytest.raises(DomainError, match="не больше 3"):
        returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "4"}])
    with pytest.raises(DomainError):
        returns.create_request(db, s["a"], [{"transfer_item_id": t.items[0].id, "qty": "3.001"}])
    returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "2"}])  # ждёт решения
    with pytest.raises(DomainError, match="не больше 1"):  # вместе с поданной заявкой — больше 3
        returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "2"}])
    # то, что не подтверждено, вернуть нельзя
    give(db, s, "5", confirm=False)
    with pytest.raises(DomainError):
        returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "2"}])
    # и нельзя вернуть товар, который брал другой клиент
    with pytest.raises(DomainError):
        returns.create_request(db, s["b"], [{"transfer_item_id": t.items[0].id, "qty": "1"}])


def test_cannot_transfer_more_than_available(db, setup):
    s = setup
    give(db, s, "60", confirm=False)
    with pytest.raises(DomainError, match="можно передать только 40"):
        give(db, s, "41", confirm=False, client="b")
    with pytest.raises(DomainError):
        stock.adjust(db, s["cup"], "-50", "пересчёт")  # 60 зарезервировано
    assert stock_of(db, s["cup"]) == D("100")


# 5. Клиент не видит чужие данные
def test_client_cannot_touch_other_clients_data(db, setup):
    s = setup
    t = give(db, s, "2", confirm=False, client="a")
    with pytest.raises(Forbidden):
        transfers.client_decide(db, t.id, s["b"], True)
    p = payments.create_request(db, s["a"], "5", "USD")
    with pytest.raises(Forbidden):
        payments.client_cancel(db, p.id, s["b"])
    with pytest.raises(DomainError):
        payments.get(db, p.id, client_id=s["b"])
    with pytest.raises(DomainError):
        transfers.get_transfer(db, t.id, client_id=s["b"])

    rep_b = reports.client_report(db, s["b"])
    assert rep_b["balance"] == {"USD": 0, "UZS": 0}
    assert rep_b["holdings"] == [] and rep_b["pending"]["payments"] == [] and rep_b["pending"]["transfers"] == []
    assert all(e.client_id == s["b"] for e in rep_b["history"])


def test_invite_is_single_use_and_bound_to_first_telegram(db, setup, owner):
    c = clients.create_client(db, "Новый")
    inv = clients.create_invite(db, c.id)
    clients.redeem_invite(db, inv.token, 3001)
    clients.redeem_invite(db, inv.token, 3001)  # повторно тем же человеком — можно
    with pytest.raises(DomainError, match="уже использована"):
        clients.redeem_invite(db, inv.token, 3002)
    with pytest.raises(DomainError, match="уже подключён"):
        clients.create_invite(db, c.id)
    c2 = clients.create_client(db, "Ещё один")
    with pytest.raises(DomainError, match="другому клиенту"):
        clients.redeem_invite(db, clients.create_invite(db, c2.id).token, 3001)
    with pytest.raises(DomainError, match="владельца"):
        clients.redeem_invite(db, clients.create_invite(db, c2.id).token, owner.telegram_id)
    old = clients.create_invite(db, c2.id)
    new = clients.create_invite(db, c2.id)
    with pytest.raises(DomainError, match="недействительна"):
        clients.redeem_invite(db, old.token, 3005)
    assert clients.redeem_invite(db, new.token, 3005).id == c2.id


def test_api_requires_owner_token(api, setup):
    anon = api.__class__(api.app)
    assert anon.get("/api/clients").status_code == 401
    assert anon.get(f"/api/clients/{setup['a']}").status_code == 401
    bad = api.__class__(api.app, headers={"Authorization": "Bearer nope"})
    assert bad.get("/api/stock").status_code == 401


# 6. Оба комментария сохраняются в истории
def test_both_comments_saved_in_history(db, setup):
    s = setup
    t = give(db, s, "2", comment="Отдал на рынке", confirm=False)
    transfers.client_decide(db, t.id, s["a"], True, "Получил, спасибо")
    p = payments.create_request(db, s["a"], "15", "USD", "Перевёл через Click")
    payments.owner_decide(db, p.id, True, "Пришло")
    r = returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "1"}], "Одна треснула")
    returns.owner_decide(db, r.id, False, "Трещины нет, это рисунок")

    db.expire_all()
    p = payments.get(db, p.id)
    assert (p.client_comment, p.owner_comment) == ("Перевёл через Click", "Пришло")
    t = transfers.get_transfer(db, t.id)
    assert (t.owner_comment, t.client_comment) == ("Отдал на рынке", "Получил, спасибо")
    r = returns.get(db, r.id)
    assert (r.client_comment, r.owner_comment) == ("Одна треснула", "Трещины нет, это рисунок")

    comments = [e.comment for e in reports.history(db, s["a"]) if e.comment]
    for c in ("Отдал на рынке", "Получил, спасибо", "Перевёл через Click", "Пришло",
              "Одна треснула", "Трещины нет, это рисунок"):
        assert c in comments
    by_ref = {(e.ref_type, e.actor, e.comment) for e in db.scalars(select(HistoryEvent)).all()}
    assert ("payment", "client", "Перевёл через Click") in by_ref
    assert ("payment", "owner", "Пришло") in by_ref


# дополнительные правила
def test_overpayment_becomes_prepaid_and_covers_next_transfer(db, setup):
    s = setup
    give(db, s, "2")  # $20
    p = payments.create_request(db, s["a"], "50", "USD")
    payments.owner_decide(db, p.id, True)
    assert bal(db, s["a"])["USD"] == D("-30.00")
    give(db, s, "3")  # $30
    assert bal(db, s["a"])["USD"] == D("0.00")


def test_currencies_are_separate(db, setup):
    s = setup
    t = transfers.create_transfer(db, s["a"], [{"product_id": s["cup"], "qty": "1"},
                                                {"product_id": s["pan"], "qty": "2"}])
    transfers.client_decide(db, t.id, s["a"], True)
    assert bal(db, s["a"]) == {"USD": D("10.00"), "UZS": D("300000.00")}
    payments.owner_record(db, s["a"], "100000", "UZS", "наличные")
    assert bal(db, s["a"]) == {"USD": D("10.00"), "UZS": D("200000.00")}


def test_money_is_exact(db, setup):
    s = setup
    catalog.save_product(db, {"price": "0.10"}, s["cup"])
    give(db, s, "3")
    assert bal(db, s["a"])["USD"] == D("0.30")  # с float было бы 0.30000000000000004
    with pytest.raises(DomainError):
        payments.create_request(db, s["a"], "-1", "USD")
    with pytest.raises(DomainError):
        payments.create_request(db, s["a"], "10", "EUR")


def test_stock_cache_matches_journal(db, setup):
    s = setup
    give(db, s, "7")
    r = returns.create_request(db, s["a"], [{"product_id": s["cup"], "qty": "3"}])
    returns.owner_decide(db, r.id, True)
    stock.adjust(db, s["cup"], "-1", "разбилась")
    db.expire_all()
    assert stock.journal_sum(db, s["cup"]) == stock_of(db, s["cup"]) == D("95")
    kinds = [m.kind for m in db.scalars(select(StockMovement).where(StockMovement.product_id == s["cup"])
                                        .order_by(StockMovement.id))]
    assert kinds == ["restock", "transfer", "return", "adjustment"]


def test_catalog_api_with_photo(api, setup):
    s = setup
    png = (b"\x89PNG\r\n\x1a\n" + b"0" * 100)
    r = api.post(f"/api/products/{s['cup']}/photo", files={"file": ("cup.png", png, "image/png")})
    assert r.status_code == 200 and r.json()["photo_url"].startswith("/media/p")
    assert api.get(r.json()["photo_url"]).content == png
    bad = api.post(f"/api/products/{s['cup']}/photo", files={"file": ("x.txt", b"hi", "text/plain")})
    assert bad.status_code == 400 and "JPG" in bad.json()["detail"]
    p = api.patch(f"/api/products/{s['cup']}", json={"price": "11.5", "cost_price": "6"}).json()
    assert (p["price"], p["cost_price"], p["stock"]) == ("11.50", "6.00", "100.000")
    assert api.post("/api/products", json={"name": "", "price": "1"}).status_code == 400


def test_client_price_is_remembered_and_free_text_items(api, db, setup):
    a, b, cup = setup["a"], setup["b"], setup["cup"]
    # договорная цена 8$ вместо 10$ запоминается для клиента «a»
    t1 = transfers.create_transfer(db, a, [{"product_id": cup, "qty": "1", "price": "8"}])
    assert t1.items[0].unit_price == D("8.00")
    assert api.get(f"/api/clients/{a}/prices").json() == {str(cup): "8.00"}
    t2 = transfers.create_transfer(db, a, [{"product_id": cup, "qty": "1"}])  # цену не указали — договорная
    assert t2.items[0].unit_price == D("8.00")
    t3 = transfers.create_transfer(db, b, [{"product_id": cup, "qty": "1"}])  # у другого клиента — стандартная
    assert t3.items[0].unit_price == D("10.00")
    transfers.create_transfer(db, a, [{"product_id": cup, "qty": "1", "price": "10"}])  # вернули стандартную
    assert api.get(f"/api/clients/{a}/prices").json() == {}

    # товар не из каталога: склад не меняется, долг и «на руках» — как обычно
    before = stock_of(db, cup)
    r = api.post("/api/transfers", json={"client_id": a, "comment": "под заказ", "items": [
        {"name": "Ваза синяя", "unit": "шт", "qty": "2", "price": "12.5", "currency": "USD"}]})
    assert r.status_code == 200, r.text
    item = r.json()["items"][0]
    assert item["product_id"] is None and item["product"] == "Ваза синяя" and item["line_total"] == "25.00"
    transfers.client_decide(db, r.json()["id"], a, True)
    assert bal(db, a)["USD"] == D("25.00") and stock_of(db, cup) == before
    h = [x for x in client_holdings(db, a) if x.product_name == "Ваза синяя"][0]
    rr = returns.create_request(db, a, [{"transfer_item_id": h.transfer_item_id, "qty": "1"}])
    returns.owner_decide(db, rr.id, True)
    assert bal(db, a)["USD"] == D("12.50")

    bad = api.post("/api/transfers", json={"client_id": a, "items": [{"name": "Без цены", "qty": "1"}]})
    assert bad.status_code == 400 and "цену" in bad.json()["detail"]
