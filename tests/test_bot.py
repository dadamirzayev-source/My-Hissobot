"""Проверка бота без Telegram: запросы бота перехватываются."""
import os
from datetime import datetime
from decimal import Decimal as D

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import TelegramMethod
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from app.config import settings
from app.db import init_db
SessionLocal = None
from app.models import Category, Client, Operation, OpStatus, Product

OWNER, CLIENT = 1001, 2002


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent = []

    async def make_request(self, bot, method: TelegramMethod, timeout=None):
        self.sent.append(method)
        name = type(method).__name__
        if name in ("SendMessage", "EditMessageText"):
            return Message(message_id=len(self.sent), date=datetime.now(),
                           chat=Chat(id=getattr(method, "chat_id", None) or 1, type="private"),
                           text=getattr(method, "text", ""))
        return True

    async def stream_content(self, *a, **k):
        yield b""

    async def close(self):
        pass

    def texts(self):
        return [m.text for m in self.sent if getattr(m, "text", None)]


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(settings, "owner_telegram_ids", {OWNER})
    monkeypatch.setattr(settings, "bot_username", "test_bot")
    from sqlalchemy.orm import sessionmaker
    import app.bot.bot as botmod
    from sqlalchemy.pool import StaticPool
    from sqlalchemy import create_engine
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    init_db(engine)
    SL = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(botmod, "SessionLocal", SL)
    global SessionLocal
    SessionLocal = SL
    from aiogram import Dispatcher
    from app.bot.bot import owner_router, router
    dp = Dispatcher()
    owner_router._parent_router = None
    router._parent_router = None
    dp.include_router(owner_router)
    dp.include_router(router)
    session = FakeSession()
    bot = Bot("123:abc", session=session)
    with SessionLocal() as db:
        cat = Category(name="БотКат")
        p = Product(name="Утюг", category=cat)
        c = Client(name="БотКлиент")
        db.add_all([cat, p, c])
        db.commit()
        ids = {"cat": cat.id, "p": p.id, "c": c.id, "code": c.invite_code}
    return bot, dp, session, ids


n = 0


def msg(uid, text):
    global n
    n += 1
    return Update(update_id=n, message=Message(message_id=n, date=datetime.now(), chat=Chat(id=uid, type="private"),
                                               from_user=User(id=uid, is_bot=False, first_name="u"), text=text))


def cb(uid, data):
    global n
    n += 1
    m = Message(message_id=n, date=datetime.now(), chat=Chat(id=uid, type="private"), text="x")
    return Update(update_id=n, callback_query=CallbackQuery(id=str(n), from_user=User(id=uid, is_bot=False, first_name="u"),
                                                            chat_instance="ci", message=m, data=data))


async def test_bot_flow(env):
    bot, dp, s, ids = env
    # клиент подключается по ссылке
    await dp.feed_update(bot, msg(CLIENT, f"/start {ids['code']}"))
    assert any("подключился" in t for t in s.texts())
    # владелец: Дал товар -> категория -> товар -> 3 15 -> USD
    await dp.feed_update(bot, msg(OWNER, "👥 Клиенты"))
    await dp.feed_update(bot, cb(OWNER, f"a:{ids['c']}:give_goods"))
    await dp.feed_update(bot, cb(OWNER, f"cat:{ids['cat']}"))
    await dp.feed_update(bot, cb(OWNER, f"p:{ids['p']}"))
    await dp.feed_update(bot, msg(OWNER, "3 15"))
    await dp.feed_update(bot, cb(OWNER, "cur:USD"))
    assert any("Сохранено" in t for t in s.texts())
    assert any("Подтвердите" in t for t in s.texts())
    with SessionLocal() as db:
        op = db.query(Operation).filter_by(client_id=ids["c"]).one()
        assert op.amount == D("45.00") and op.status == OpStatus.PENDING
        op_id = op.id
    # клиент подтверждает
    await dp.feed_update(bot, cb(CLIENT, f"ok:{op_id}"))
    with SessionLocal() as db:
        assert db.get(Operation, op_id).status == OpStatus.CONFIRMED
    # владелец: получил деньги 2 000 000 сум
    await dp.feed_update(bot, cb(OWNER, f"a:{ids['c']}:receive_money"))
    await dp.feed_update(bot, msg(OWNER, "2 000 000"))
    await dp.feed_update(bot, cb(OWNER, "cur:UZS"))
    s.sent.clear()
    await dp.feed_update(bot, msg(CLIENT, "💰 Мой долг"))
    t = s.texts()[-1]
    assert "$45.00 (вы должны)" in t and "2 000 000 сум (переплата)" in t
    # чужой не может пользоваться меню владельца
    s.sent.clear()
    await dp.feed_update(bot, msg(CLIENT, "📊 Итого"))
    assert not s.texts()


async def test_login_approval_via_bot(env):
    from app.bot.bot import ask_login
    from app.services import login_requests

    bot, dp, s, ids = env
    req = login_requests.create("1.2.3.4", "Android")
    await ask_login(bot, req)
    assert any("Разрешить вход" in t for t in s.texts())
    await dp.feed_update(bot, cb(CLIENT, f"la:{req.id}"))  # чужой не может
    assert login_requests.get(req.id).status == "pending"
    await dp.feed_update(bot, cb(OWNER, f"la:{req.id}"))
    assert login_requests.get(req.id).status == "approved"
