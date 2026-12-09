from datetime import date
from decimal import Decimal as D

import pytest
from sqlalchemy.orm import sessionmaker

from app.db import init_db, make_engine
from app.models import Batch, BatchItem, Category, Client, Currency, OpStatus, OpType, Product
from app.services import ledger
from app.services.rates import parse_cbu, rate_on, save_rate


@pytest.fixture
def db():
    engine = make_engine("sqlite://")
    init_db(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    yield s
    s.close()


def _setup(db):
    cat = Category(name="Посуда")
    p = Product(name="Чайник", category=cat)
    c = Client(name="Ахмад")
    db.add_all([cat, p, c])
    db.commit()
    save_rate(db, date(2026, 12, 1), D("12000"))
    return c, p


def test_parse_cbu():
    on, rate = parse_cbu([{"Ccy": "USD", "Nominal": "1", "Rate": "12034.56", "Date": "09.12.2026"}])
    assert on == date(2026, 12, 9)
    assert rate == D("12034.56")


def test_rate_on_uses_last_known(db):
    save_rate(db, date(2026, 12, 1), D("12000"))
    save_rate(db, date(2026, 12, 3), D("12100"))
    assert rate_on(db, date(2026, 12, 2)) == D("12000")
    assert rate_on(db, date(2026, 12, 5)) == D("12100")
    assert rate_on(db, date(2026, 11, 30)) is None


def test_manual_rate_not_overwritten(db):
    save_rate(db, date(2026, 12, 1), D("12500"), source="manual")
    save_rate(db, date(2026, 12, 1), D("12000"))
    assert rate_on(db, date(2026, 12, 1)) == D("12500")


def test_balances_separate_currencies(db):
    c, p = _setup(db)
    d = date(2026, 12, 2)
    ledger.create_operation(db, client_id=c.id, type=OpType.GIVE_GOODS, currency=Currency.USD,
                            product_id=p.id, qty=D("10"), price=D("15"), op_date=d)
    ledger.create_operation(db, client_id=c.id, type=OpType.GIVE_GOODS, currency=Currency.UZS,
                            product_id=p.id, qty=D("2"), price=D("200000"), op_date=d)
    ledger.create_operation(db, client_id=c.id, type=OpType.RECEIVE_MONEY, currency=Currency.USD,
                            amount=D("100"), op_date=d)
    op = ledger.create_operation(db, client_id=c.id, type=OpType.RECEIVE_MONEY, currency=Currency.UZS,
                                 amount=D("50000"), op_date=d)
    assert op.rate == D("12000")
    bal = ledger.client_balance(db, c.id)
    assert bal.usd == D("50.00")
    assert bal.uzs == D("350000.00")
    assert bal.in_usd(D("12000")) == D("79.17")

    ledger.cancel_operation(db, op.id)
    assert ledger.client_balance(db, c.id).uzs == D("400000.00")


def test_client_confirmation(db):
    c, p = _setup(db)
    c.telegram_id = 555
    db.commit()
    op = ledger.create_operation(db, client_id=c.id, type=OpType.GIVE_GOODS, currency=Currency.USD,
                                 product_id=p.id, qty=D("1"), price=D("10"))
    assert op.status == OpStatus.PENDING
    with pytest.raises(ledger.LedgerError):
        ledger.client_answer(db, op.id, telegram_id=999, agree=True)
    ledger.client_answer(db, op.id, telegram_id=555, agree=True)
    assert op.status == OpStatus.CONFIRMED


def test_validation(db):
    c, p = _setup(db)
    with pytest.raises(ledger.LedgerError):
        ledger.create_operation(db, client_id=c.id, type=OpType.RECEIVE_MONEY, currency=Currency.USD, amount=D("0"))
    with pytest.raises(ledger.LedgerError):
        ledger.create_operation(db, client_id=c.id, type=OpType.GIVE_GOODS, currency=Currency.USD, amount=D("5"))


def test_batch_costs_and_profit(db):
    c, p = _setup(db)
    p2 = Product(name="Кастрюля")
    db.add(p2)
    db.commit()
    b = Batch(name="Партия 1", cargo_cost_usd=D("300"))
    b.items = [
        BatchItem(product_id=p.id, qty=D("100"), purchase_price_usd=D("10"),
                  sale_price=D("180000"), sale_currency=Currency.UZS),  # закупка 1000
        BatchItem(product_id=p2.id, qty=D("50"), purchase_price_usd=D("40")),  # закупка 2000
    ]
    db.add(b)
    db.commit()

    costs = {x.item.product_id: x for x in ledger.batch_costs(b, D("12000"))}
    assert costs[p.id].cargo_total == D("100.00")
    assert costs[p.id].landed_per_unit == D("11.00")
    assert costs[p2.id].landed_per_unit == D("44.00")
    assert costs[p.id].sale_per_unit_usd == D("15.00")
    assert costs[p.id].margin_per_unit_usd == D("4.00")

    # ручное карго у одной позиции: остаток уходит на другую
    b.items[1].cargo_usd = D("50")
    db.commit()
    costs = {x.item.product_id: x for x in ledger.batch_costs(b, None)}
    assert costs[p.id].cargo_total == D("250.00")
    assert costs[p2.id].landed_per_unit == D("41.00")
    b.items[1].cargo_usd = None
    db.commit()

    ledger.create_operation(db, client_id=c.id, type=OpType.GIVE_GOODS, currency=Currency.UZS,
                            product_id=p.id, qty=D("10"), price=D("180000"), op_date=date(2026, 12, 2))
    rep = ledger.profit_report(db)
    assert len(rep.rows) == 1
    row = rep.rows[0]
    assert row.revenue_usd == D("150.00")
    assert row.cost_usd == D("110.00")
    assert rep.profit_usd == D("40.00")


def test_fmt():
    assert ledger.fmt(D("1234567.4"), Currency.UZS) == "1 234 567 сум"
    assert ledger.fmt(D("1234.5"), Currency.USD) == "$1 234.50"
