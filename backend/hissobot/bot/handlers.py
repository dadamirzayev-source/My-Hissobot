"""Telegram-бот: меню владельца и меню клиента."""

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, KeyboardButton, Message, ReplyKeyboardMarkup

from hissobot.bot import texts as tx
from hissobot.bot.notifier import (
    TelegramNotifier,
    in_db,
    kb,
    payment_for_owner,
    return_for_owner,
    transfer_for_client,
)
from hissobot.errors import DomainError
from hissobot.models import Client
from hissobot.money import fmt_money, fmt_qty
from hissobot.services import auth, clients, ledger, payments, reports, returns, stock, transfers
from hissobot.services.comments import add_decision_comment
from hissobot.services.holdings import client_holdings
from hissobot.services.notify import Notifier

# кнопки клиента
C_BAL, C_GOODS, C_HIST = "💰 Баланс", "📦 Мои товары", "📜 История"
C_PAY, C_RET, C_REQ = "💵 Я оплатил", "↩️ Вернуть товар", "🕓 Мои заявки"
# кнопки владельца
O_REQ, O_CLIENTS, O_STOCK = "🔔 Заявки", "👥 Клиенты", "📦 Склад"
BUTTONS = {C_BAL, C_GOODS, C_HIST, C_PAY, C_RET, C_REQ, O_REQ, O_CLIENTS, O_STOCK}

CLIENT_MENU = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text=C_BAL), KeyboardButton(text=C_GOODS)],
    [KeyboardButton(text=C_PAY), KeyboardButton(text=C_RET)],
    [KeyboardButton(text=C_REQ), KeyboardButton(text=C_HIST)],
])
OWNER_MENU = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text=O_REQ)], [KeyboardButton(text=O_CLIENTS), KeyboardButton(text=O_STOCK)],
])

SKIP_KB = kb([("Без комментария", "skip")], [("Отмена", "cancel")])
CANCEL_KB = kb([("Отмена", "cancel")])


class Flow(StatesGroup):
    comment = State()
    pay_amount = State()
    ret_qty = State()


async def who(tg_id: int) -> tuple[str | None, int | None]:
    """('owner', owner_id) | ('client', client_id) | (None, None)"""
    def f(db):
        if auth.is_owner(db, tg_id):
            return "owner", None
        c = clients.client_by_telegram(db, tg_id)
        return ("client", c.id) if c else (None, None)

    return await in_db(f)


