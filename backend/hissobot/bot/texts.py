"""Тексты бота. Пользовательский ввод всегда экранируется. lang — язык клиента (ru/uz)."""

import os
from decimal import Decimal
from html import escape
from zoneinfo import ZoneInfo

from hissobot.bot.i18n import T, t
from hissobot.config import settings
from hissobot.money import fmt_money, fmt_qty
from hissobot.services.transfers import totals_text

TZ = ZoneInfo(os.getenv("TZ_NAME", "Asia/Tashkent"))


def status(s: str, lang: str = "ru") -> str:
    return t(lang, f"st_{s}") if f"st_{s}" in T else s


STATUS = {k: status(k) for k in ("pending", "confirmed", "approved", "rejected", "cancelled")}


def e(x) -> str:
    return escape(str(x)) if x is not None else ""


def when(d) -> str:
    return d.astimezone(TZ).strftime("%d.%m.%Y %H:%M") if d else ""


def balance_line(cur: str, v: Decimal, lang: str = "ru", owner: bool = False) -> str:
    """Баланс: плюс — клиент должен владельцу, минус — владелец должен клиенту."""
    if v > 0:
        return f"{t(lang, 'debt_o' if owner else 'debt')} {fmt_money(v, cur, lang)}"
    if v < 0:
        return f"{t(lang, 'owes_o' if owner else 'prepaid')} {fmt_money(-v, cur, lang)}"
    return "0"


def balance_block(balance: dict, lang: str = "ru", owner: bool = False) -> str:
    return "\n".join(f"  {cur}: <b>{balance_line(cur, Decimal(v), lang, owner)}</b>"
                     for cur, v in sorted(balance.items()))


def items_block(items, lang: str = "ru") -> str:
    return "\n".join(
        f"  • {e(i.product_name)} — {fmt_qty(i.qty)} {e(i.unit)} × {fmt_money(i.unit_price, i.currency, lang)}"
        f" = {fmt_money(i.line_total, i.currency, lang)}"
        for i in items
    )


def comment_line(label: str, text: str | None) -> str:
    return f"\n💬 {label}: <i>{e(text)}</i>" if text else ""


def holdings_block(holdings, lang: str = "ru") -> str:
    if not holdings:
        return t(lang, "none")
    return "\n".join(
        f"  • {e(h.product_name)} — {fmt_qty(h.on_hand)} {e(h.unit)} {t(lang, 'at_price')} "
        f"{fmt_money(h.unit_price, h.currency, lang)}"
        + (f" ({t(lang, 'in_return')} {fmt_qty(h.pending_return)})" if h.pending_return else "")
        for h in holdings
    )


SEP = "─────────────"

_KIND = {  # название записи в списке «ждут подтверждения»
    "out": {"ru": "📦 Передача товара", "uz": "📦 Tovar berish"},
    "in": {"ru": "🛒 Покупка товара", "uz": "🛒 Xarid"},
    "payment": {"ru": "💵 Оплата", "uz": "💵 To‘lov"},
    "payout": {"ru": "💸 Выдача денег", "uz": "💸 Pul berish"},
    "return": {"ru": "↩️ Возврат", "uz": "↩️ Qaytarish"},
}
_WHO = {  # кого ждёт запись: (для клиента, для владельца)
    "client": ({"ru": "ждёт вашего подтверждения", "uz": "sizning tasdig‘ingizni kutmoqda"}, "ждёт клиента"),
    "owner": ({"ru": "ждёт подтверждения", "uz": "tasdiq kutilmoqda"}, "ждёт вас"),
}


def report_text(name: str, rep: dict, lang: str = "ru", owner: bool = False) -> str:
    """Баланс и то, что ждёт подтверждения. Товары на руках не показываем."""
    lng = "ru" if owner else lang
    p = rep["pending"]
    rows = []  # (вид, номер, сумма, кого ждём)
    for x in p["transfers"]:
        rows.append((x.direction, x.id, totals_text(x.items, lng), x.awaiting))
    for x in p.get("payouts", []):
        rows.append(("payout", x.id, fmt_money(x.amount, x.currency, lng), "owner" if x.created_by == "client" else "client"))
    for x in p["payments"]:
        rows.append(("payment", x.id, fmt_money(x.amount, x.currency, lng), "owner"))
    for x in p["returns"]:
        rows.append(("return", x.id, totals_text(x.items, lng), "owner"))

    bal_title = "💰 <b>Баланс</b>" if lng == "ru" else "💰 <b>Balans</b>"
    lines = [] if owner else [f"🔋 <b>{e(settings.shop_name)}</b>"]
    lines += [f"👤 <b>{e(name)}</b>", SEP, bal_title, balance_block(rep["balance"], lng, owner)]
    wait_title = "⏳ <b>Ожидают подтверждения:</b>" if lng == "ru" else "⏳ <b>Tasdiqlanishi kutilayotgan:</b>"
    lines += [SEP, wait_title]
    if not rows:
        lines.append("  нет" if lng == "ru" else "  yo‘q")
    for kind, rid, amount, who in rows:
        status = _WHO[who][1] if owner else _WHO[who][0][lng].format(shop=e(settings.shop_name))
        lines.append(f"\n{_KIND[kind][lng]} №{rid}\n  <b>{amount}</b> · <i>{status}</i>")
    return "\n".join(lines)


def history_text(events, limit: int = 15, lang: str = "ru") -> str:
    if not events:
        return t(lang, "history_empty")
    out = [t(lang, "history_title")]
    for ev in events[:limit]:
        who = t(lang, f"actor_{ev.actor}") if ev.actor in ("owner", "client") else ""
        text = ev.text_uz if lang == "uz" and ev.text_uz else ev.text
        out.append(f"\n<b>{when(ev.created_at)}</b> · {who}\n{e(text)}")
        if ev.comment:
            out.append(f"💬 <i>{e(ev.comment)}</i>")
    return "\n".join(out)
