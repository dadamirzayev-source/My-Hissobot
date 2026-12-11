"""Критерий готовности из ТЗ, целиком:
пригласить клиента → передать товар → клиент подтверждает в боте → частичная оплата →
частичный возврат → владелец подтверждает → оба видят одинаковые остатки, баланс и историю с комментариями.

Владелец работает через HTTP API (как приложение), клиент и владелец — через настоящие обработчики бота
(Telegram подменён записывающей сессией).
"""

import itertools
from datetime import datetime
from decimal import Decimal

D = Decimal

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import AnswerCallbackQuery, EditMessageReplyMarkup, EditMessageText, SendMessage
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from hissobot.bot.handlers import make_router
from hissobot.services import reports

from .conftest import OWNER_TG

CLIENT = 5005
_ids = itertools.count(1)


class FakeSession(BaseSession):
    """Вместо Telegram: запоминает все запросы бота."""

    def __init__(self):
        super().__init__()
        self.sent: list = []

    async def make_request(self, bot, method, timeout=None):
        self.sent.append(method)
        if isinstance(method, (SendMessage, EditMessageText)):
            chat_id = getattr(method, "chat_id", None) or 0
            return Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=chat_id, type="private"),
                           text=method.text)
        if isinstance(method, (AnswerCallbackQuery, EditMessageReplyMarkup)):
            return True
        return True

    async def close(self):
        pass

    async def stream_content(self, *a, **kw):  # pragma: no cover
        yield b""

    def texts(self, chat_id=None) -> list[str]:
        return [m.text for m in self.sent if isinstance(m, (SendMessage, EditMessageText))
                and (chat_id is None or m.chat_id == chat_id)]

    def buttons(self) -> list[str]:
        out = []
        for m in self.sent:
            markup = getattr(m, "reply_markup", None)
            for row in getattr(markup, "inline_keyboard", None) or []:
                out += [b.callback_data for b in row]
        return out


class TgUser:
    def __init__(self, dp, bot, tg_id):
        self.dp, self.bot, self.id = dp, bot, tg_id
        self.user = User(id=tg_id, is_bot=False, first_name=f"u{tg_id}")
        self.chat = Chat(id=tg_id, type="private")

    def _msg(self, text):
        return Message(message_id=next(_ids), date=datetime.now(), chat=self.chat, from_user=self.user, text=text)

    async def say(self, text):
        await self.dp.feed_update(self.bot, Update(update_id=next(_ids), message=self._msg(text)))

    async def press(self, data):
        cb = CallbackQuery(id=str(next(_ids)), from_user=self.user, chat_instance="x", data=data,
                           message=Message(message_id=next(_ids), date=datetime.now(), chat=self.chat,
                                           from_user=User(id=1, is_bot=True, first_name="bot"), text="..."))
        await self.dp.feed_update(self.bot, Update(update_id=next(_ids), callback_query=cb))


@pytest.fixture
def tg(notifier):
    session = FakeSession()
    bot = Bot("42:TEST", session=session)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(make_router(notifier))
    return session, (lambda tg_id: TgUser(dp, bot, tg_id))


