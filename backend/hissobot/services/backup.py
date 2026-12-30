"""Резервная копия всех данных и Excel для чтения.

Копия — один файл .json.gz со всеми таблицами (кроме входов в приложение). Из него всё
восстанавливается на новом сервере:  python -m hissobot.services.backup restore файл.json.gz
Секреты из .env (токен бота, пароли базы) в копию не попадают — их нужно хранить отдельно.
"""

import gzip
import io
import json
import os
import sys
import zipfile
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Numeric, select, text
from sqlalchemy.orm import Session

import hissobot.models  # noqa: F401 — регистрирует таблицы в Base.metadata
from hissobot.config import settings
from hissobot.db import Base
from hissobot.models import Client, HistoryEvent, Product, Transfer
from hissobot.money import fmt_money, fmt_qty
from hissobot.services import ledger, rates

FORMAT = 1
SKIP = {"owner_sessions", "login_requests"}  # входы в приложение: после восстановления войти заново
TG_LIMIT = 45 * 1024 * 1024  # бот может отправить файл до 50 МБ


def _tables():
    return [t for t in Base.metadata.sorted_tables if t.name not in SKIP]


def _json(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    raise TypeError(type(v))


def export_json(db: Session) -> bytes:
    version = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    data = {"format": FORMAT, "schema": version, "created_at": datetime.now().astimezone().isoformat(), "tables": {}}
    for t in _tables():
        cols = [c.name for c in t.columns]
        rows = db.execute(select(t).order_by(*t.primary_key.columns)).all()
        data["tables"][t.name] = {"columns": cols, "rows": [list(r) for r in rows]}
    raw = json.dumps(data, ensure_ascii=False, default=_json).encode()
    return gzip.compress(raw, 9)


def _parse(col, v):
    if v is None:
        return None
    if isinstance(col.type, DateTime):
        return datetime.fromisoformat(v)
    if isinstance(col.type, Date):
        return date.fromisoformat(v)
    if isinstance(col.type, Numeric):
        return Decimal(v)
    return v


def restore(db: Session, blob: bytes) -> dict[str, int]:
    """Заменить ВСЕ данные базы данными из копии. Схема базы должна быть той же версии."""
    data = json.loads(gzip.decompress(blob))
    if data.get("format") != FORMAT:
        raise ValueError("Неизвестный формат копии")
    version = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    if data["schema"] != version:
        raise ValueError(f"Копия сделана для схемы {data['schema']}, а база — {version}. "
                         f"Сначала поставьте ту же версию программы.")
    tables = _tables()
    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    db.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    counts = {}
    for t in tables:
        block = data["tables"].get(t.name, {"columns": [], "rows": []})
        cols = [t.columns[c] for c in block["columns"] if c in t.columns]
        idx = [i for i, c in enumerate(block["columns"]) if c in t.columns]
        rows = [{cols[k].name: _parse(cols[k], r[i]) for k, i in enumerate(idx)} for r in block["rows"]]
        if rows:
            db.execute(t.insert(), rows)
        counts[t.name] = len(rows)
        # счётчики id — дальше последнего восстановленного
        for pk in t.primary_key.columns:
            if pk.type.python_type is int:
                db.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', '{pk.name}'), "
                                f"COALESCE((SELECT MAX({pk.name}) FROM {t.name}), 1), "
                                f"(SELECT MAX({pk.name}) FROM {t.name}) IS NOT NULL)"))
    db.commit()
    return counts


# ---------- Excel для чтения ----------

def _total_usd(bal: dict, usd_uzs: Decimal | None) -> Decimal | None:
    if not usd_uzs:
        return None
    return (Decimal(bal.get("USD", 0)) + Decimal(bal.get("UZS", 0)) / usd_uzs).quantize(Decimal("0.01"))


def summary(db: Session) -> dict:
    rate = rates.latest(db)
    usd_uzs = Decimal(rate.usd_uzs) if rate and rate.usd_uzs else None
    balances = ledger.all_balances(db)
    clients = list(db.scalars(select(Client).where(Client.archived.is_(False))).all())
    owe_us = owe_them = Decimal(0)
    for c in clients:
        t = _total_usd(balances.get(c.id, {}), usd_uzs)
        if t is None:
            continue
        if t > 0:
            owe_us += t
        else:
            owe_them -= t
    return {"clients": len(clients), "owe_us": owe_us, "owe_them": owe_them, "rate": usd_uzs}


def caption(db: Session) -> str:
    s = summary(db)
    d = datetime.now().astimezone().strftime("%d.%m.%Y")
    line = f"💾 Копия данных · {d}\n👥 Клиентов: {s['clients']}"
    if s["rate"]:
        line += f"\n🟢 Вам должны: {fmt_money(s['owe_us'], 'USD')}\n🟠 Вы должны: {fmt_money(s['owe_them'], 'USD')}"
    return line + ("\n\n📊 Excel — чтобы посмотреть. 🗄 .json.gz — чтобы восстановить всё на новом сервере. "
                   "Храните эти сообщения.")


