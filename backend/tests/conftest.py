"""Тесты работают на настоящем PostgreSQL (как в бою).

База берётся из TEST_DATABASE_URL; схема создаётся миграциями Alembic.
"""

import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://hiss:hiss@localhost:5432/hissobot_test"
)
os.environ.setdefault("MEDIA_DIR", "/tmp/hissobot-test-media")
os.environ["RATES_ENABLED"] = "0"
os.environ["BOT_TOKEN"] = ""

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from hissobot.db import Base, SessionLocal, engine  # noqa: E402
from hissobot.main import create_app  # noqa: E402
from hissobot.models import Owner  # noqa: E402
from hissobot.services import auth, catalog, clients, stock  # noqa: E402
from hissobot.services.notify import RecordingNotifier  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER_TG = 1000
CLIENT_TG = 2001
OTHER_TG = 2002


@pytest.fixture(scope="session", autouse=True)
def schema():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(os.path.join(HERE, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(HERE, "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean():
    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def owner(db):
    o = Owner(telegram_id=OWNER_TG, name="Олим", password_hash=auth.hash_password("secret"))
    db.add(o)
    db.commit()
    return o


@pytest.fixture
def setup(db, owner):
    """Каталог с остатками и два подключённых клиента."""
    cat = catalog.save_category(db, "Посуда")
    cup = catalog.save_product(db, {"name": "Чашка", "price": "10.00", "currency": "USD", "category_id": cat.id})
    pan = catalog.save_product(db, {"name": "Сковорода", "price": "150000", "currency": "UZS", "category_id": cat.id})
    stock.restock(db, cup.id, "100", "Первая партия")
    stock.restock(db, pan.id, "20")
    a = clients.create_client(db, "Азиз", "+998901112233")
    b = clients.create_client(db, "Бобур")
    clients.redeem_invite(db, clients.create_invite(db, a.id).token, CLIENT_TG)
    clients.redeem_invite(db, clients.create_invite(db, b.id).token, OTHER_TG)
    return {"cup": cup.id, "pan": pan.id, "a": a.id, "b": b.id}


@pytest.fixture
def notifier():
    return RecordingNotifier()


@pytest.fixture
def api(db, owner, notifier):
    app = create_app(with_lifespan=False)
    app.state.notifier = notifier
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {auth.issue_token_for_tests(db, owner.id)}"
    return c
