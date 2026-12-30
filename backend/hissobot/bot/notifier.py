"""Отправка уведомлений в Telegram после событий."""

import asyncio
import logging
from decimal import Decimal

from aiogram import Bot
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup

from hissobot.bot import texts as tx
from hissobot.bot.i18n import t as tr
from hissobot.db import SessionLocal
from hissobot.models import Client, LoginRequest, Owner
from hissobot.money import fmt_money
from hissobot.services import auth, ledger, payments, payouts, returns, transfers
from hissobot.services.notify import Notifier
from hissobot.services.transfers import totals_text

log = logging.getLogger(__name__)


def kb(*rows: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows]
    )


def _db(fn):
    with SessionLocal() as db:
        return fn(db)


async def in_db(fn):
    return await asyncio.to_thread(_db, fn)


# ---- тексты заявок (используются и в уведомлениях, и в списках бота) ----

def transfer_for_client(db, t, lang: str = "ru") -> str:
    return tr(lang, "purchase_new" if t.direction == "in" else "transfer_new", id=t.id, items=tx.items_block(t.items, lang), total=totals_text(t.items, lang),
              comment=tx.comment_line(tr(lang, "label_owner_comment"), t.owner_comment))


def transfer_buttons(t, lang: str = "ru"):
    yes = "btn_gave" if t.direction == "in" else "btn_received"
    return kb([(tr(lang, yes), f"t:ok:{t.id}"), (tr(lang, "btn_comment"), f"cm:transfer:{t.id}")])


def transfer_for_owner(db, t) -> str:
    """Сделка, которую клиент изменил и которую теперь подтверждает владелец."""
    c = db.get(Client, t.client_id)
    if t.created_by == "client":
        if t.direction == "in":
            head = f"📥 <b>Клиент {tx.e(c.name)} отдал вам товар — покупка №{t.id}</b>"
            tail = "Подтвердите, что получили товар. Сумма уменьшит долг клиента (или вы будете должны ему)."
        else:
            head = f"📤 <b>Клиент {tx.e(c.name)} пишет, что получил от вас товар — передача №{t.id}</b>"
            tail = "Подтвердите, если отдавали. Сумма увеличит долг клиента."
        return (f"{head}\n\n{tx.items_block(t.items)}\n\nИтого: <b>{totals_text(t.items)}</b>"
                f"{tx.comment_line('Комментарий клиента', t.client_comment)}\n\n{tail}")
    what = "Покупка" if t.direction == "in" else "Передача"
    return (f"✏️ <b>Клиент {tx.e(c.name)} изменил: {what.lower()} №{t.id}</b>\n\n{tx.items_block(t.items)}\n\n"
            f"Итого: <b>{totals_text(t.items)}</b>\n\nПодтвердите новую версию или отклоните сделку.")


def payout_for_owner(db, p) -> str:
    """«Получил деньги», которое записал клиент."""
    c = db.get(Client, p.client_id)
    return (f"📥 <b>Клиент {tx.e(c.name)} пишет, что получил от вас {fmt_money(p.amount, p.currency)}</b> (№{p.id})"
            f"{tx.comment_line('Комментарий клиента', p.client_comment)}\n\n"
            f"Подтвердите, если отдавали. Сумма увеличит долг клиента (или уменьшит ваш долг перед ним).")


def owner_payout_buttons(p):
    return kb([("✅ Подтвердить", f"po:ok:{p.id}"), ("❌ Отклонить", f"po:no:{p.id}")])


def owner_transfer_buttons(t):
    return kb([("✅ Подтвердить", f"ot:ok:{t.id}"), ("❌ Отклонить", f"ot:no:{t.id}")])


def payout_for_client(p, lang: str = "ru") -> str:
    return tr(lang, "payout_new", id=p.id, amount=fmt_money(p.amount, p.currency, lang),
              comment=tx.comment_line(tr(lang, "label_owner_comment"), p.owner_comment))


def payout_buttons(p, lang: str = "ru"):
    return kb([(tr(lang, "btn_got_money"), f"o:ok:{p.id}"), (tr(lang, "btn_comment"), f"cm:payout:{p.id}")])


def _lang(c) -> str:
    return (c.lang if c is not None else None) or "ru"


