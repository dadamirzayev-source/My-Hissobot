"""Отправка уведомлений в Telegram после событий."""

import asyncio
import logging
from decimal import Decimal

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from hissobot.bot import texts as tx
from hissobot.db import SessionLocal
from hissobot.models import Client, LoginRequest, Owner
from hissobot.money import fmt_money
from hissobot.services import auth, ledger, payments, returns, transfers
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

def transfer_for_client(db, t) -> str:
    return (f"📦 <b>Новая передача №{t.id}</b>\n\n{tx.items_block(t.items)}\n\n"
            f"Итого: <b>{totals_text(t.items)}</b>{tx.comment_line('Комментарий владельца', t.owner_comment)}\n\n"
            "Подтвердите, что получили товар. Долг изменится только после подтверждения.")


def payment_for_owner(db, p) -> str:
    c = db.get(Client, p.client_id)
    bal = ledger.balance(db, p.client_id)[p.currency]
    text = (f"💵 <b>Заявка на оплату №{p.id}</b>\nКлиент: <b>{tx.e(c.name)}</b>\n"
            f"Сумма: <b>{fmt_money(p.amount, p.currency)}</b>\n"
            f"Сейчас по {p.currency}: {tx.balance_line(p.currency, bal)}"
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
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            return c.telegram_id, transfer_for_client(db, t)

        chat, text = await in_db(build)
        await self._send(chat, text, kb([("✅ Получил", f"t:ok:{transfer_id}"), ("❌ Отказаться", f"t:no:{transfer_id}")]))

    async def transfer_decided(self, transfer_id: int) -> None:
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            verb = "✅ подтвердил получение" if t.status == "confirmed" else "❌ отказался от"
            return (f"Клиент <b>{tx.e(c.name)}</b> {verb} передачи №{t.id} на {totals_text(t.items)}"
                    f"{tx.comment_line('Комментарий клиента', t.client_comment)}")

        await self._owners(await in_db(build))

    async def transfer_cancelled(self, transfer_id: int) -> None:
        def build(db):
            t = transfers.get_transfer(db, transfer_id)
            c = db.get(Client, t.client_id)
            return c.telegram_id, f"🚫 Владелец отменил передачу №{t.id}. Подтверждать её не нужно."

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def payment_created(self, payment_id: int) -> None:
        text = await in_db(lambda db: payment_for_owner(db, payments.get(db, payment_id)))
        await self._owners(text, kb([("✅ Подтвердить", f"p:ok:{payment_id}"), ("❌ Отклонить", f"p:no:{payment_id}")]))

    async def payment_decided(self, payment_id: int) -> None:
        def build(db):
            p = payments.get(db, payment_id)
            c = db.get(Client, p.client_id)
            if p.created_by == "owner":
                head = f"💵 Владелец записал вашу оплату {fmt_money(p.amount, p.currency)}"
            else:
                if p.status == "approved":
                    head = f"✅ Владелец подтвердил оплату {fmt_money(p.amount, p.currency)} (заявка №{p.id})"
                else:
                    head = (f"❌ Владелец отклонил оплату {fmt_money(p.amount, p.currency)} (заявка №{p.id}). "
                            "Заявка закрыта, баланс не изменился")
            return c.telegram_id, (f"{head}{tx.comment_line('Комментарий владельца', p.owner_comment)}\n\n"
                                   f"Ваш баланс:\n{tx.balance_block(ledger.balance(db, c.id))}")

        chat, text = await in_db(build)
        await self._send(chat, text)

    async def return_created(self, return_id: int) -> None:
        text = await in_db(lambda db: return_for_owner(db, returns.get(db, return_id)))
        await self._owners(text, kb([("✅ Принять", f"r:ok:{return_id}"), ("❌ Отклонить", f"r:no:{return_id}")]))

    async def return_decided(self, return_id: int) -> None:
        def build(db):
            r = returns.get(db, return_id)
            c = db.get(Client, r.client_id)
            verb = "✅ Владелец принял" if r.status == "approved" else "❌ Владелец отклонил"
            tail = "" if r.status == "approved" else ". Заявка закрыта, товар остаётся у вас"
            return c.telegram_id, (f"{verb} возврат №{r.id}: {returns.describe(r)}{tail}"
                                   f"{tx.comment_line('Комментарий владельца', r.owner_comment)}\n\n"
                                   f"Ваш баланс:\n{tx.balance_block(ledger.balance(db, c.id))}")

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
                return None, f"💬 Клиент <b>{tx.e(c.name)}</b> о передаче №{t.id}: <i>{tx.e(t.client_comment)}</i>"
            obj = payments.get(db, rid) if kind == "payment" else returns.get(db, rid)
            c = db.get(Client, obj.client_id)
            what = "оплате" if kind == "payment" else "возврату"
            return c.telegram_id, f"💬 Комментарий владельца к {what} №{rid}: <i>{tx.e(obj.owner_comment)}</i>"

        chat, text = await in_db(build)
        if chat is None:
            await self._owners(text)
        else:
            await self._send(chat, text)