async def test_full_cycle(api, db, tg, notifier):
    session, user = tg
    client_tg, owner_tg = user(CLIENT), user(OWNER_TG)

    # Владелец в приложении: каталог, склад, клиент, приглашение
    cat = api.post("/api/categories", json={"name": "Посуда"}).json()
    cup = api.post("/api/products", json={"name": "Чашка", "price": "10", "currency": "USD",
                                          "category_id": cat["id"]}).json()
    assert api.post("/api/stock/restock", json={"product_id": cup["id"], "qty": "50",
                                                "comment": "Партия из Китая"}).status_code == 200
    cl = api.post("/api/clients", json={"name": "Азиз", "phone": "+998900000000"}).json()
    inv = api.post(f"/api/clients/{cl['id']}/invite").json()

    # Клиент открывает ссылку-приглашение
    await client_tg.say(f"/start inv_{inv['token']}")
    assert "Tilni tanlang" in session.texts(CLIENT)[-1]  # первый вход — выбор языка
    await client_tg.press("lang:ru")
    assert "Вы подключены" in session.texts(CLIENT)[-1]
    assert api.get(f"/api/clients/{cl['id']}").json()["client"]["telegram_linked"] is True

    # Передача 5 шт; до подтверждения долг 0
    tr = api.post("/api/transfers", json={"client_id": cl["id"], "comment": "Отдал лично",
                                          "items": [{"product_id": cup["id"], "qty": "5"}]}).json()
    assert ("transfer_created", tr["id"]) in notifier.events
    assert api.get(f"/api/clients/{cl['id']}").json()["balance"]["USD"] == "0.00"

    # Клиент подтверждает в боте с комментарием
    await client_tg.press(f"t:ok:{tr['id']}")
    assert "Получение подтверждено" in session.texts(CLIENT)[-1]  # решение сразу, без ожидания комментария
    assert ("transfer_decided", tr["id"]) in notifier.events
    await client_tg.say("Получил 5 чашек")
    assert "Комментарий сохранён" in session.texts(CLIENT)[-1]
    assert ("comment_added", f"transfer:{tr['id']}") in notifier.events
    # повторное нажатие той же кнопки ничего не дублирует
    await client_tg.press(f"t:ok:{tr['id']}")
    assert "уже обработана" in session.texts(CLIENT)[-1]
    assert api.get(f"/api/clients/{cl['id']}").json()["balance"]["USD"] == "50.00"

    # Частичная оплата: клиент сообщает в боте, владелец подтверждает в приложении
    await client_tg.say("💵 Я оплатил")
    await client_tg.press("pc:USD")
    await client_tg.say("20")
    await client_tg.say("Перевёл на карту")
    pay = api.get("/api/requests").json()
    assert len(pay) == 1 and pay[0]["type"] == "payment" and pay[0]["client_comment"] == "Перевёл на карту"
    assert api.get(f"/api/clients/{cl['id']}").json()["balance"]["USD"] == "50.00"  # ещё не подтверждено
    res = api.post(f"/api/payments/{pay[0]['id']}/decision", json={"approve": True, "comment": "Деньги пришли"})
    assert res.json()["changed"] is True

    # Цена в каталоге меняется — возврат всё равно по исходной цене
    api.patch(f"/api/products/{cup['id']}", json={"price": "12.50"})

    # Частичный возврат: клиент в боте, владелец подтверждает в боте
    await client_tg.say("↩️ Вернуть товар")
    ti = next(b for b in session.buttons() if b.startswith("ri:"))
    await client_tg.press(ti)
    await client_tg.say("9")  # больше полученного — нельзя
    await client_tg.say("2")
    await client_tg.say("Две лишние")
    assert "Заявка на возврат" in session.texts(CLIENT)[-1]
    ret = [x for x in api.get("/api/requests").json() if x["type"] == "return"][0]
    assert ret["items"][0]["unit_price"] == "10.00"
    await owner_tg.press(f"r:ok:{ret['id']}")
    assert "Возврат принят" in session.texts(OWNER_TG)[-1]
    await owner_tg.say("Принял, всё целое")
    assert "Комментарий сохранён" in session.texts(OWNER_TG)[-1]

    # Итог: долг 50 − 20 − 2×10 = 10; на руках 3; склад 47
    card = api.get(f"/api/clients/{cl['id']}").json()
    assert card["balance"] == {"USD": "10.00", "UZS": "0.00"}
    assert [(h["on_hand"], h["unit_price"]) for h in card["holdings"]] == [("3.000", "10.00")]
    stock_row = next(p for p in api.get("/api/stock").json() if p["id"] == cup["id"])
    assert (stock_row["stock"], stock_row["at_clients"]) == ("47.000", "3.000")

    # Клиент в боте видит те же цифры
    await client_tg.say("💰 Баланс")
    text = session.texts(CLIENT)[-1]
    assert "долг $10,00" in text and "Чашка" not in text and "Ожидают подтверждения" in text  # товары на руках не показываем
    # и ту же историю с обоими комментариями
    await client_tg.say("📜 История")
    hist = session.texts(CLIENT)[-1]
    for c in ("Отдал лично", "Получил 5 чашек", "Перевёл на карту", "Деньги пришли", "Две лишние",
              "Принял, всё целое"):
        assert c in hist
        assert c in [e["comment"] for e in card["history"]]

    # Один источник: отчёт владельца и отчёт клиента — одна функция
    rep = reports.client_report(db, cl["id"])
    assert rep["balance"]["USD"] == Decimal("10.00")