def payment_for_owner(db, p) -> str:
    c = db.get(Client, p.client_id)
    bal = ledger.balance(db, p.client_id)[p.currency]
    text = (f"💵 <b>Заявка на оплату №{p.id}</b>\nКлиент: <b>{tx.e(c.name)}</b>\n"
            f"Сумма: <b>{fmt_money(p.amount, p.currency)}</b>\n"
            f"Сейчас по {p.currency}: {tx.balance_line(p.currency, bal, owner=True)}"
            f"{tx.comment_line('Комментарий клиента', p.client_comment)}")
    if Decimal(p.amount) > bal:
        over = Decimal(p.amount) - max(bal, Decimal(0))
        text += f"\n\n⚠️ Сумма больше долга. Если подтвердить, будет переплата {fmt_money(over, p.currency)}."
    return text


def return_for_owner(db, r) -> str:
    c = db.get(Client, r.client_id)
    lines = "\n".join(
        f"  • {tx.e(i.transfer_item.product_name)} — {tx.fmt_qty(i.qty)} {tx.e(i.transfer_item.unit)} × "
        f"{fmt_money(i.unit_price, i.currency)} (цена из передачи №{i.transfer_item.transfer_id})"
        for i in r.items
    )
    return (f"↩️ <b>Заявка на возврат №{r.id}</b>\nКлиент: <b>{tx.e(c.name)}</b>\n\n{lines}\n\n"
            f"К уменьшению долга: <b>{totals_text(r.items)}</b>"
            f"{tx.comment_line('Комментарий клиента', r.client_comment)}")


def _with_balance(db, c, head: str, lang: str) -> str:
    """Сообщение клиенту + остаток между нами + подсказка про комментарий."""
    return (f"{head}\n\n{tr(lang, 'between_us')}\n{tx.balance_block(ledger.balance(db, c.id), lang)}"
            f"\n\n<i>{tr(lang, 'comment_hint')}</i>")


