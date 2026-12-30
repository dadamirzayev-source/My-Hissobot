"""Резервная копия: всё выгружается и восстанавливается; Excel открывается."""
import io

from openpyxl import load_workbook

from hissobot.models import Client, HistoryEvent
from hissobot.services import backup, ledger, one_time, payments, payouts, transfers


def _state(db):
    db.expire_all()
    return ({c.id: (c.name, c.kind, c.telegram_id) for c in db.query(Client).all()},
            ledger.all_balances(db), db.query(HistoryEvent).count())


def test_backup_restore_roundtrip(db, setup):
    a = setup["a"]
    transfers.create_transfer(db, a, [{"product_id": setup["cup"], "qty": "3"}], "чашки")
    payments.owner_record(db, a, "120000", "UZS", "naqd")
    payouts.create(db, a, "5", "USD")
    one_time.create_debt(db, "Санжар", "+998900000000", "Инвертор 5 кВт", 1, "650", "USD", "500", "в январе")
    from hissobot.services import investments
    inv = investments.save(db, None, {"name": "Магазин", "started_on": "2026-03-15"})
    investments.add_entry(db, inv.id, "in", "5000", "USD", "2026-03-15")
    before = _state(db)
    blob = backup.export_json(db)

    # что-то испортили после копии
    payments.owner_record(db, a, "1", "USD")
    db.query(Client).filter(Client.id == setup["b"]).update({"name": "Сломано"})
    db.commit()
    assert _state(db) != before

    counts = backup.restore(db, blob)
    assert counts["investments"] == 1 and counts["investment_entries"] == 1
    assert counts["clients"] == 3 and counts["ledger_entries"] > 0
    assert _state(db) == before
    # после восстановления новые записи получают новые номера
    p = payments.owner_record(db, a, "2", "USD")
    assert p.id > 2


def test_excel_and_caption(db, setup):
    one_time.create_debt(db, "Санжар", None, "Аккумулятор", 2, "100", "USD", "50")
    wb = load_workbook(io.BytesIO(backup.build_excel(db)))
    assert wb.sheetnames[:6] == ["Клиенты", "Разовые долги", "Склад", "История", "Инвестиции", "Инвестиции — движения"]
    rows = list(wb["Разовые долги"].values)
    assert rows[1][0] == "Санжар" and "Аккумулятор × 2" in rows[1][2] and rows[1][4] == 150
    assert "Клиентов: 3" in backup.caption(db)


def test_backup_now_endpoint(api, notifier):
    assert api.post("/api/backup/send").json() == {"ok": True}
    assert ("backup_now", None) in notifier.events


def test_send_backup_to_owner(db, setup):
    import asyncio
    from hissobot.bot.backup_job import send_backup
    sent = []

    class FakeBot:
        async def send_document(self, chat, doc, caption=None):
            sent.append((chat, doc.filename))

        async def send_message(self, chat, text):
            sent.append((chat, text))

    asyncio.run(send_backup(FakeBot(), photos=True))
    names = [n for _, n in sent]
    assert any(n.endswith(".xlsx") for n in names) and any(n.endswith(".json.gz") for n in names)
    assert all(chat == 1000 for chat, _ in sent)