def build_excel(db: Session) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    rate = rates.latest(db)
    usd_uzs = Decimal(rate.usd_uzs) if rate and rate.usd_uzs else None
    balances = ledger.all_balances(db)
    clients = list(db.scalars(select(Client).order_by(Client.name)).all())
    names = {c.id: c.name for c in clients}
    wb = Workbook()

    def sheet(title, header, rows, first=False):
        ws = wb.active if first else wb.create_sheet()
        ws.title = title
        ws.append(header)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="2F5DAA")
        for r in rows:
            ws.append(r)
        for i, h in enumerate(header, 1):
            width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows if r[i - 1] is not None] or [10])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 60)
        ws.freeze_panes = "A2"

    def f(v):
        return float(v) if v is not None else None

    rows = []
    for c in clients:
        bal = balances.get(c.id, {})
        rows.append([c.name, c.phone, "разовый" if c.kind == "one_time" else "постоянный",
                     "да" if c.telegram_id else "нет", "архив" if c.archived else "",
                     f(bal.get("USD", 0)), f(bal.get("UZS", 0)), f(_total_usd(bal, usd_uzs)), c.note])
    sheet("Клиенты", ["Имя", "Телефон", "Тип", "Telegram", "Архив", "USD (+ должен вам)", "UZS (+ должен вам)",
                      "Итого $ по курсу ЦБ", "Заметка"], rows, first=True)

    rows = []
    for c in clients:
        if c.kind != "one_time":
            continue
        t = db.scalars(select(Transfer).where(Transfer.client_id == c.id, Transfer.direction == "out")
                       .order_by(Transfer.id.desc())).first()
        what = ", ".join(f"{i.product_name} × {fmt_qty(i.qty)} по {fmt_money(i.unit_price, i.currency)}" for i in t.items) if t else ""
        bal = balances.get(c.id, {})
        rows.append([c.name, c.phone, what, t.created_at.astimezone().strftime("%d.%m.%Y") if t else "",
                     f(bal.get("USD", 0)), f(bal.get("UZS", 0)), c.note])
    sheet("Разовые долги", ["Имя", "Телефон", "Что взял", "Когда", "Долг USD", "Долг UZS", "Комментарий"], rows)

    rows = [[p.name, p.sku, f(p.stock_qty), p.unit, f(p.price), p.currency, f(p.cost_price), "да" if p.is_active else "нет"]
            for p in db.scalars(select(Product).order_by(Product.name)).all()]
    sheet("Склад", ["Товар", "Артикул", "Остаток", "Ед.", "Цена", "Валюта", "Себестоимость", "В каталоге"], rows)

    rows = []
    for e in db.scalars(select(HistoryEvent).order_by(HistoryEvent.id)).all():
        rows.append([e.created_at.astimezone().strftime("%d.%m.%Y %H:%M"), names.get(e.client_id, ""),
                     {"owner": "вы", "client": "клиент"}.get(e.actor, e.actor), e.text, e.comment,
                     f"{e.ref_type} №{e.ref_id}" if e.ref_type else ""])
    sheet("История", ["Дата", "Клиент", "Кто", "Что", "Комментарий", "Запись"], rows)

    from hissobot.models import Investment
    from hissobot.services import investments as inv_svc
    st = {"active": "активный", "done": "завершён", "loss": "убыток"}
    rows = []
    for i in db.scalars(select(Investment).order_by(Investment.id)).all():
        t = inv_svc.totals(i.entries, usd_uzs)
        rows.append([i.name, i.partner, f(i.share_pct), i.started_on.strftime("%d.%m.%Y") if i.started_on else "", st.get(i.status, i.status),
                     f(t["invested_usd"]), f(t["returned_usd"]), f(t["profit_usd"]), f(t["left_usd"]), i.note])
    sheet("Инвестиции", ["Проект", "Партнёр", "Доля %", "С", "Статус", "Вложено $", "Вернулось $", "Прибыль $",
                         "Осталось вернуть $", "Заметка"], rows)
    kinds = {"in": "вложил", "return": "возврат", "profit": "прибыль"}
    rows = [[e.on_date.strftime("%d.%m.%Y"), e.investment.name, kinds[e.kind], f(e.amount), e.currency, e.comment]
            for i in db.scalars(select(Investment).order_by(Investment.id)).all() for e in reversed(i.entries)]
    sheet("Инвестиции — движения", ["Дата", "Проект", "Что", "Сумма", "Валюта", "Комментарий"], rows)

    if usd_uzs:
        wb.create_sheet("Курс").append([f"Курс ЦБ: 1 USD = {usd_uzs} UZS ({rate.on_date.isoformat()})"])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------- фото товаров и чеков ----------

def media_zips() -> list[tuple[str, bytes]]:
    """Все фото (товары и чеки) в zip-архивах не больше ~45 МБ каждый."""
    root = settings.media_dir
    files = []
    for base, _, names in os.walk(root):
        for n in sorted(names):
            p = os.path.join(base, n)
            files.append((os.path.relpath(p, root), p, os.path.getsize(p)))
    parts, cur, size = [], [], 0
    for item in files:
        if cur and size + item[2] > TG_LIMIT:
            parts.append(cur)
            cur, size = [], 0
        cur.append(item)
        size += item[2]
    if cur:
        parts.append(cur)
    out = []
    d = datetime.now().astimezone().strftime("%Y-%m-%d")
    for i, part in enumerate(parts, 1):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # jpg уже сжаты
            for rel, p, _ in part:
                z.write(p, rel)
        suffix = f"-{i}" if len(parts) > 1 else ""
        out.append((f"photos-{d}{suffix}.zip", buf.getvalue()))
    return out


def main(argv: list[str]) -> None:
    from hissobot.db import SessionLocal
    if len(argv) == 3 and argv[1] == "restore":
        with open(argv[2], "rb") as fh:
            blob = fh.read()
        with SessionLocal() as db:
            counts = restore(db, blob)
        print("Восстановлено:", ", ".join(f"{k} {v}" for k, v in counts.items() if v))
    elif len(argv) == 3 and argv[1] == "export":
        with SessionLocal() as db, open(argv[2], "wb") as fh:
            fh.write(export_json(db))
        print("Готово:", argv[2])
    else:
        print("python -m hissobot.services.backup restore файл.json.gz   — восстановить всё из копии\n"
              "python -m hissobot.services.backup export файл.json.gz    — сделать копию")


if __name__ == "__main__":
    main(sys.argv)