class TelegramNotifier(Notifier):
    def __init__(self, bot: Bot):
        self.bot = bot

    async def _send(self, chat_id: int | None, text: str, markup=None) -> None:
        if not chat_id:
            return
        try:
            await self.bot.send_message(chat_id, text, reply_markup=markup)
        except Exception:
            log.warning("Не удалось отправить сообщение в чат %s", chat_id, exc_info=True)

    async def _owners(self, text: str, markup=None) -> None:
        ids = await in_db(lambda db: [o.telegram_id for o in auth.owners(db)])
        for chat_id in ids:
            await self._send(chat_id, text, markup)

    async def transfer_created(self, transfer_id: int) -> None:
        """Владелец записал передачу/покупку — она уже проведена. Клиенту: что, сколько, остаток и кнопка комментария."""
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            lang = _lang(c)
            if t.status == "pending":  # старый порядок — с подтверждением
                return c.telegram_id, transfer_for_client(db, t, lang), transfer_buttons(t, lang)
            head = tr(lang, "purchase_done" if t.direction == "in" else "transfer_done", id=t.id,
                      items=tx.items_block(t.items, lang), total=totals_text(t.items, lang),
                      comment=tx.comment_line(tr(lang, "label_owner_comment"), t.owner_comment))
            return c.telegram_id, _with_balance(db, c, head, lang), kb([(tr(lang, "btn_comment"), f"cm:transfer:{t.id}")])

        chat, text, markup = await in_db(build)
        await self._send(chat, text, markup)

    async def transfer_decided(self, transfer_id: int) -> None:
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            ok = t.status == "confirmed"
            if t.direction == "in":
                verb = "✅ подтвердил, что отдал вам товар —" if ok else "❌ отклонил"
                what = f"покупка №{t.id}"
            else:
                verb = "✅ подтвердил получение" if ok else "❌ отказался от"
                what = f"передачи №{t.id}"
            text = (f"Клиент <b>{tx.e(c.name)}</b> {verb} {what} на {totals_text(t.items)}"
                    f"{tx.comment_line('Комментарий клиента', t.client_comment)}")
            if ok:
                text += f"\n\nБаланс клиента:\n{tx.balance_block(ledger.balance(db, c.id), owner=True)}"
            return text

        await self._owners(await in_db(build))

    async def transfer_cancelled(self, transfer_id: int) -> None:
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            return c.telegram_id, tr(_lang(c), "purchase_cancelled" if t.direction == "in" else "transfer_cancelled",
                                     id=t.id)

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def payment_created(self, payment_id: int) -> None:
        text = await in_db(lambda db: payment_for_owner(db, payments.get(db, payment_id)))
        await self._owners(text, kb([("✅ Подтвердить", f"p:ok:{payment_id}"), ("❌ Отклонить", f"p:no:{payment_id}")]))

    async def payment_decided(self, payment_id: int) -> None:
        def build(db):
            p = payments.get(db, payment_id)
            c = db.get(Client, p.client_id)
            lang = _lang(c)
            amount = fmt_money(p.amount, p.currency, lang)
            key = "pay_recorded" if p.created_by == "owner" else (
                "pay_approved" if p.status == "approved" else "pay_rejected")
            head = tr(lang, key, amount=amount, id=p.id)
            markup = kb([(tr(lang, "btn_comment"), f"cm:payment:{p.id}")]) if p.created_by == "owner" else None
            return c.telegram_id, (f"{head}{tx.comment_line(tr(lang, 'label_owner_comment'), p.owner_comment)}\n\n"
                                   f"{tr(lang, 'between_us' if p.created_by == 'owner' else 'your_balance')}\n"
                                   f"{tx.balance_block(ledger.balance(db, c.id), lang)}"), markup

        chat, text, markup = await in_db(build)
        await self._send(chat, text, markup)

    async def return_created(self, return_id: int) -> None:
        text = await in_db(lambda db: return_for_owner(db, returns.get(db, return_id)))
        await self._owners(text, kb([("✅ Принять", f"r:ok:{return_id}"), ("❌ Отклонить", f"r:no:{return_id}")]))

    async def return_decided(self, return_id: int) -> None:
        def build(db):
            r = returns.get(db, return_id)
            c = db.get(Client, r.client_id)
            lang = _lang(c)
            key = "return_approved" if r.status == "approved" else "return_rejected"
            return c.telegram_id, (f"{tr(lang, key, id=r.id, what=tx.e(returns.describe(r)))}"
                                   f"{tx.comment_line(tr(lang, 'label_owner_comment'), r.owner_comment)}\n\n"
                                   f"{tr(lang, 'your_balance')}\n{tx.balance_block(ledger.balance(db, c.id), lang)}")

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def payment_edited(self, payment_id: int) -> None:
        text = await in_db(lambda db: payment_for_owner(db, payments.get(db, payment_id)))
        await self._owners("✏️ <b>Клиент изменил заявку</b>\n\n" + text,
                           kb([("✅ Подтвердить", f"p:ok:{payment_id}"), ("❌ Отклонить", f"p:no:{payment_id}")]))

    async def return_edited(self, return_id: int) -> None:
        text = await in_db(lambda db: return_for_owner(db, returns.get(db, return_id)))
        await self._owners("✏️ <b>Клиент изменил заявку</b>\n\n" + text,
                           kb([("✅ Принять", f"r:ok:{return_id}"), ("❌ Отклонить", f"r:no:{return_id}")]))

    async def client_gave_goods(self, transfer_id: int) -> None:
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            return transfer_for_owner(db, t), owner_transfer_buttons(t)

        text, markup = await in_db(build)
        await self._owners(text, markup)

    async def client_took_money(self, payout_id: int) -> None:
        def build(db):
            p = payouts.get(db, payout_id)
            return payout_for_owner(db, p), owner_payout_buttons(p)

        text, markup = await in_db(build)
        await self._owners(text, markup)

    async def payout_owner_decided(self, payout_id: int) -> None:
        def build(db):
            p = payouts.get(db, payout_id)
            c = db.get(Client, p.client_id)
            lang = _lang(c)
            key = "owner_gave_money" if p.status == "confirmed" else "owner_not_gave_money"
            return c.telegram_id, (f"{tr(lang, key, id=p.id, amount=fmt_money(p.amount, p.currency, lang))}"
                                   f"{tx.comment_line(tr(lang, 'label_owner_comment'), p.owner_comment)}\n\n"
                                   f"{tr(lang, 'your_balance')}\n{tx.balance_block(ledger.balance(db, c.id), lang)}")

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def corrected(self, ref: str) -> None:
        ref_type, rid = ref.split(":")

        def build(db):
            from sqlalchemy import select
            from hissobot.models import HistoryEvent
            e = db.scalars(select(HistoryEvent).where(HistoryEvent.ref_type == ref_type, HistoryEvent.ref_id == int(rid),
                                                      HistoryEvent.kind.like("%_corrected"))
                           .order_by(HistoryEvent.id.desc())).first()
            if e is None:
                return None, ""
            c = db.get(Client, e.client_id)
            lang = _lang(c)
            text = e.text_uz if lang == "uz" and e.text_uz else e.text
            return c.telegram_id, (f"✏️ {tx.e(text)}{tx.comment_line(tr(lang, 'label_owner_comment'), e.comment)}\n\n"
                                   f"{tr(lang, 'your_balance')}\n{tx.balance_block(ledger.balance(db, c.id), lang)}")

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def backup_now(self, _: object = None) -> None:
        from hissobot.bot.backup_job import send_backup
        await send_backup(self.bot)

    async def receipt_added(self, ref: str) -> None:
        """Владелец приложил фото чека — отправляем его клиенту."""
        ref_type, rid = ref.split(":")

        def build(db):
            from hissobot.services import receipts
            r = receipts._get(db, ref_type, int(rid))
            c = db.get(Client, r.client_id)
            lang = _lang(c)
            what = {"payment": {"ru": "Оплата", "uz": "To‘lov"}, "payout": {"ru": "Выдача денег", "uz": "Pul berish"}}[ref_type][lang]
            caption = f"🧾 {'Чек' if lang == 'ru' else 'Chek'}: {what} №{r.id} · <b>{fmt_money(r.amount, r.currency, lang)}</b>"
            return c.telegram_id, receipts.path(db, ref_type, int(rid)), caption

        try:
            chat, path, caption = await in_db(build)
        except Exception:
            log.exception("Чек не найден: %s", ref)
            return
        if not chat:
            return
        try:
            await self.bot.send_photo(chat, FSInputFile(path), caption=caption)
        except Exception:
            log.exception("Не удалось отправить чек клиенту")

    async def client_receipt_added(self, ref: str) -> None:
        """Клиент приложил чек к своей оплате в мини-приложении — отправляем его владельцу."""
        ref_type, rid = ref.split(":")

        def build(db):
            from hissobot.services import receipts
            r = receipts._get(db, ref_type, int(rid))
            c = db.get(Client, r.client_id)
            caption = f"🧾 Чек от клиента <b>{tx.e(c.name)}</b>: оплата №{r.id} · <b>{fmt_money(r.amount, r.currency)}</b>"
            return [o.telegram_id for o in auth.owners(db)], receipts.path(db, ref_type, int(rid)), caption

        try:
            chats, path, caption = await in_db(build)
        except Exception:
            log.exception("Чек не найден: %s", ref)
            return
        for chat in chats:
            try:
                await self.bot.send_photo(chat, FSInputFile(path), caption=caption)
            except Exception:
                log.exception("Не удалось отправить чек владельцу")

    async def transfer_edited(self, transfer_id: int) -> None:
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            if t.awaiting == "owner":
                return None, transfer_for_owner(db, t), owner_transfer_buttons(t)
            lang = _lang(c)
            return c.telegram_id, tr(lang, "owner_edited", text=transfer_for_client(db, t, lang)), transfer_buttons(t, lang)

        chat, text, markup = await in_db(build)
        if chat is None:
            await self._owners(text, markup)
        else:
            await self._send(chat, text, markup)

    async def transfer_owner_decided(self, transfer_id: int) -> None:
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            lang = _lang(c)
            name = ("Покупка" if t.direction == "in" else "Передача") if lang == "ru" else (
                "Xarid" if t.direction == "in" else "Tovar berish")
            name = f"{name} №{t.id}"
            if t.created_by == "client":
                if t.direction == "in":
                    key = "owner_got_goods" if t.status == "confirmed" else "owner_not_got_goods"
                else:
                    key = "owner_gave_goods" if t.status == "confirmed" else "owner_not_gave_goods"
                text = tr(lang, key, name=name, total=totals_text(t.items, lang))
            elif t.status == "confirmed":
                text = tr(lang, "owner_confirmed_edit", name=name, total=totals_text(t.items, lang))
            else:
                text = tr(lang, "owner_rejected_edit", name=name)
            return c.telegram_id, (f"{text}\n\n{tr(lang, 'your_balance')}\n"
                                   f"{tx.balance_block(ledger.balance(db, c.id), lang)}")

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def payout_created(self, payout_id: int) -> None:
        def build(db):
            p = payouts.get(db, payout_id)
            c = db.get(Client, p.client_id)
            lang = _lang(c)
            if p.status == "pending":
                return c.telegram_id, payout_for_client(p, lang), payout_buttons(p, lang)
            head = tr(lang, "payout_done", id=p.id, amount=fmt_money(p.amount, p.currency, lang),
                      comment=tx.comment_line(tr(lang, "label_owner_comment"), p.owner_comment))
            return c.telegram_id, _with_balance(db, c, head, lang), kb([(tr(lang, "btn_comment"), f"cm:payout:{p.id}")])

        chat, text, markup = await in_db(build)
        await self._send(chat, text, markup)

    async def payout_edited(self, payout_id: int) -> None:
        def build(db):
            p = payouts.get(db, payout_id)
            c = db.get(Client, p.client_id)
            lang = _lang(c)
            return c.telegram_id, tr(lang, "owner_edited", text=payout_for_client(p, lang)), payout_buttons(p, lang)

        chat, text, markup = await in_db(build)
        await self._send(chat, text, markup)

    async def payout_decided(self, payout_id: int) -> None:
        def build(db):
            p = payouts.get(db, payout_id)
            c = db.get(Client, p.client_id)
            amount = fmt_money(p.amount, p.currency)
            if p.status == "confirmed":
                head = f"✅ Клиент <b>{tx.e(c.name)}</b> подтвердил, что получил от вас {amount} (№{p.id})"
            else:
                head = (f"❌ Клиент <b>{tx.e(c.name)}</b> не подтвердил, что получил от вас {amount} (№{p.id}). "
                        "Баланс не изменился")
            return (f"{head}{tx.comment_line('Комментарий клиента', p.client_comment)}\n\n"
                    f"Баланс клиента:\n{tx.balance_block(ledger.balance(db, c.id), owner=True)}")

        await self._owners(await in_db(build))

    async def payout_cancelled(self, payout_id: int) -> None:
        def build(db):
            p = payouts.get(db, payout_id)
            c = db.get(Client, p.client_id)
            lang = _lang(c)
            return c.telegram_id, tr(lang, "payout_cancelled", id=p.id, amount=fmt_money(p.amount, p.currency, lang))

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def login_requested(self, request_id: str) -> None:
        def build(db):
            req = db.get(LoginRequest, request_id)
            o = db.get(Owner, req.owner_id)
            return o.telegram_id, (f"🔐 <b>Вход в приложение</b>\nУстройство: {tx.e(req.device or 'неизвестно')}\n"
                                   f"IP: {tx.e(req.ip)}\n\nЕсли это не вы — нажмите «Запретить».")

        chat, text = await in_db(build)
        await self._send(chat, text, kb([("✅ Разрешить", f"lg:ok:{request_id}"), ("⛔ Запретить", f"lg:no:{request_id}")]))

    async def comment_added(self, ref: str) -> None:
        kind, sid = ref.split(":")
        rid = int(sid)

        def build(db):
            if kind == "transfer":
                t = transfers.get_transfer(db, rid)
                c = db.get(Client, t.client_id)
                what = "покупке" if t.direction == "in" else "передаче"
                return None, f"💬 Клиент <b>{tx.e(c.name)}</b> о {what} №{t.id}: <i>{tx.e(t.client_comment)}</i>"
            if kind.startswith("client_"):  # комментарий клиента без решения
                ref, cid_ = kind[7:], None
                ev_text = {"transfer": "сделке", "payout": "выдаче денег", "payment": "оплате"}[ref]
                obj = (transfers.get_transfer(db, rid) if ref == "transfer" else
                       payouts.get(db, rid) if ref == "payout" else payments.get(db, rid))
                c = db.get(Client, obj.client_id)
                from hissobot.services.reports import history
                last = next((e.comment for e in history(db, c.id, 20) if e.ref_type == ref and e.ref_id == rid
                             and e.kind == f"{ref}_client_comment"), "")
                return cid_, f"💬 Клиент <b>{tx.e(c.name)}</b> о {ev_text} №{rid}: <i>{tx.e(last)}</i>"
            if kind == "payout":
                p = payouts.get(db, rid)
                c = db.get(Client, p.client_id)
                return None, (f"💬 Клиент <b>{tx.e(c.name)}</b> о выдаче денег №{p.id}: "
                              f"<i>{tx.e(p.client_comment)}</i>")
            obj = payments.get(db, rid) if kind == "payment" else returns.get(db, rid)
            c = db.get(Client, obj.client_id)
            lang = _lang(c)
            what = tr(lang, "what_payment" if kind == "payment" else "what_return")
            return c.telegram_id, tr(lang, "owner_comment_to", what=what, id=rid, text=tx.e(obj.owner_comment))

        chat, text = await in_db(build)
        if chat is None:
            await self._owners(text)
        else:
            await self._send(chat, text)
