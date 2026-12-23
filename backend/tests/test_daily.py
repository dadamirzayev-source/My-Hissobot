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
