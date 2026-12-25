"""Ежедневная сводка клиентам в боте (по умолчанию в 18:00 по Ташкенту).

Кому: клиентам с подключённым Telegram (не в архиве), которые в итоге должны нам
(доллары + сумы по курсу ЦБ больше нуля). Кому должны мы или кто в расчёте — не пишем.
"""

import asyncio
import logging
from decimal import Decimal
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.bot import texts as tx
from hissobot.config import settings
from hissobot.models import Client, HistoryEvent
from hissobot.money import fmt_money
from hissobot.services import ledger, rates, reports

log = logging.getLogger("hissobot.daily")

_T = {
    "title": {"ru": "Итоги дня", "uz": "Kun yakuni"},
    "client": {"ru": "Клиент", "uz": "Mijoz"},
    "money": {"ru": "ФИНАНСОВОЕ ПОЛОЖЕНИЕ", "uz": "MOLIYAVIY HOLAT"},
    "you_owe": {"ru": "Ваш долг", "uz": "Sizning qarzingiz"},
    "we_owe": {"ru": "Наш долг", "uz": "Bizning qarzimiz"},
    "even": {"ru": "Расчёт закрыт", "uz": "Hisob teng"},
    "total_you": {"ru": "Итого ваш долг (по курсу ЦБ)", "uz": "Jami qarzingiz (MB kursi bo‘yicha)"},
    "total_we": {"ru": "Итого наш долг (по курсу ЦБ)", "uz": "Jami qarzimiz (MB kursi bo‘yicha)"},
    "today": {"ru": "СЕГОДНЯ", "uz": "BUGUNGI FAOLIYAT"},
    "nothing": {"ru": "Записей не было", "uz": "Yozuvlar bo‘lmadi"},
    "waiting": {"ru": "Ожидают подтверждения", "uz": "Kutilayotgan tasdiqlar"},
    "pcs": {"ru": "", "uz": " ta"},
    "footer": {"ru": "Надёжный учёт", "uz": "Ishonchli hisob-kitob"},
}


def day_bounds(day) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0, 0), tzinfo=tx.TZ)
    return start, start + timedelta(days=1)


def total_usd(db: Session, bal: dict) -> Decimal | None:
    """Итог в долларах по курсу ЦБ: плюс — клиент должен нам. None — курса нет."""
    rate = rates.latest(db)
    if rate is None or not rate.usd_uzs:
        return None
    usd, uzs = Decimal(bal.get("USD", 0)), Decimal(bal.get("UZS", 0))
    return (usd + uzs / Decimal(rate.usd_uzs)).quantize(Decimal("0.01"))


def owes_us(db: Session, bal: dict) -> bool:
    """Сводку шлём только тем, кто в итоге должен нам: доллары + сумы по курсу ЦБ больше нуля.
    Кому должны мы или кто в расчёте — не пишем. Нет курса — только если нет долга с нашей стороны."""
    total = total_usd(db, bal)
    if total is not None:
        return total > 0
    usd, uzs = Decimal(bal.get("USD", 0)), Decimal(bal.get("UZS", 0))
    return usd >= 0 and uzs >= 0 and (usd > 0 or uzs > 0)


def summary_text(db: Session, c: Client, day) -> str | None:
    """Текст сводки для клиента за день или None, если писать нечего."""
    lang = c.lang if c.lang in ("ru", "uz") else "ru"
    start, end = day_bounds(day)
    events = list(db.scalars(select(HistoryEvent).where(
        HistoryEvent.client_id == c.id, HistoryEvent.ref_type.is_not(None),  # только сделки и деньги
        HistoryEvent.created_at >= start, HistoryEvent.created_at < end,
    ).order_by(HistoryEvent.id)).all())
    bal = ledger.balance(db, c.id)
    if not owes_us(db, bal):
        return None
    T = {k: v[lang] for k, v in _T.items()}
    shop = tx.e(settings.shop_name)
    lines = [f"<b>{shop.upper()}</b>",
             f"📅 {day.strftime('%d.%m.%Y')} | {T['title']}",
             f"👤 {T['client']}: <b>{tx.e(c.name)}</b>",
             "", f"💰 <b>{T['money']}</b>"]
    # плюс — клиент должен нам, минус — мы должны клиенту
    for cur, v in sorted(bal.items()):
        if v > 0:
            lines.append(f"🔴 {T['you_owe']}: <b>{fmt_money(v, cur, lang)}</b>")
        elif v < 0:
            lines.append(f"🟢 {T['we_owe']}: <b>{fmt_money(-v, cur, lang)}</b>")
    if not any(v != 0 for v in bal.values()):
        lines.append(f"⚪ {T['even']}")
    total = total_usd(db, bal)
    if total is not None and total != 0 and Decimal(bal.get("UZS", 0)) != 0:  # только доллары — итог тот же, не повторяем
        label = T["total_you"] if total > 0 else T["total_we"]
        lines.append(f"📊 {label}: <b>{fmt_money(abs(total), 'USD', lang)}</b>")
    lines += ["", f"📋 <b>{T['today']}</b>"]
    if not events:
        lines.append(f"• {T['nothing']}")
    for ev in events:
        text = ev.text_uz if lang == "uz" and ev.text_uz else ev.text
        lines.append(f"• {ev.created_at.astimezone(tx.TZ).strftime('%H:%M')} {tx.e(text)}")
        if ev.comment:
            lines.append(f"   💬 <i>{tx.e(ev.comment)}</i>")
    p = reports.pending(db, c.id)
    waiting = sum(len(x) for x in p.values())
    lines.append(f"⏳ {T['waiting']}: {waiting}{T['pcs']}")
    lines += ["", f"<i>{shop} · {T['footer']}</i>"]
    return "\n".join(lines)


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
