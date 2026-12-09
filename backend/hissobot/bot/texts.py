"""Тексты бота (русский). Пользовательский ввод всегда экранируется."""

import os
from decimal import Decimal
from html import escape
from zoneinfo import ZoneInfo

from hissobot.money import fmt_money, fmt_qty

TZ = ZoneInfo(os.getenv("TZ_NAME", "Asia/Tashkent"))

STATUS = {
    "pending": "⏳ ждёт решения",
    "confirmed": "✅ подтверждена",
    "approved": "✅ подтверждена",
    "rejected": "❌ отклонена",
    "cancelled": "🚫 отменена",
}


def e(x) -> str:
    return escape(str(x)) if x is not None else ""


def when(d) -> str:
    return d.astimezone(TZ).strftime("%d.%m.%Y %H:%M") if d else ""


def balance_line(cur: str, v: Decimal) -> str:
    if v > 0:
        return f"долг {fmt_money(v, cur)}"
    if v < 0:
        return f"переплата (аванс) {fmt_money(-v, cur)}"
    return "0"


def balance_block(balance: dict) -> str:
    return "\n".join(f"  {cur}: <b>{balance_line(cur, Decimal(v))}</b>" for cur, v in sorted(balance.items()))


def items_block(items) -> str:
    return "\n".join(
        f"  • {e(i.product_name)} — {fmt_qty(i.qty)} {e(i.unit)} × {fmt_money(i.unit_price, i.currency)}"
        f" = {fmt_money(i.line_total, i.currency)}"
        for i in items
    )


def comment_line(label: str, text: str | None) -> str:
    return f"\n💬 {label}: <i>{e(text)}</i>" if text else ""


def holdings_block(holdings) -> str:
    if not holdings:
        return "  нет"
    return "\n".join(
        f"  • {e(h.product_name)} — {fmt_qty(h.on_hand)} {e(h.unit)} по {fmt_money(h.unit_price, h.currency)}"
        + (f" (в заявке на возврат {fmt_qty(h.pending_return)})" if h.pending_return else "")
        for h in holdings
    )


def report_text(name: str, rep: dict) -> str:
    p = rep["pending"]
    lines = [f"👤 <b>{e(name)}</b>", "", "💰 Баланс:", balance_block(rep["balance"]), "",
             "📦 Товары на руках:", holdings_block(rep["holdings"])]
    waiting = []
    for t in p["transfers"]:
        waiting.append(f"  • передача №{t.id} — ждёт подтверждения клиента")
    for x in p["payments"]:
        waiting.append(f"  • оплата №{x.id} на {fmt_money(x.amount, x.currency)} — ждёт владельца")
    for r in p["returns"]:
        waiting.append(f"  • возврат №{r.id} — ждёт владельца")
    if waiting:
        lines += ["", "🕓 Ожидают решения:", *waiting]
    return "\n".join(lines)


def history_text(events, limit: int = 15) -> str:
    if not events:
        return "История пока пустая."
    out = ["📜 <b>История</b> (последние записи):"]
    for ev in events[:limit]:
        who = {"owner": "владелец", "client": "клиент"}.get(ev.actor, "")
        out.append(f"\n<b>{when(ev.created_at)}</b> · {who}\n{e(ev.text)}")
        if ev.comment:
            out.append(f"💬 <i>{e(ev.comment)}</i>")
    return "\n".join(out)