async def test_owner_login_confirmed_in_bot(api, db, tg, notifier, owner):
    session, user = tg
    anon = api.__class__(api.app)
    assert anon.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    r = anon.post("/api/auth/login", json={"password": "secret", "device": "Pixel 8"}).json()
    assert r["status"] == "pending" and ("login_requested", r["request_id"]) in notifier.events
    assert anon.get(f"/api/auth/login/{r['request_id']}").json() == {"status": "pending", "token": None}

    await user(9999).press(f"lg:ok:{r['request_id']}")  # чужой не может разрешить
    assert anon.get(f"/api/auth/login/{r['request_id']}").json()["status"] == "pending"

    await user(OWNER_TG).press(f"lg:ok:{r['request_id']}")
    st = anon.get(f"/api/auth/login/{r['request_id']}").json()
    assert st["status"] == "approved" and st["token"]
    assert anon.get(f"/api/auth/login/{r['request_id']}").json()["token"] is None  # токен выдаётся один раз
    me = anon.get("/api/me", headers={"Authorization": f"Bearer {st['token']}"})
    assert me.status_code == 200 and me.json()["telegram_id"] == OWNER_TG


async def test_stranger_and_client_cannot_use_owner_buttons(api, db, tg, setup):
    session, user = tg
    from hissobot.services import payments

    p = payments.create_request(db, setup["a"], "5", "USD")
    stranger = user(7777)
    await stranger.say("/start")
    assert "ссылку-приглашение" in session.texts(7777)[-1]
    await user(2001).press(f"p:ok:{p.id}")  # клиент пытается сам подтвердить свою оплату
    db.expire_all()
    assert payments.get(db, p.id).status == "pending"
    await user(2002).say("💰 Баланс")  # другой клиент видит только своё
    assert "Бобур" in session.texts(2002)[-1] and "Азиз" not in session.texts(2002)[-1]


async def test_owner_reject_closes_request_without_comment(db, tg, setup, notifier):
    """Владелец нажал «Отклонить» и ничего больше не писал — заявка всё равно закрыта у обоих."""
    session, user = tg
    from hissobot.services import payments

    p = payments.create_request(db, setup["a"], "25", "USD", "оплатил")
    await user(1000).press(f"p:no:{p.id}")
    db.expire_all()
    assert payments.get(db, p.id).status == "rejected"
    assert ("payment_decided", p.id) in notifier.events
    assert reports.pending(db, setup["a"])["payments"] == []
    client = user(2001)
    await client.say("🕓 Мои заявки")
    assert "нет" in session.texts(2001)[-1]
    await client.say("💰 Баланс")
    assert "Ожидают решения" not in session.texts(2001)[-1]
    # комментарий можно дописать после решения — он попадёт в историю решения
    await user(1000).say("Денег на карте нет")
    db.expire_all()
    assert payments.get(db, p.id).owner_comment == "Денег на карте нет"
    ev = [e for e in reports.history(db, setup["a"]) if e.kind == "payment_rejected"][0]
    assert ev.comment == "Денег на карте нет"
    assert ("comment_added", f"payment:{p.id}") in notifier.events