NOT_LINKED = ("Здравствуйте! Этот бот ведёт учёт товара и оплат.\n"
              "Чтобы подключиться, откройте ссылку-приглашение, которую вам прислал владелец.")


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
            await m.answer(f"✅ Готово, <b>{tx.e(c.name)}</b>! Вы подключены.\n"
                           "Здесь вы будете подтверждать получение товара, сообщать об оплате и возвратах, "
                           "и видеть свой баланс и историю.", reply_markup=CLIENT_MENU)
            return
        role, _ = await who(m.from_user.id)
        if role == "owner":
            await m.answer("Меню владельца. Здесь приходят заявки на оплату и возврат.", reply_markup=OWNER_MENU)
        elif role == "client":
            await m.answer("Главное меню.", reply_markup=CLIENT_MENU)
        else:
            await m.answer(NOT_LINKED)

    # ---------- общий шаг «комментарий» ----------

    async def ask_comment(target: Message | CallbackQuery, state: FSMContext, action: str, **data):
        msg = target.message if isinstance(target, CallbackQuery) else target
        await state.set_state(Flow.comment)
        await state.update_data(action=action, **data)
        await msg.answer("Напишите комментарий одним сообщением или нажмите «Без комментария».", reply_markup=SKIP_KB)

    @r.callback_query(F.data == "cancel")
    async def cancel(cb: CallbackQuery, state: FSMContext):
        await state.clear()
        await cb.message.edit_text("Действие отменено.")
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
        role, client_id = await who(tg_id)
        try:
            if action == "cmt" and comment:
                ref_type, rid = data["ref_type"], data["id"]
                need = "client" if ref_type == "transfer" else "owner"
                if role != need:
                    raise DomainError("Нет доступа")
                await in_db(lambda db: add_decision_comment(db, ref_type, rid, comment,
                                                             client_id if role == "client" else None))
                await notifier.comment_added(f"{ref_type}:{rid}")
                await msg.answer("💬 Комментарий сохранён и отправлен.",
                                 reply_markup=CLIENT_MENU if role == "client" else OWNER_MENU)
            elif action == "cmt":
                await msg.answer("Хорошо, без комментария.", reply_markup=CLIENT_MENU if role == "client" else OWNER_MENU)
            elif action == "pay_new" and role == "client":
                p = await in_db(lambda db: payments.create_request(db, client_id, data["amount"], data["currency"], comment))
                await notifier.payment_created(p.id)
                await msg.answer(f"✅ Заявка на оплату №{p.id} на {fmt_money(p.amount, p.currency)} отправлена владельцу. "
                                 "Баланс изменится после его подтверждения.", reply_markup=CLIENT_MENU)
            elif action == "ret_new" and role == "client":
                rr = await in_db(lambda db: returns.create_request(
                    db, client_id, [{"transfer_item_id": data["tid"], "qty": data["qty"]}], comment))
                await notifier.return_created(rr.id)
                await msg.answer(f"✅ Заявка на возврат №{rr.id} отправлена владельцу. "
                                 "Баланс изменится после его подтверждения.", reply_markup=CLIENT_MENU)
            else:
                await msg.answer("Действие устарело. Откройте меню заново: /start")
        except DomainError as err:
            await msg.answer(f"⚠️ {tx.e(err.message)}")

    # ---------- кнопки решений ----------

    @r.callback_query(F.data.regexp(r"^(t|p|r):(ok|no):\d+$"))
    async def decision(cb: CallbackQuery, state: FSMContext):
        """Решение применяется сразу по кнопке; комментарий можно дописать следом."""
        await state.clear()
        kind, verdict, sid = cb.data.split(":")
        rid, ok = int(sid), verdict == "ok"
        role, client_id = await who(cb.from_user.id)
        need = "client" if kind == "t" else "owner"
        if role != need:
            await cb.answer("Нет доступа", show_alert=True)
            return
        try:
            if kind == "t":
                d = await in_db(lambda db: transfers.client_decide(db, rid, client_id, ok))
                done = "✅ Получение подтверждено" if ok else "❌ Вы отказались от передачи"
                ref_type, notify = "transfer", notifier.transfer_decided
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
            await cb.message.answer(f"Заявка №{rid} уже обработана: {tx.STATUS.get(d.status, d.status)}.")
            return
        await cb.message.edit_text(f"{cb.message.html_text}\n\n<b>{done}</b>")
        await notify(rid)
        extra = ""
        if kind == "t" and ok:
            bal = await in_db(lambda db: ledger.balance(db, client_id))
            extra = f"\n\nВаш баланс:\n{tx.balance_block(bal)}"
        elif kind != "t":
            extra = " Клиент получил уведомление."
        await state.set_state(Flow.comment)
        await state.update_data(action="cmt", ref_type=ref_type, id=rid)
        await cb.message.answer(f"{done}.{extra}\n\nЕсли нужно, напишите комментарий одним сообщением "
                                "(он сохранится в истории), или нажмите «Без комментария».", reply_markup=SKIP_KB)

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

    # ---------- клиент ----------

    async def client_only(m: Message) -> int | None:
        role, client_id = await who(m.from_user.id)
        if role != "client":
            await m.answer(NOT_LINKED if role is None else "Это кнопка клиента.")
            return None
        return client_id

    @r.message(F.text == C_BAL)
    async def c_balance(m: Message, state: FSMContext):
        await state.clear()
        cid = await client_only(m)
        if cid:
            text = await in_db(lambda db: tx.report_text(db.get(Client, cid).name, reports.client_report(db, cid, 0)))
            await m.answer(text, reply_markup=CLIENT_MENU)

    @r.message(F.text == C_GOODS)
    async def c_goods(m: Message, state: FSMContext):
        await state.clear()
        cid = await client_only(m)
        if cid:
            hs = await in_db(lambda db: client_holdings(db, cid))
            await m.answer("📦 <b>Товары у вас на руках</b>\n" + tx.holdings_block(hs))

    @r.message(F.text == C_HIST)
    async def c_hist(m: Message, state: FSMContext):
        await state.clear()
        cid = await client_only(m)
        if cid:
            await m.answer(await in_db(lambda db: tx.history_text(reports.history(db, cid))))

    @r.message(F.text == C_PAY)
    async def c_pay(m: Message, state: FSMContext):
        await state.clear()
        if await client_only(m):
            await m.answer("В какой валюте вы оплатили?",
                           reply_markup=kb([("Доллары (USD)", "pc:USD"), ("Сумы (UZS)", "pc:UZS")], [("Отмена", "cancel")]))

    @r.callback_query(F.data.startswith("pc:"))
    async def c_pay_cur(cb: CallbackQuery, state: FSMContext):
        cur = cb.data[3:]
        await state.set_state(Flow.pay_amount)
        await state.update_data(currency=cur)
        await cb.message.edit_text(f"Введите сумму оплаты в {cur}, например 150 или 1 250 000.", reply_markup=CANCEL_KB)
        await cb.answer()

    @r.message(Flow.pay_amount, F.text, ~F.text.in_(BUTTONS))
    async def c_pay_amount(m: Message, state: FSMContext):
        from hissobot.money import money
        try:
            amount = money(m.text, "Сумма")
            if amount <= 0:
                raise DomainError("Сумма должна быть больше нуля")
        except DomainError as err:
            await m.answer(f"⚠️ {tx.e(err.message)}. Введите сумму ещё раз.", reply_markup=CANCEL_KB)
            return
        data = await state.get_data()
        await ask_comment(m, state, "pay_new", amount=str(amount), currency=data["currency"])

    @r.message(F.text == C_RET)
    async def c_ret(m: Message, state: FSMContext):
        await state.clear()
        cid = await client_only(m)
        if not cid:
            return
        hs = [h for h in await in_db(lambda db: client_holdings(db, cid)) if h.returnable > 0]
        if not hs:
            await m.answer("Сейчас нечего возвращать: на руках нет товара (или он уже в заявках на возврат).")
            return
        rows = [[(f"{h.product_name[:28]} · {fmt_qty(h.returnable)} {h.unit} · {fmt_money(h.unit_price, h.currency)}",
                  f"ri:{h.transfer_item_id}")] for h in hs[:30]]
        rows.append([("Отмена", "cancel")])
        await m.answer("Какой товар возвращаете?", reply_markup=kb(*rows))

    @r.callback_query(F.data.startswith("ri:"))
    async def c_ret_item(cb: CallbackQuery, state: FSMContext):
        role, cid = await who(cb.from_user.id)
        if role != "client":
            await cb.answer("Нет доступа", show_alert=True)
            return
        tid = int(cb.data[3:])
        h = next((h for h in await in_db(lambda db: client_holdings(db, cid)) if h.transfer_item_id == tid), None)
        if h is None:
            await cb.answer("Этого товара нет у вас на руках", show_alert=True)
            return
        await state.set_state(Flow.ret_qty)
        await state.update_data(tid=tid)
        await cb.message.edit_text(f"«{tx.e(h.product_name)}»: сколько возвращаете? "
                                   f"Можно не больше {fmt_qty(h.returnable)} {tx.e(h.unit)}.", reply_markup=CANCEL_KB)
        await cb.answer()

    @r.message(Flow.ret_qty, F.text, ~F.text.in_(BUTTONS))
    async def c_ret_qty(m: Message, state: FSMContext):
        from hissobot.money import qty as to_qty
        try:
            q = to_qty(m.text)
            if q <= 0:
                raise DomainError("Количество должно быть больше нуля")
        except DomainError as err:
            await m.answer(f"⚠️ {tx.e(err.message)}. Введите количество ещё раз.", reply_markup=CANCEL_KB)
            return
        data = await state.get_data()
        _, cid = await who(m.from_user.id)
        h = next((h for h in await in_db(lambda db: client_holdings(db, cid)) if h.transfer_item_id == data["tid"]), None)
        if h is None or q > h.returnable:
            limit = fmt_qty(h.returnable) if h else "0"
            await m.answer(f"⚠️ Нельзя вернуть больше, чем получено: не больше {limit}. Введите количество ещё раз.",
                           reply_markup=CANCEL_KB)
            return
        await ask_comment(m, state, "ret_new", tid=data["tid"], qty=str(q))

    @r.message(F.text == C_REQ)
    async def c_requests(m: Message, state: FSMContext):
        await state.clear()
        cid = await client_only(m)
        if not cid:
            return

        def f(db):
            return reports.pending(db, cid), [(t.id, transfer_for_client(db, t)) for t in
                                              transfers.list_transfers(db, cid, "pending")]

        pend, trs = await in_db(f)
        if not (pend["payments"] or pend["returns"] or trs):
            await m.answer("Заявок, ожидающих решения, нет.")
            return
        for tid, text in trs:
            await m.answer(text, reply_markup=kb([("✅ Получил", f"t:ok:{tid}"), ("❌ Отказаться", f"t:no:{tid}")]))
        for p in pend["payments"]:
            await m.answer(f"💵 Оплата №{p.id} на {fmt_money(p.amount, p.currency)} — ждёт подтверждения владельца.",
                           reply_markup=kb([("Отменить заявку", f"cp:{p.id}")]))
        for rr in pend["returns"]:
            await m.answer(f"↩️ Возврат №{rr.id} — ждёт решения владельца.",
                           reply_markup=kb([("Отменить заявку", f"cr:{rr.id}")]))

    @r.callback_query(F.data.regexp(r"^c(p|r):\d+$"))
    async def c_cancel_req(cb: CallbackQuery):
        role, cid = await who(cb.from_user.id)
        if role != "client":
            await cb.answer("Нет доступа", show_alert=True)
            return
        kind, sid = cb.data[1], int(cb.data[3:])
        svc = payments if kind == "p" else returns
        try:
            d = await in_db(lambda db: svc.client_cancel(db, sid, cid))
        except DomainError as err:
            await cb.answer(err.message, show_alert=True)
            return
        await cb.message.edit_text("Заявка отменена." if d.changed else "Заявка уже обработана.")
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
            rs = [(x.id, return_for_owner(db, x)) for x in returns.list_requests(db, "pending")]
            waiting = len(transfers.list_transfers(db, status="pending"))
            return ps, rs, waiting

        ps, rs, waiting = await in_db(f)
        if not ps and not rs:
            await m.answer("Новых заявок на оплату и возврат нет." +
                           (f"\nПередач, ждущих подтверждения клиентов: {waiting}." if waiting else ""))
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
        await m.answer("👥 Клиенты (баланс: плюс — долг клиента):", reply_markup=kb(*buttons))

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
            return tx.report_text(c.name, rep) + "\n\n" + tx.history_text(rep["history"], 10)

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

    @r.message(F.text)
    async def fallback(m: Message, state: FSMContext):
        role, _ = await who(m.from_user.id)
        if role == "owner":
            await m.answer("Выберите действие в меню.", reply_markup=OWNER_MENU)
        elif role == "client":
            await m.answer("Выберите действие в меню.", reply_markup=CLIENT_MENU)
        else:
            await m.answer(NOT_LINKED)

    return r
