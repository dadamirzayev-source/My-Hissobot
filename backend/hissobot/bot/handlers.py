"""Telegram-бот: меню владельца и меню клиента."""

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, KeyboardButton, Message, ReplyKeyboardMarkup

from hissobot.bot import texts as tx
from hissobot.bot.i18n import both, t
from hissobot.bot.notifier import (
    TelegramNotifier,
    in_db,
    kb,
    owner_payout_buttons,
    owner_transfer_buttons,
    payout_for_owner,
    payment_for_owner,
    payout_buttons,
    payout_for_client,
    return_for_owner,
    transfer_buttons,
    transfer_for_client,
    transfer_for_owner,
)
from hissobot.config import settings
from hissobot.errors import DomainError
from hissobot.models import Client, Payout
from hissobot.money import fmt_money, fmt_qty
from hissobot.services import auth, clients, ledger, payments, payouts, reports, returns, stock, transfers
from hissobot.services.comments import add_client_comment, add_decision_comment
from hissobot.services.holdings import client_holdings
from hissobot.services.transfers import totals_text
from hissobot.services.notify import Notifier

# кнопки клиента (на двух языках)
C_BAL, C_GOODS, C_HIST = both("btn_balance"), both("btn_goods"), both("btn_history")
C_PAY, C_RET, C_REQ, C_LANG = both("btn_pay"), both("btn_return"), both("btn_requests"), both("btn_lang")
C_GIVE, C_TAKE = both("btn_give"), both("btn_take")  # старые кнопки (товары, возврат, заявки, оплатил) убраны из меню, но ещё работают
# кнопки владельца
O_REQ, O_CLIENTS, O_STOCK, O_PASS = "🔔 Заявки", "👥 Клиенты", "📦 Склад", "🔑 Сменить пароль"
BUTTONS = C_GIVE | C_TAKE | C_BAL | C_GOODS | C_HIST | C_PAY | C_RET | C_REQ | C_LANG | {O_REQ, O_CLIENTS, O_STOCK, O_PASS}


def client_menu(lang: str | None) -> ReplyKeyboardMarkup:
    b = lambda key: KeyboardButton(text=t(lang, key))  # noqa: E731
    return ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
        [b("btn_give"), b("btn_take")],
        [b("btn_balance"), b("btn_history")],
        [b("btn_lang")],
    ])


LANG_KB = kb([("🇷🇺 Русский", "lang:ru"), ("🇺🇿 O‘zbekcha", "lang:uz")])


def skip_kb(lang=None):
    return kb([(t(lang, "btn_skip"), "skip")], [(t(lang, "btn_cancel"), "cancel")])


def cancel_kb(lang=None):
    return kb([(t(lang, "btn_cancel"), "cancel")])
OWNER_MENU = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text=O_REQ)], [KeyboardButton(text=O_CLIENTS), KeyboardButton(text=O_STOCK)],
    [KeyboardButton(text=O_PASS)],
])


class Flow(StatesGroup):
    comment = State()
    pay_amount = State()
    ret_qty = State()
    edit_pay = State()
    give_name = State()
    give_qty = State()
    give_price = State()
    take_amount = State()
    edit_ret = State()
    new_password = State()


async def who3(tg_id: int) -> tuple[str | None, int | None, str]:
    """('owner', None, 'ru') | ('client', client_id, язык) | (None, None, 'ru')"""
    def f(db):
        if auth.is_owner(db, tg_id):
            return "owner", None, "ru"
        c = clients.client_by_telegram(db, tg_id)
        return ("client", c.id, c.lang or "ru") if c else (None, None, "ru")

    return await in_db(f)


async def who(tg_id: int) -> tuple[str | None, int | None]:
    role, cid, _ = await who3(tg_id)
    return role, cid


NOT_LINKED = (f"🔋 <b>{tx.e(settings.shop_name)}</b>\n\n"
              "Здравствуйте! Этот бот ведёт учёт товара и оплат.\n"
              "Чтобы подключиться, откройте ссылку-приглашение, которую вам прислали.\n\n"
              "Assalomu alaykum! Ulanish uchun sizga yuborilgan taklif havolasini oching.")


def build(token: str, notifier: Notifier | None = None) -> tuple[Bot, Dispatcher, Notifier]:
    bot = Bot(token, default=DefaultBotProperties(parse_mode="HTML"))
    notifier = notifier or TelegramNotifier(bot)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(make_router(notifier))
    return bot, dp, notifier