async def test_client_language(api, db, tg, notifier):
    """Клиент выбирает язык при входе и может поменять его из меню; язык хранится у клиента."""
    from hissobot.bot.i18n import t
    from hissobot.models import Client

    session, user = tg
    me = user(7007)
    cl = api.post("/api/clients", json={"name": "Bobur"}).json()
    inv = api.post(f"/api/clients/{cl['id']}/invite").json()
    await me.say(f"/start inv_{inv['token']}")
    assert "lang:uz" in session.buttons()
    await me.press("lang:uz")
    assert session.texts(7007)[-1] == t("uz", "welcome", name="Bobur")
    db.expire_all()
    assert db.get(Client, cl["id"]).lang == "uz"

    await me.say(t("uz", "btn_balance"))  # кнопка меню на узбекском работает
    assert "Balans" in session.texts(7007)[-1] or "balans" in session.texts(7007)[-1].lower()

    await me.say(t("uz", "btn_lang"))  # смена языка из меню
    assert "Tilni tanlang" in session.texts(7007)[-1]
    await me.press("lang:ru")
    assert session.texts(7007)[-1] == t("ru", "lang_set")
    db.expire_all()
    assert db.get(Client, cl["id"]).lang == "ru"
    await me.say(t("ru", "btn_balance"))
    assert "Bobur" in session.texts(7007)[-1]


async def test_owner_changes_password_in_bot(api, db, tg, owner):
    from aiogram.methods import DeleteMessage

    from hissobot.services import auth

    session, user = tg
    me = user(OWNER_TG)
    await me.say("🔑 Сменить пароль")
    assert "новый пароль" in session.texts(OWNER_TG)[-1]
    await me.say("123")  # слишком короткий
    assert "слишком короткий" in session.texts(OWNER_TG)[-1]
    await me.say("Novyi2026")
    assert "Пароль изменён" in session.texts(OWNER_TG)[-1]
    assert any(isinstance(x, DeleteMessage) for x in session.sent)  # сообщение с паролем удалено
    db.expire_all()
    assert auth.verify_password("Novyi2026", owner.password_hash)
    assert not auth.verify_password("secret", owner.password_hash)
    # клиент не может сменить пароль владельца
    await user(5555).say("🔑 Сменить пароль")
    assert "владельца" in session.texts(5555)[-1]


def test_restart_keeps_password_changed_in_bot(db, owner, monkeypatch):
    from hissobot.config import settings
    from hissobot.services import auth

    monkeypatch.setattr(settings, "owner_telegram_ids", {OWNER_TG})
    monkeypatch.setattr(settings, "owner_password", "fromenv1")
    auth.bootstrap_owners(db)  # первый запуск: пароль из .env
    db.expire_all()
    assert auth.verify_password("fromenv1", owner.password_hash)
    auth.change_password(db, OWNER_TG, "frombot22")
    auth.bootstrap_owners(db)  # перезапуск с тем же .env — пароль из бота остаётся
    db.expire_all()
    assert auth.verify_password("frombot22", owner.password_hash)
    monkeypatch.setattr(settings, "owner_password", "newenv33")
    auth.bootstrap_owners(db)  # новый пароль в .env — применяется
    db.expire_all()
    assert auth.verify_password("newenv33", owner.password_hash)


async def test_old_client_without_language_is_asked_on_start(db, tg, setup):
    session, user = tg
    from .conftest import CLIENT_TG

    await user(CLIENT_TG).say("/start")  # клиент подключился раньше, язык не выбран
    assert "Tilni tanlang" in session.texts(CLIENT_TG)[-1]
    await user(CLIENT_TG).press("lang:uz")
    await user(CLIENT_TG).say("/start")
    assert "Tilni" not in session.texts(CLIENT_TG)[-1]


