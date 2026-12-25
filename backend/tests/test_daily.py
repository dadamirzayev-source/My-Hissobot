"""Ежедневная сводка клиентам в 18:00."""
from datetime import datetime, timedelta

from hissobot.bot import daily
from hissobot.bot.texts import TZ
from hissobot.models import Client
from hissobot.services import payouts
from tests.conftest import CLIENT_TG


def test_daily_summary_only_for_active_clients(db, setup):
    a, b = setup["a"], setup["b"]
    payouts.create(db, a, "250", "USD", "naqd")
    db.get(Client, a).lang = "uz"
    db.commit()
    today = datetime.now(TZ).date()
    msgs = daily.collect(db, today)
    # Бобур: остаток 0 и записей нет — ему не пишем
    assert [m[0] for m in msgs] == [CLIENT_TG]
    text = msgs[0][1]
    assert "Kun yakuni" in text and "Nano Energy" in text and "250" in text and "naqd" in text
    assert "MOLIYAVIY HOLAT" in text and "Sizning qarzingiz" in text and "egasi" not in text
    # на следующий день записей нет, но остаток не 0 — напоминание всё равно приходит
    msgs = daily.collect(db, today + timedelta(days=1))
    assert len(msgs) == 1 and "Yozuvlar bo‘lmadi" in msgs[0][1]


def test_next_run_is_18_tashkent():
    before = datetime(2026, 12, 23, 17, 59, tzinfo=TZ)
    after = datetime(2026, 12, 23, 18, 0, tzinfo=TZ)
    assert daily.next_run(before) == datetime(2026, 12, 23, 18, 0, tzinfo=TZ)
    assert daily.next_run(after) == datetime(2026, 12, 24, 18, 0, tzinfo=TZ)


def test_client_card_total_usd_and_history_amounts(api, db, setup):
    from datetime import date
    from hissobot.models import ExchangeRate
    a = setup["a"]
    db.add(ExchangeRate(on_date=date(2026, 12, 23), usd_uzs="12058.04", source="cbu"))
    db.commit()
    api.post(f"/api/clients/{a}/payments", json={"amount": "1400000", "currency": "UZS"})
    t = api.post("/api/transfers", json={"client_id": a, "items": [{"product_id": setup["cup"], "qty": "3", "price": "2733"}]})
    assert t.status_code == 200, t.text
    d = api.get(f"/api/clients/{a}").json()
    # 8199 − 1 400 000 / 12 058,04
    assert d["total_usd"] == "8082.89"
    assert d["rate"]["usd_uzs"] == "12058.04"
    ev = [e for e in d["history"] if e["ref_type"] == "transfer"][0]
    assert ev["amount"] == "$8 199,00" and ev["direction"] == "out" and ev["ref_status"] == "confirmed"


def test_daily_only_for_clients_who_owe_in_total(db, setup):
    from datetime import date
    from hissobot.models import ExchangeRate
    from hissobot.services import payments
    a, b = setup["a"], setup["b"]
    db.add(ExchangeRate(on_date=date(2026, 12, 23), usd_uzs="12000", source="cbu"))
    db.commit()
    payouts.create(db, a, "100", "USD")
    payments.owner_record(db, a, "600000", "UZS")   # Азиз: $100 − $50 = должен $50
    payouts.create(db, b, "100", "USD")
    payments.owner_record(db, b, "2400000", "UZS")  # Бобур: $100 − $200 = мы должны ему $100
    today = datetime.now(TZ).date()
    assert [m[0] for m in daily.collect(db, today)] == [CLIENT_TG]
    text = daily.collect(db, today)[0][1]
    assert "Итого ваш долг (по курсу ЦБ): <b>$50,00</b>" in text