def make_router(notifier: Notifier) -> Router:  # noqa: C901 — один файл со всеми сценариями проще читать
    r = Router()

    # ---------- старт и приглашение ----------

    @r.message(CommandStart())
    async def start(m: Message, command: CommandObject, state: FSMContext):
        await state.clear()
        arg = (command.args or "").strip()
        if arg.startswith("inv_"):
            try:
                c = await in_db(lambda db: clients.redeem_invite(db, arg[4:], m.from_user.id, m.from_user.username))
            except DomainError as err:
                await m.answer(f"⚠️ {tx.e(err.message)}")
                return
            if c.lang:
                await m.answer(t(c.lang, "welcome", name=tx.e(c.name), shop=tx.e(settings.shop_name)), reply_markup=client_menu(c.lang))
            else:  # первый вход — сначала язык
                await m.answer(t("ru", "choose_lang"), reply_markup=LANG_KB)
            return
        role, cid, lang = await who3(m.from_user.id)
        if role == "owner":
            await m.answer("Меню владельца. Здесь приходят заявки на оплату и возврат.", reply_markup=OWNER_MENU)
        elif role == "client":
            raw = await in_db(lambda db: db.get(Client, cid).lang)
            if raw is None:  # подключился до появления выбора языка — спросим сейчас
                await m.answer(t("ru", "choose_lang"), reply_markup=LANG_KB)
                return
            await m.answer(t(lang, "main_menu"), reply_markup=client_menu(lang))
        else:
            await m.answer(NOT_LINKED)

    # ---------- язык клиента ----------

    @r.message(F.text.in_(C_LANG))
    async def c_lang(m: Message, state: FSMContext):
        await state.clear()
        await m.answer(t("ru", "choose_lang"), reply_markup=LANG_KB)

    @r.callback_query(F.data.regexp(r"^lang:(ru|uz)$"))
    async def c_lang_set(cb: CallbackQuery, state: FSMContext):
        role, cid = await who(cb.from_user.id)
        if role != "client":
            await cb.answer("Нет доступа / Ruxsat yo‘q", show_alert=True)
            return
        lang = cb.data[5:]

        def f(db):
            first_time = db.get(Client, cid).lang is None
            return clients.set_lang(db, cid, lang), first_time

        c, first = await in_db(f)
        await cb.answer()
        await cb.message.edit_reply_markup(reply_markup=None)
        await cb.message.answer(t(lang, "welcome", name=tx.e(c.name), shop=tx.e(settings.shop_name)) if first else t(lang, "lang_set"),
                                reply_markup=client_menu(lang))

    # ---------- общий шаг «комментарий» ----------

    async def ask_comment(target: Message | CallbackQuery, state: FSMContext, action: str, lang="ru", **data):
        msg = target.message if isinstance(target, CallbackQuery) else target
        await state.set_state(Flow.comment)
        await state.update_data(action=action, **data)
        await msg.answer(t(lang, "ask_comment"), reply_markup=skip_kb(lang))

    @r.callback_query(F.data == "cancel")
    async def cancel(cb: CallbackQuery, state: FSMContext):
        await state.clear()
        _, _, lang = await who3(cb.from_user.id)
        await cb.message.edit_text(t(lang, "cancelled_action"))
        await cb.answer()

    @r.callback_query(F.data == "skip", Flow.comment)
    async def skip(cb: CallbackQuery, state: FSMContext, bot: Bot):
        await cb.message.edit_reply_markup(reply_markup=None)
        await cb.answer()
        await run_action(cb.message, cb.from_user.id, state, None, bot)

    @r.message(Flow.comment, F.text, ~F.text.in_(BUTTONS))
    async def got_comment(m: Message, state: FSMContext, bot: Bot):
        await run_action(m, m.from_user.id, state, m.text, bot)

    async def run_action(msg: Message, tg_id: int, state: FSMContext, comment: str | None, bot: Bot):
        data = await state.get_data()
        await state.clear()
        action = data.get("action")
        role, client_id, lang = await who3(tg_id)
        menu = client_menu(lang) if role == "client" else OWNER_MENU
        try:
            if action == "cmt" and comment:
                ref_type, rid = data["ref_type"], data["id"]
                need = "client" if ref_type in ("transfer", "payout") else "owner"
                if role != need:
                    raise DomainError("Нет доступа")
                await in_db(lambda db: add_decision_comment(db, ref_type, rid, comment,
                                                             client_id if role == "client" else None))
                await notifier.comment_added(f"{ref_type}:{rid}")
                await msg.answer(t(lang, "comment_saved"), reply_markup=menu)
            elif action == "client_cmt" and role == "client" and comment:
                await in_db(lambda db: add_client_comment(db, data["ref_type"], data["id"], client_id, comment))
                await notifier.comment_added(f"client_{data['ref_type']}:{data['id']}")
                await msg.answer(t(lang, "pending_comment_sent"), reply_markup=menu)
            elif action == "cmt":
                await msg.answer(t(lang, "no_comment"), reply_markup=menu)
            elif action == "pay_new" and role == "client":
                p = await in_db(lambda db: payments.create_request(db, client_id, data["amount"], data["currency"], comment))
                await notifier.payment_created(p.id)
                await msg.answer(t(lang, "pay_sent", id=p.id, amount=fmt_money(p.amount, p.currency, lang)),
                                 reply_markup=menu)
            elif action in ("give_goods", "take_goods") and role == "client":
                direction = "in" if action == "give_goods" else "out"
                tr_ = await in_db(lambda db: transfers.client_goods(db, client_id, data["items"], comment, direction))
                await notifier.client_gave_goods(tr_.id)
                total = await in_db(lambda db: totals_text(transfers.get_transfer(db, tr_.id).items, lang))
                await msg.answer(t(lang, "goods_sent" if direction == "in" else "took_goods_sent", id=tr_.id, total=total),
                                 reply_markup=menu)
            elif action == "take_money" and role == "client":
                po = await in_db(lambda db: payouts.client_report(db, client_id, data["amount"], data["currency"], comment))
                await notifier.client_took_money(po.id)
                await msg.answer(t(lang, "took_money_sent", id=po.id, amount=fmt_money(po.amount, po.currency, lang)),
                                 reply_markup=menu)
            elif action == "ret_new" and role == "client":
                rr = await in_db(lambda db: returns.create_request(
                    db, client_id, [{"transfer_item_id": data["tid"], "qty": data["qty"]}], comment))
                await notifier.return_created(rr.id)
                await msg.answer(t(lang, "return_sent", id=rr.id), reply_markup=menu)
            else:
                await msg.answer(t(lang, "stale"))
        except DomainError as err:
            await msg.answer(f"⚠️ {tx.e(err.message)}")

    # ---------- кнопки решений ----------

    @r.callback_query(F.data.regexp(r"^(t|p|r|o):(ok|no):\d+$"))
    async def decision(cb: CallbackQuery, state: FSMContext):
        """Решение применяется сразу по кнопке; комментарий можно дописать следом."""
        await state.clear()
        kind, verdict, sid = cb.data.split(":")
        rid, ok = int(sid), verdict == "ok"
        role, client_id, lang = await who3(cb.from_user.id)
        need = "client" if kind in ("t", "o") else "owner"
        if role != need:
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        if need == "client" and not ok:  # клиент не отказывается — только подтверждает или комментирует
            await cb.answer(t(lang, "no_refuse"), show_alert=True)
            return
        try:
            if kind == "t":
                def decide_t(db):
                    dd = transfers.client_decide(db, rid, client_id, ok)
                    return dd, dd.obj.direction

                d, direction = await in_db(decide_t)
                pre = "purchase" if direction == "in" else "transfer"
                done = t(lang, f"{pre}_ok") if ok else t(lang, f"{pre}_no")
                ref_type, notify = "transfer", notifier.transfer_decided
            elif kind == "o":
                d = await in_db(lambda db: payouts.client_decide(db, rid, client_id, ok))
                done = t(lang, "payout_ok") if ok else t(lang, "payout_no")
                ref_type, notify = "payout", notifier.payout_decided
            elif kind == "p":
                d = await in_db(lambda db: payments.owner_decide(db, rid, ok))
                done = "✅ Оплата подтверждена" if ok else "❌ Оплата отклонена"
                ref_type, notify = "payment", notifier.payment_decided
            else:
                d = await in_db(lambda db: returns.owner_decide(db, rid, ok))
                done = "✅ Возврат принят" if ok else "❌ Возврат отклонён"
                ref_type, notify = "return", notifier.return_decided
        except DomainError as err:
            await cb.answer(err.message, show_alert=True)
            return
        await cb.answer()
        if not d.changed:
            await cb.message.edit_reply_markup(reply_markup=None)
            await cb.message.answer(t(lang, "already_done", id=rid, status=tx.status(d.status, lang)))
            return
        await cb.message.edit_text(f"{cb.message.html_text}\n\n<b>{done}</b>")
        await notify(rid)
        extra = ""
        if kind in ("t", "o") and ok:
            bal = await in_db(lambda db: ledger.balance(db, client_id))
            extra = f"\n\n{t(lang, 'your_balance')}\n{tx.balance_block(bal, lang)}"
        elif kind in ("p", "r"):
            extra = " Клиент получил уведомление."
        await state.set_state(Flow.comment)
        await state.update_data(action="cmt", ref_type=ref_type, id=rid)
        await cb.message.answer(f"{done}.{extra}\n\n{t(lang, 'after_decision_comment')}", reply_markup=skip_kb(lang))

    @r.callback_query(F.data.regexp(r"^lg:(ok|no):"))
    async def login_decision(cb: CallbackQuery):
        _, verdict, req_id = cb.data.split(":", 2)
        req = await in_db(lambda db: auth.decide_login(db, req_id, verdict == "ok", cb.from_user.id))
        if req is None:
            await cb.answer("Запрос не найден", show_alert=True)
            return
        text = {"approved": "✅ Вход разрешён", "denied": "⛔ Вход запрещён", "expired": "⌛ Запрос устарел",
                "used": "✅ Вход уже выполнен"}.get(req.status, req.status)
        await cb.message.edit_text(f"🔐 Вход в приложение: {text}")
        await cb.answer()

    # ---------- изменение сделки до подтверждения ----------

    @r.callback_query(F.data.regexp(r"^cm:(transfer|payout|payment):\d+$"))
    async def c_comment(cb: CallbackQuery, state: FSMContext):
        role, _, lang = await who3(cb.from_user.id)
        if role != "client":
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        _, ref, sid = cb.data.split(":")
        await state.set_state(Flow.comment)
        await state.update_data(action="client_cmt", ref_type=ref, id=int(sid))
        await cb.answer()
        await cb.message.answer(t(lang, "ask_pending_comment"), reply_markup=cancel_kb(lang))

    @r.callback_query(F.data.regexp(r"^(te|tl):"))
    async def c_edit_disabled(cb: CallbackQuery, state: FSMContext):
        """Изменять сделку может только владелец (в приложении). Старые кнопки «Изменить» не работают."""
        await state.clear()
        _, _, lang = await who3(cb.from_user.id)
        await cb.answer(t(lang, "no_edit"), show_alert=True)

    @r.callback_query(F.data.regexp(r"^ot:(ok|no):\d+$"))
    async def o_transfer_decision(cb: CallbackQuery):
        role, _ = await who(cb.from_user.id)
        if role != "owner":
            await cb.answer("Нет доступа", show_alert=True)
            return
        _, verdict, sid = cb.data.split(":")
        rid = int(sid)
        try:
            d = await in_db(lambda db: transfers.owner_decide(db, rid, verdict == "ok"))
        except DomainError as err:
            await cb.answer(err.message, show_alert=True)
            return
        await cb.answer()
        if not d.changed:
            await cb.message.edit_reply_markup(reply_markup=None)
            await cb.message.answer(f"Сделка №{rid} уже обработана: {tx.status(d.status)}")
            return
        done = "✅ Подтверждено" if verdict == "ok" else "❌ Отклонено"
        await cb.message.edit_text(f"{cb.message.html_text}\n\n<b>{done}</b>")
        await notifier.transfer_owner_decided(rid)

    @r.callback_query(F.data.regexp(r"^po:(ok|no):\d+$"))
    async def o_payout_decision(cb: CallbackQuery):
        """Владелец решает по «получил деньги», которое записал клиент."""
        role, _ = await who(cb.from_user.id)
        if role != "owner":
            await cb.answer("Нет доступа", show_alert=True)
            return
        _, verdict, sid = cb.data.split(":")
        rid = int(sid)
        try:
            d = await in_db(lambda db: payouts.owner_decide(db, rid, verdict == "ok"))
        except DomainError as err:
            await cb.answer(err.message, show_alert=True)
            return
        await cb.answer()
        if not d.changed:
            await cb.message.edit_reply_markup(reply_markup=None)
            await cb.message.answer(f"Запись №{rid} уже обработана: {tx.status(d.status)}")
            return
        done = "✅ Подтверждено" if verdict == "ok" else "❌ Отклонено"
        await cb.message.edit_text(f"{cb.message.html_text}\n\n<b>{done}</b>")
        await notifier.payout_owner_decided(rid)

    # ---------- клиент ----------

    async def client_only(m: Message) -> tuple[int | None, str]:
        role, client_id, lang = await who3(m.from_user.id)
        if role != "client":
            await m.answer(NOT_LINKED if role is None else t(lang, "client_button"))
            return None, lang
        return client_id, lang

    @r.message(F.text.in_(C_BAL))
    async def c_balance(m: Message, state: FSMContext):
        await state.clear()
        cid, lang = await client_only(m)
        if cid:
            text = await in_db(lambda db: tx.report_text(db.get(Client, cid).name, reports.client_report(db, cid, 0), lang))
            await m.answer(text, reply_markup=client_menu(lang))

    @r.message(F.text.in_(C_GOODS))
    async def c_goods(m: Message, state: FSMContext):
        await state.clear()
        cid, lang = await client_only(m)
        if cid:
            hs = await in_db(lambda db: client_holdings(db, cid))
            await m.answer(t(lang, "goods_title") + "\n" + tx.holdings_block(hs, lang))

    # ---------- клиент: «Отдал» / «Получил» — деньги или товар ----------

    @r.message(F.text.in_(C_GIVE | C_TAKE))
    async def c_give(m: Message, state: FSMContext):
        await state.clear()
        cid, lang = await client_only(m)
        if cid:
            mode = "give" if m.text in C_GIVE else "take"
            await m.answer(t(lang, f"{mode}_what"), reply_markup=kb(
                [(t(lang, "give_money"), f"{mode}:money"), (t(lang, "give_goods"), f"{mode}:goods")],
                [(t(lang, "btn_cancel"), "cancel")]))

    @r.callback_query(F.data.in_({"give:money", "take:money"}))
    async def c_give_money(cb: CallbackQuery, state: FSMContext):
        await state.clear()
        _, _, lang = await who3(cb.from_user.id)
        if cb.data == "give:money":  # клиент отдал деньги = оплата, как раньше «Я оплатил»
            text, p = t(lang, "pay_currency"), "pc"
        else:
            text, p = t(lang, "take_cur"), "tc"
        await cb.message.edit_text(text, reply_markup=kb([(t(lang, "cur_usd"), f"{p}:USD"), (t(lang, "cur_uzs"), f"{p}:UZS")],
                                                         [(t(lang, "btn_cancel"), "cancel")]))
        await cb.answer()

    @r.callback_query(F.data.in_({"tc:USD", "tc:UZS"}))
    async def c_take_cur(cb: CallbackQuery, state: FSMContext):
        _, _, lang = await who3(cb.from_user.id)
        await state.set_state(Flow.take_amount)
        await state.update_data(currency=cb.data[3:])
        await cb.message.edit_text(t(lang, "take_amount", cur=cb.data[3:]), reply_markup=cancel_kb(lang))
        await cb.answer()

    @r.message(Flow.take_amount, F.text, ~F.text.in_(BUTTONS))
    async def c_take_amount(m: Message, state: FSMContext):
        from hissobot.money import money
        _, _, lang = await who3(m.from_user.id)
        try:
            amount = money(m.text, "Сумма")
            if amount <= 0:
                raise DomainError("Сумма должна быть больше нуля")
        except DomainError:
            await m.answer(t(lang, "bad_amount"), reply_markup=cancel_kb(lang))
            return
        data = await state.get_data()
        await ask_comment(m, state, "take_money", lang=lang, amount=str(amount), currency=data["currency"])

    @r.callback_query(F.data.in_({"give:goods", "take:goods", "g:more"}))
    async def c_give_goods(cb: CallbackQuery, state: FSMContext):
        role, _, lang = await who3(cb.from_user.id)
        if role != "client":
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        if cb.data != "g:more":
            await state.clear()
            await state.update_data(items=[], mode=cb.data.split(":")[0])
        await state.set_state(Flow.give_name)
        await cb.message.answer(t(lang, "give_name"), reply_markup=cancel_kb(lang))
        await cb.answer()

    @r.message(Flow.give_name, F.text, ~F.text.in_(BUTTONS))
    async def c_give_name(m: Message, state: FSMContext):
        _, _, lang = await who3(m.from_user.id)
        name = m.text.strip()[:200]
        await state.update_data(name=name)
        await state.set_state(Flow.give_qty)
        await m.answer(t(lang, "give_qty", name=tx.e(name)), reply_markup=cancel_kb(lang))

    @r.message(Flow.give_qty, F.text, ~F.text.in_(BUTTONS))
    async def c_give_qty(m: Message, state: FSMContext):
        _, _, lang = await who3(m.from_user.id)
        raw = m.text.strip().replace(" ", "")
        if not raw.isdigit() or int(raw) <= 0:
            await m.answer(t(lang, "bad_int"), reply_markup=cancel_kb(lang))
            return
        await state.update_data(qty=raw)
        await m.answer(t(lang, "give_cur"), reply_markup=kb(
            [(t(lang, "cur_usd"), "gc:USD"), (t(lang, "cur_uzs"), "gc:UZS")], [(t(lang, "btn_cancel"), "cancel")]))

    @r.callback_query(F.data.in_({"gc:USD", "gc:UZS"}))
    async def c_give_cur(cb: CallbackQuery, state: FSMContext):
        _, _, lang = await who3(cb.from_user.id)
        cur = cb.data[3:]
        await state.update_data(currency=cur)
        await state.set_state(Flow.give_price)
        await cb.message.edit_text(t(lang, "give_price", cur=cur), reply_markup=cancel_kb(lang))
        await cb.answer()

    @r.message(Flow.give_price, F.text, ~F.text.in_(BUTTONS))
    async def c_give_price(m: Message, state: FSMContext):
        from hissobot.money import money
        _, _, lang = await who3(m.from_user.id)
        try:
            price = money(m.text, "Цена")
            if price <= 0:
                raise DomainError("Цена должна быть больше нуля")
        except DomainError:
            await m.answer(t(lang, "bad_amount"), reply_markup=cancel_kb(lang))
            return
        d = await state.get_data()
        items = d.get("items", []) + [{"name": d["name"], "qty": d["qty"], "price": str(price), "currency": d["currency"]}]
        await state.set_state(None)
        await state.update_data(items=items)
        lines = "\n".join(f"• {tx.e(i['name'])} — {i['qty']} × {fmt_money(i['price'], i['currency'], lang)}" for i in items)
        key = "give_list" if d.get("mode", "give") == "give" else "take_list"
        await m.answer(t(lang, key, items=lines), reply_markup=kb(
            [(t(lang, "btn_more"), "g:more"), (t(lang, "btn_send"), "g:send")], [(t(lang, "btn_cancel"), "cancel")]))

    @r.callback_query(F.data == "g:send")
    async def c_give_send(cb: CallbackQuery, state: FSMContext):
        _, _, lang = await who3(cb.from_user.id)
        d = await state.get_data()
        items = d.get("items") or []
        if not items:
            await cb.answer(t(lang, "stale"), show_alert=True)
            return
        await cb.message.edit_reply_markup(reply_markup=None)
        await cb.answer()
        await ask_comment(cb, state, "give_goods" if d.get("mode", "give") == "give" else "take_goods",
                          lang=lang, items=items)

    @r.message(F.text.in_(C_HIST))
    async def c_hist(m: Message, state: FSMContext):
        await state.clear()
        cid, lang = await client_only(m)
        if cid:
            await m.answer(await in_db(lambda db: tx.history_text(reports.history(db, cid), lang=lang)))

    @r.message(F.text.in_(C_PAY))
    async def c_pay(m: Message, state: FSMContext):
        await state.clear()
        cid, lang = await client_only(m)
        if cid:
            await m.answer(t(lang, "pay_currency"),
                           reply_markup=kb([(t(lang, "cur_usd"), "pc:USD"), (t(lang, "cur_uzs"), "pc:UZS")],
                                           [(t(lang, "btn_cancel"), "cancel")]))

    @r.callback_query(F.data.startswith("pc:"))
    async def c_pay_cur(cb: CallbackQuery, state: FSMContext):
        cur = cb.data[3:]
        _, _, lang = await who3(cb.from_user.id)
        await state.set_state(Flow.pay_amount)
        await state.update_data(currency=cur)
        await cb.message.edit_text(t(lang, "pay_amount", cur=cur), reply_markup=cancel_kb(lang))
        await cb.answer()

    @r.message(Flow.pay_amount, F.text, ~F.text.in_(BUTTONS))
    async def c_pay_amount(m: Message, state: FSMContext):
        from hissobot.money import money
        _, _, lang = await who3(m.from_user.id)
        try:
            amount = money(m.text, "Сумма")
            if amount <= 0:
                raise DomainError("Сумма должна быть больше нуля")
        except DomainError:
            await m.answer(t(lang, "bad_amount"), reply_markup=cancel_kb(lang))
            return
        data = await state.get_data()
        await ask_comment(m, state, "pay_new", lang=lang, amount=str(amount), currency=data["currency"])

    @r.message(F.text.in_(C_RET))
    async def c_ret(m: Message, state: FSMContext):
        await state.clear()
        cid, lang = await client_only(m)
        if not cid:
            return
        hs = [h for h in await in_db(lambda db: client_holdings(db, cid)) if h.returnable > 0]
        if not hs:
            await m.answer(t(lang, "nothing_to_return"))
            return
        rows = [[(f"{h.product_name[:28]} · {fmt_qty(h.returnable)} {h.unit} · {fmt_money(h.unit_price, h.currency, lang)}",
                  f"ri:{h.transfer_item_id}")] for h in hs[:30]]
        rows.append([(t(lang, "btn_cancel"), "cancel")])
        await m.answer(t(lang, "which_return"), reply_markup=kb(*rows))

    @r.callback_query(F.data.startswith("ri:"))
    async def c_ret_item(cb: CallbackQuery, state: FSMContext):
        role, cid, lang = await who3(cb.from_user.id)
        if role != "client":
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        tid = int(cb.data[3:])
        h = next((h for h in await in_db(lambda db: client_holdings(db, cid)) if h.transfer_item_id == tid), None)
        if h is None:
            await cb.answer(t(lang, "not_on_hand"), show_alert=True)
            return
        await state.set_state(Flow.ret_qty)
        await state.update_data(tid=tid)
        await cb.message.edit_text(t(lang, "how_many", name=tx.e(h.product_name), max=fmt_qty(h.returnable),
                                     unit=tx.e(h.unit)), reply_markup=cancel_kb(lang))
        await cb.answer()

    @r.message(Flow.ret_qty, F.text, ~F.text.in_(BUTTONS))
    async def c_ret_qty(m: Message, state: FSMContext):
        from hissobot.money import qty as to_qty
        _, cid, lang = await who3(m.from_user.id)
        try:
            q = to_qty(m.text)
            if q <= 0:
                raise DomainError("Количество должно быть больше нуля")
        except DomainError:
            await m.answer(t(lang, "bad_qty"), reply_markup=cancel_kb(lang))
            return
        data = await state.get_data()
        h = next((h for h in await in_db(lambda db: client_holdings(db, cid)) if h.transfer_item_id == data["tid"]), None)
        if h is None or q > h.returnable:
            limit = fmt_qty(h.returnable) if h else "0"
            await m.answer(t(lang, "too_many", max=limit), reply_markup=cancel_kb(lang))
            return
        await ask_comment(m, state, "ret_new", lang=lang, tid=data["tid"], qty=str(q))

    @r.message(F.text.in_(C_REQ))
    async def c_requests(m: Message, state: FSMContext):
        await state.clear()
        cid, lang = await client_only(m)
        if not cid:
            return

        def f(db):
            trs = [(transfer_for_client(db, x, lang), transfer_buttons(x, lang)) if x.awaiting == "client"
                   else (transfer_for_client(db, x, lang) + "\n\n" + t(lang, "wait_owner"), None)
                   for x in transfers.list_transfers(db, cid, "pending")]
            pos = [(payout_for_client(x, lang), payout_buttons(x, lang)) for x in payouts.list_payouts(db, cid, "pending")
                   if x.created_by == "owner"]
            return reports.pending(db, cid), trs + pos

        pend, asks = await in_db(f)
        if not (pend["payments"] or pend["returns"] or asks):
            await m.answer(t(lang, "no_requests"))
            return
        for text, markup in asks:
            await m.answer(text, reply_markup=markup)
        for p in pend["payments"]:
            btns = [(t(lang, "btn_cancel_req"), f"cp:{p.id}")]
            if p.created_by == "client":
                btns.insert(0, (t(lang, "btn_edit_req"), f"ep:{p.id}"))
            await m.answer(t(lang, "req_payment", id=p.id, amount=fmt_money(p.amount, p.currency, lang)),
                           reply_markup=kb(btns))
        for rr in pend["returns"]:
            await m.answer(t(lang, "req_return", id=rr.id),
                           reply_markup=kb([(t(lang, "btn_edit_req"), f"er:{rr.id}"), (t(lang, "btn_cancel_req"), f"cr:{rr.id}")]))

    # ---------- клиент меняет свою заявку, пока владелец не решил ----------

    @r.callback_query(F.data.regexp(r"^ep:\d+$"))
    async def c_edit_pay(cb: CallbackQuery, state: FSMContext):
        role, cid, lang = await who3(cb.from_user.id)
        if role != "client":
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        pid = int(cb.data[3:])

        def f(db):
            p = payments.get(db, pid, cid)
            return p.status, p.created_by, fmt_money(p.amount, p.currency, lang)

        try:
            status, by, amount = await in_db(f)
        except DomainError as err:
            await cb.answer(err.message, show_alert=True)
            return
        if status != "pending" or by != "client":
            await cb.answer(t(lang, "req_already"), show_alert=True)
            return
        await state.set_state(Flow.edit_pay)
        await state.update_data(pid=pid)
        await cb.message.answer(t(lang, "ask_new_amount", amount=amount), reply_markup=cancel_kb(lang))
        await cb.answer()

    @r.message(Flow.edit_pay, F.text, ~F.text.in_(BUTTONS))
    async def c_edit_pay_amount(m: Message, state: FSMContext):
        from hissobot.money import money
        _, cid, lang = await who3(m.from_user.id)
        try:
            amount = money(m.text, "Сумма")
            if amount <= 0:
                raise DomainError("Сумма должна быть больше нуля")
        except DomainError:
            await m.answer(t(lang, "bad_amount"), reply_markup=cancel_kb(lang))
            return
        pid = (await state.get_data())["pid"]
        await state.clear()
        try:
            await in_db(lambda db: payments.client_edit(db, pid, cid, amount))
        except DomainError as err:
            await m.answer(err.message, reply_markup=client_menu(lang))
            return
        await notifier.payment_edited(pid)
        await m.answer(t(lang, "req_edited", id=pid), reply_markup=client_menu(lang))

    async def ask_ret_qty(msg: Message, state: FSMContext, cid: int, lang: str, rid: int, item_id: int):
        def f(db):
            r_ = returns.get(db, rid, cid)
            i = next(x for x in r_.items if x.id == item_id)
            h = next((h for h in client_holdings(db, cid) if h.transfer_item_id == i.transfer_item_id), None)
            limit = (h.returnable if h else 0) + i.qty
            return i.transfer_item.product_name, fmt_qty(i.qty), fmt_qty(limit)

        name, cur, limit = await in_db(f)
        await state.set_state(Flow.edit_ret)
        await state.update_data(rid=rid, item_id=item_id)
        await msg.answer(t(lang, "ask_new_qty", name=tx.e(name), qty=cur, max=limit), reply_markup=cancel_kb(lang))

    @r.callback_query(F.data.regexp(r"^er:\d+$"))
    async def c_edit_ret(cb: CallbackQuery, state: FSMContext):
        role, cid, lang = await who3(cb.from_user.id)
        if role != "client":
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        rid = int(cb.data[3:])

        def f(db):
            r_ = returns.get(db, rid, cid)
            return r_.status, [(i.id, f"{i.transfer_item.product_name[:28]} × {fmt_qty(i.qty)}") for i in r_.items]

        try:
            status, lines = await in_db(f)
        except DomainError as err:
            await cb.answer(err.message, show_alert=True)
            return
        if status != "pending":
            await cb.answer(t(lang, "req_already"), show_alert=True)
            return
        await cb.answer()
        if len(lines) == 1:
            await ask_ret_qty(cb.message, state, cid, lang, rid, lines[0][0])
            return
        rows = [[(label, f"erl:{rid}:{iid}")] for iid, label in lines]
        rows.append([(t(lang, "btn_cancel"), "cancel")])
        await cb.message.answer(t(lang, "which_line"), reply_markup=kb(*rows))

    @r.callback_query(F.data.regexp(r"^erl:\d+:\d+$"))
    async def c_edit_ret_line(cb: CallbackQuery, state: FSMContext):
        role, cid, lang = await who3(cb.from_user.id)
        if role != "client":
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        _, rid, iid = cb.data.split(":")
        await cb.answer()
        try:
            await ask_ret_qty(cb.message, state, cid, lang, int(rid), int(iid))
        except (DomainError, StopIteration):
            await cb.message.answer(t(lang, "req_already"))

    @r.message(Flow.edit_ret, F.text, ~F.text.in_(BUTTONS))
    async def c_edit_ret_qty(m: Message, state: FSMContext):
        from hissobot.money import qty as to_qty
        _, cid, lang = await who3(m.from_user.id)
        try:
            q = to_qty(m.text)
            if q <= 0:
                raise DomainError("Количество должно быть больше нуля")
        except DomainError:
            await m.answer(t(lang, "bad_qty"), reply_markup=cancel_kb(lang))
            return
        data = await state.get_data()
        try:
            await in_db(lambda db: returns.client_edit(db, data["rid"], cid, data["item_id"], q))
        except DomainError as err:
            await m.answer(err.message, reply_markup=cancel_kb(lang))
            return
        await state.clear()
        await notifier.return_edited(data["rid"])
        await m.answer(t(lang, "req_edited", id=data["rid"]), reply_markup=client_menu(lang))

    @r.callback_query(F.data.regexp(r"^c(p|r):\d+$"))
    async def c_cancel_req(cb: CallbackQuery):
        role, cid, lang = await who3(cb.from_user.id)
        if role != "client":
            await cb.answer(t(lang, "no_access"), show_alert=True)
            return
        kind, sid = cb.data[1], int(cb.data[3:])
        svc = payments if kind == "p" else returns
        try:
            d = await in_db(lambda db: svc.client_cancel(db, sid, cid))
        except DomainError as err:
            await cb.answer(err.message, show_alert=True)
            return
        await cb.message.edit_text(t(lang, "req_cancelled") if d.changed else t(lang, "req_already"))
        await cb.answer()

    # ---------- владелец ----------

    async def owner_only(m: Message) -> bool:
        role, _ = await who(m.from_user.id)
        if role != "owner":
            await m.answer("Это кнопка владельца.")
            return False
        return True

    @r.message(F.text == O_REQ)
    async def o_requests(m: Message, state: FSMContext):
        await state.clear()
        if not await owner_only(m):
            return

        def f(db):
            ps = [(p.id, payment_for_owner(db, p)) for p in payments.list_requests(db, "pending")]
            ed = [(x, transfer_for_owner(db, x)) for x in transfers.list_transfers(db, status="pending")
                  if x.awaiting == "owner"]
            rs = [(x.id, return_for_owner(db, x)) for x in returns.list_requests(db, "pending")]
            pos = payouts.list_payouts(db, status="pending")
            ed += [(x, payout_for_owner(db, x)) for x in pos if x.created_by == "client"]
            waiting = (sum(1 for x in transfers.list_transfers(db, status="pending") if x.awaiting == "client")
                       + sum(1 for x in pos if x.created_by == "owner"))
            return ps, rs, waiting, [(x.id, text, owner_payout_buttons(x) if isinstance(x, Payout) else owner_transfer_buttons(x))
                                     for x, text in ed]

        ps, rs, waiting, ed = await in_db(f)
        for _, text, markup in ed:
            await m.answer(text, reply_markup=markup)
        if not ps and not rs and not ed:
            await m.answer("Новых заявок на оплату и возврат нет." +
                           (f"\nЖдут подтверждения клиентов: {waiting}." if waiting else ""))
            return
        for pid, text in reversed(ps):
            await m.answer(text, reply_markup=kb([("✅ Подтвердить", f"p:ok:{pid}"), ("❌ Отклонить", f"p:no:{pid}")]))
        for rid, text in reversed(rs):
            await m.answer(text, reply_markup=kb([("✅ Принять", f"r:ok:{rid}"), ("❌ Отклонить", f"r:no:{rid}")]))

    @r.message(F.text == O_CLIENTS)
    async def o_clients(m: Message, state: FSMContext):
        await state.clear()
        if not await owner_only(m):
            return

        def f(db):
            bal = ledger.all_balances(db)
            return [(c.id, c.name, bal.get(c.id, {})) for c in clients.list_clients(db)]

        rows = await in_db(f)
        if not rows:
            await m.answer("Клиентов пока нет. Добавьте их в приложении.")
            return
        buttons = []
        for cid, name, bal in rows[:50]:
            debt = ", ".join(fmt_money(v, c) for c, v in sorted(bal.items()) if v != 0) or "0"
            buttons.append([(f"{name[:30]} · {debt}", f"oc:{cid}")])
        await m.answer("👥 Клиенты (баланс: плюс — клиент должен вам, минус — вы должны клиенту):",
                       reply_markup=kb(*buttons))

    @r.callback_query(F.data.startswith("oc:"))
    async def o_client(cb: CallbackQuery):
        role, _ = await who(cb.from_user.id)
        if role != "owner":
            await cb.answer("Нет доступа", show_alert=True)
            return
        cid = int(cb.data[3:])

        def f(db):
            c = clients.get_client(db, cid)
            rep = reports.client_report(db, cid, 10)
            return tx.report_text(c.name, rep, owner=True) + "\n\n" + tx.history_text(rep["history"], 10)

        await cb.message.answer(await in_db(f))
        await cb.answer()

    @r.message(F.text == O_STOCK)
    async def o_stock(m: Message, state: FSMContext):
        await state.clear()
        if not await owner_only(m):
            return
        rows = await in_db(lambda db: stock.stock_rows(db))
        if not rows:
            await m.answer("Каталог пуст.")
            return
        lines = ["📦 <b>Склад</b> (остаток / резерв / у клиентов)"]
        for x in rows[:80]:
            p = x["product"]
            lines.append(f"• {tx.e(p.name)}: {fmt_qty(x['stock'])} / {fmt_qty(x['reserved'])} / "
                         f"{fmt_qty(x['at_clients'])} {tx.e(p.unit)}")
        await m.answer("\n".join(lines))

    @r.message(Command("resetpin"))
    async def o_reset_pin(m: Message, state: FSMContext):
        """Забыли PIN мини-приложения: сбрасываем, при следующем входе зададите новый."""
        await state.clear()
        if not await owner_only(m):
            return
        await in_db(lambda db: auth.reset_pin(db, m.from_user.id))
        await m.answer("🔢 PIN мини-приложения сброшен. Откройте приложение и придумайте новый.", reply_markup=OWNER_MENU)

    @r.message(F.text == O_PASS)
    @r.message(Command("password"))
    async def o_password(m: Message, state: FSMContext):
        await state.clear()
        if not await owner_only(m):
            return
        await state.set_state(Flow.new_password)
        await m.answer("🔑 Напишите новый пароль для входа в приложение одним сообщением "
                       f"(не меньше {auth.MIN_PASSWORD} символов, без пробелов).\n"
                       "Сообщение с паролем я сразу удалю из чата.", reply_markup=cancel_kb())

    @r.message(Flow.new_password, F.text, ~F.text.in_(BUTTONS))
    async def o_password_set(m: Message, state: FSMContext):
        role, _ = await who(m.from_user.id)
        if role != "owner":
            await state.clear()
            return
        try:
            await m.delete()  # не оставляем пароль в переписке
        except Exception:  # noqa: BLE001 — старое сообщение или нет прав: не страшно
            pass
        try:
            await in_db(lambda db: auth.change_password(db, m.from_user.id, m.text))
        except DomainError as err:
            await m.answer(f"⚠️ {tx.e(err.message)}\nНапишите другой пароль или нажмите «Отмена».",
                           reply_markup=cancel_kb())
            return
        await state.clear()
        await m.answer("✅ Пароль изменён. Входите в приложение с новым паролем. "
                       "Уже открытое приложение продолжит работать.", reply_markup=OWNER_MENU)

    @r.message(F.text)
    async def fallback(m: Message, state: FSMContext):
        role, _, lang = await who3(m.from_user.id)
        if role == "owner":
            await m.answer("Выберите действие в меню.", reply_markup=OWNER_MENU)
        elif role == "client":
            await m.answer(t(lang, "use_menu"), reply_markup=client_menu(lang))
        else:
            await m.answer(NOT_LINKED)

    return r