async def test_edit_deal_before_confirmation(api, db, tg, setup, notifier):
    """До подтверждения владелец может изменить сделку (клиент — нет); после подтверждения менять нельзя."""
    from hissobot.services import ledger, transfers

    session, user = tg
    from .conftest import CLIENT_TG

    a, cup = setup["a"], setup["cup"]
    tr = api.post("/api/transfers", json={"client_id": a, "items": [{"product_id": cup, "qty": "5"}]}).json()
    item_id = tr["items"][0]["id"]
    # владелец меняет количество и цену — снова ждёт клиента
    r = api.patch(f"/api/transfers/{tr['id']}", json={"items": [{"item_id": item_id, "qty": "4", "price": "9"}]})
    assert r.status_code == 200 and r.json()["awaiting"] == "client" and r.json()["items"][0]["line_total"] == "36.00"
    assert ("transfer_edited", tr["id"]) in notifier.events

    # клиент изменить не может — только владелец; старая кнопка «Изменить» не работает
    client = user(CLIENT_TG)
    await client.press(f"te:{tr['id']}")
    await client.say("3")
    db.expire_all()
    t = transfers.get_transfer(db, tr["id"])
    assert t.items[0].qty == D("4") and t.awaiting == "client"
    assert f"te:{tr['id']}" not in session.buttons()
    with pytest.raises(Exception):
        transfers.edit_items(db, tr["id"], [{"item_id": item_id, "qty": "1"}], "client", setup["a"])
    db.rollback()

    # клиент подтверждает изменённую владельцем сделку
    await client.press(f"t:ok:{tr['id']}")
    db.expire_all()
    assert transfers.get_transfer(db, tr["id"]).status == "confirmed"
    assert ledger.balance(db, a)["USD"] == D("36.00")

    # после подтверждения изменить нельзя
    r = api.patch(f"/api/transfers/{tr['id']}", json={"items": [{"item_id": item_id, "qty": "1"}]})
    assert r.status_code == 400
    hist = [e.text for e in reports.history(db, a)]
    assert any("Владелец изменил" in x for x in hist)


async def test_client_cannot_refuse_only_confirm_or_comment(api, db, tg, setup, notifier):
    from hissobot.services import transfers

    session, user = tg
    from .conftest import CLIENT_TG

    tr = api.post("/api/transfers", json={"client_id": setup["a"], "items": [{"product_id": setup["cup"], "qty": "2"}]}).json()
    client = user(CLIENT_TG)
    await client.say("🕓 Мои заявки")
    assert f"t:no:{tr['id']}" not in session.buttons() and f"cm:transfer:{tr['id']}" in session.buttons()
    await client.press(f"t:no:{tr['id']}")  # старая кнопка отказа больше не работает
    db.expire_all()
    assert transfers.get_transfer(db, tr["id"]).status == "pending"
    await client.press(f"cm:transfer:{tr['id']}")
    await client.say("Привезли 1 штуку, а не 2")
    assert "Комментарий отправлен" in session.texts(CLIENT_TG)[-1]
    assert ("comment_added", f"client_transfer:{tr['id']}") in notifier.events
    ev = [e for e in reports.history(db, setup["a"]) if e.kind == "transfer_client_comment"]
    assert ev and ev[0].comment == "Привезли 1 штуку, а не 2"
    db.expire_all()
    assert transfers.get_transfer(db, tr["id"]).status == "pending"  # сделка ждёт дальше


