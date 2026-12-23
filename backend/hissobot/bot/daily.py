"""Ежедневная сводка клиентам в боте (по умолчанию в 18:00 по Ташкенту).

Кому: клиентам с подключённым Telegram (не в архиве), у которых за день были записи
или есть ненулевой остаток. Тем, у кого остаток 0 и за день ничего не было, не пишем.
"""

import asyncio
import logging
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.bot import texts as tx
from hissobot.config import settings
from hissobot.models import Client, HistoryEvent
from hissobot.services import reports

log = logging.getLogger("hissobot.daily")

_TITLE = {"ru": "🗓 <b>Итоги дня · {d}</b>", "uz": "🗓 <b>Kun yakuni · {d}</b>"}
_TODAY = {"ru": "📋 <b>Сегодня:</b>", "uz": "📋 <b>Bugun:</b>"}
_NOTHING = {"ru": "  записей не было", "uz": "  yozuvlar bo‘lmadi"}


def day_bounds(day) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0, 0), tzinfo=tx.TZ)
    return start, start + timedelta(days=1)


def summary_text(db: Session, c: Client, day) -> str | None:
    """Текст сводки для клиента за день или None, если писать нечего."""
    lang = c.lang if c.lang in ("ru", "uz") else "ru"
    start, end = day_bounds(day)
    events = list(db.scalars(select(HistoryEvent).where(
        HistoryEvent.client_id == c.id, HistoryEvent.ref_type.is_not(None),  # только сделки и деньги
        HistoryEvent.created_at >= start, HistoryEvent.created_at < end,
    ).order_by(HistoryEvent.id)).all())
    rep = reports.client_report(db, c.id, 0)
    if not events and not any(v != 0 for v in rep["balance"].values()):
        return None
    lines = [f"🔋 <b>{tx.e(settings.shop_name)}</b>", f"👤 <b>{tx.e(c.name)}</b>", _TITLE[lang].format(d=day.strftime("%d.%m.%Y")), tx.SEP, _TODAY[lang]]
    if not events:
        lines.append(_NOTHING[lang])
    for ev in events:
        text = ev.text_uz if lang == "uz" and ev.text_uz else ev.text
        lines.append(f"• {ev.created_at.astimezone(tx.TZ).strftime('%H:%M')} {tx.e(text)}")
        if ev.comment:
            lines.append(f"  💬 <i>{tx.e(ev.comment)}</i>")
    # баланс и «ждут подтверждения» — как в кнопке «Баланс», без строк с магазином, именем и чертой
    body = tx.report_text(c.name, rep, lang).split("\n", 3)[3]
    return "\n".join(lines) + "\n" + tx.SEP + "\n" + body


def collect(db: Session, day) -> list[tuple[int, str]]:
    out = []
    for c in db.scalars(select(Client).where(Client.telegram_id.is_not(None), Client.archived.is_(False))
                        .order_by(Client.id)).all():
        text = summary_text(db, c, day)
        if text:
            out.append((c.telegram_id, text))
    return out


def next_run(now: datetime) -> datetime:
    h, m = (int(x) for x in settings.daily_report_time.split(":"))
    local = now.astimezone(tx.TZ)
    run = local.replace(hour=h, minute=m, second=0, microsecond=0)
    return run if run > local else run + timedelta(days=1)


async def daily_loop(bot) -> None:
    from hissobot.db import SessionLocal

    while True:
        now = datetime.now(tx.TZ)
        run = next_run(now)
        await asyncio.sleep((run - now).total_seconds())
        try:
            def work():
                with SessionLocal() as db:
                    return collect(db, run.date())
            msgs = await asyncio.to_thread(work)
            sent = 0
            for chat_id, text in msgs:
                try:
                    await bot.send_message(chat_id, text)
                    sent += 1
                except Exception:
                    log.warning("Сводка не отправлена в чат %s", chat_id)
                await asyncio.sleep(0.1)  # не упираться в ограничения Telegram
            log.info("Дневная сводка: отправлено %s из %s", sent, len(msgs))
        except Exception:
            log.exception("Ошибка дневной сводки")
        await asyncio.sleep(61)