async def test_client_edits_own_requests_until_owner_decides(api, db, tg, setup, notifier):
    """Клиент может изменить свою заявку на оплату или возврат, пока владелец её не подтвердил."""
    from hissobot.errors import DomainError
    from hissobot.services import payments, returns, transfers

    session, user = tg
    from .conftest import CLIENT_TG

    a, b = setup["a"], setup["b"]
    client = user(CLIENT_TG)
    # оплата: клиент меняет сумму через бота
    p = payments.create_request(db, a, "10", "USD")
    await client.say("🕓 Мои заявки")
    assert f"ep:{p.id}" in session.buttons()
    await client.press(f"ep:{p.id}")
    await client.say("15")
    db.expire_all()
    assert payments.get(db, p.id).amount == D("15")
    assert ("payment_edited", p.id) in notifier.events
    assert "изменена" in session.texts(CLIENT_TG)[-1]
    # чужой клиент изменить не может
    with pytest.raises(DomainError):
        payments.client_edit(db, p.id, b, "20")
    # после подтверждения — нельзя
    payments.owner_decide(db, p.id, True)
    with pytest.raises(DomainError):
        payments.client_edit(db, p.id, a, "20")
    db.rollback()

    # возврат: товар на руках, клиент просит вернуть 2, потом меняет на 3; больше 5 нельзя
    tr = transfers.create_transfer(db, a, [{"product_id": setup["cup"], "qty": "5"}])
    transfers.client_decide(db, tr.id, a, True)
    tid = transfers.get_transfer(db, tr.id).items[0].id
    rr = returns.create_request(db, a, [{"transfer_item_id": tid, "qty": "2"}])
    await client.say("🕓 Мои заявки")
    assert f"er:{rr.id}" in session.buttons()
    await client.press(f"er:{rr.id}")
    assert "не больше 5" in session.texts(CLIENT_TG)[-1]
    await client.say("6")
    assert "не больше 5" in session.texts(CLIENT_TG)[-1]
    await client.say("3")
    db.expire_all()
    assert returns.get(db, rr.id).items[0].qty == D("3")
    assert ("return_edited", rr.id) in notifier.events
    with pytest.raises(DomainError):
        returns.client_edit(db, rr.id, b, rr.items[0].id, "1")
    db.rollback()
    returns.owner_decide(db, rr.id, True)
    with pytest.raises(DomainError):
        returns.client_edit(db, rr.id, a, rr.items[0].id, "1")
    db.rollback()
    hist = [e.text for e in reports.history(db, a)]
    assert any("Клиент изменил заявку на оплату" in x for x in hist)
    assert any("Клиент изменил заявку на возврат" in x for x in hist)


async def test_nothing_changes_after_confirmation(api, db, tg, setup, notifier):
    """После подтверждения сделку нельзя ни изменить, ни отменить — старые кнопки в чате не работают."""
    from hissobot.services import ledger, payments, payouts, returns, transfers

    session, user = tg
    from .conftest import CLIENT_TG, OWNER_TG

    a, cup = setup["a"], setup["cup"]
    client, owner = user(CLIENT_TG), user(OWNER_TG)
    tr = api.post("/api/transfers", json={"client_id": a, "items": [{"product_id": cup, "qty": "5"}]}).json()
    await client.press(f"t:ok:{tr['id']}")
    item_id = tr["items"][0]["id"]
    p = payments.create_request(db, a, "10", "USD")
    payments.owner_decide(db, p.id, True)
    rr = returns.create_request(db, a, [{"transfer_item_id": item_id, "qty": "1"}])
    returns.owner_decide(db, rr.id, True)
    po = api.post(f"/api/clients/{a}/payouts", json={"amount": "3", "currency": "USD"}).json()
    await client.press(f"o:ok:{po['id']}")
    db.expire_all()
    bal = ledger.balance(db, a)["USD"]

    # клиент жмёт старые кнопки
    for data in (f"t:ok:{tr['id']}", f"t:no:{tr['id']}", f"cp:{p.id}", f"cr:{rr.id}", f"ep:{p.id}", f"er:{rr.id}",
                 f"o:ok:{po['id']}", f"te:{tr['id']}"):
        await client.press(data)
    await client.say("1")
    # владелец жмёт старые кнопки и пробует через приложение
    for data in (f"p:no:{p.id}", f"r:no:{rr.id}", f"ot:no:{tr['id']}"):
        await owner.press(data)
    assert api.post(f"/api/transfers/{tr['id']}/cancel", json={}).status_code == 400
    assert api.patch(f"/api/transfers/{tr['id']}", json={"items": [{"item_id": item_id, "qty": "1"}]}).status_code == 400
    assert api.post(f"/api/payouts/{po['id']}/cancel", json={}).status_code == 400
    assert api.post(f"/api/payments/{p.id}/decision", json={"approve": False}).json()["changed"] is False

    db.expire_all()
    assert transfers.get_transfer(db, tr["id"]).status == "confirmed"
    assert payments.get(db, p.id).status == "approved" and payments.get(db, p.id).amount == D("10")
    assert returns.get(db, rr.id).status == "approved" and returns.get(db, rr.id).items[0].qty == D("1")
    assert payouts.get(db, po["id"]).status == "confirmed"
    assert ledger.balance(db, a)["USD"] == bal
