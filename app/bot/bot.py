"""Telegram-бот: меню владельца и меню клиента."""

import logging
from datetime import date
from decimal import Decimal, InvalidOperation

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandObject, CommandStart, Filter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import SessionLocal
from app.models import Category, Client, Currency, Operation, OpStatus, OpType, Product
from app.services import ledger
from app.services.rates import rate_on

log = logging.getLogger(__name__)
router = Router()

# --- кнопки ---
BTN_CLIENTS = "👥 Клиенты"
BTN_RATE = "💱 Курс"
BTN_TOTAL = "📊 Итого"
BTN_MY_DEBT = "💰 Мой долг"
BTN_HISTORY = "📋 История"

OWNER_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=BTN_CLIENTS), KeyboardButton(text=BTN_TOTAL)], [KeyboardButton(text=BTN_RATE)]],
    resize_keyboard=True,
)
CLIENT_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=BTN_MY_DEBT), KeyboardButton(text=BTN_HISTORY)]], resize_keyboard=True
)


def is_owner(user_id: int) -> bool:
    return user_id in settings.owner_telegram_ids


def ikb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows]
    )


def debt_text(bal: ledger.Balance) -> str:
    def line(v, cur):
        if v > 0:
            return f"{ledger.fmt(v, cur)} (вы должны)"
        if v < 0:
            return f"{ledger.fmt(-v, cur)} (переплата)"
        return ledger.fmt(v, cur)

    return f"USD: {line(bal.usd, Currency.USD)}\nСум: {line(bal.uzs, Currency.UZS)}"


def owner_debt_text(bal: ledger.Balance) -> str:
    return f"USD: {ledger.fmt(bal.usd, Currency.USD)}\nСум: {ledger.fmt(bal.uzs, Currency.UZS)}"


def op_line(op: Operation) -> str:
    sign = "+" if op.signed_amount > 0 else "−"
    s = f"{op.op_date.strftime('%d.%m')} {op.label}"
    if op.product:
        s += f": {op.product.name}"
        if op.qty:
            s += f" {op.qty.normalize()}×{ledger.fmt(op.price, op.currency)}"
    s += f"  {sign}{ledger.fmt(abs(op.amount), op.currency)}"
    if op.status != OpStatus.CONFIRMED:
        s += f" [{op.status_label}]"
    return s


# ================= /start =================


@router.message(CommandStart())
async def start(message: Message, command: CommandObject):
    uid = message.from_user.id
    if is_owner(uid):
        await message.answer("Здравствуйте! Меню владельца.", reply_markup=OWNER_KB)
        return
    with SessionLocal() as db:
        client = db.scalar(select(Client).where(Client.telegram_id == uid))
        code = (command.args or "").strip()
        if client is None and code:
            client = db.scalar(select(Client).where(Client.invite_code == code))
            if client is None:
                await message.answer("Код не найден. Попросите ссылку у продавца.")
                return
            if client.telegram_id and client.telegram_id != uid:
                await message.answer("Эта ссылка уже использована. Попросите новую у продавца.")
                return
            client.telegram_id = uid
            db.commit()
            for oid in settings.owner_telegram_ids:
                try:
                    await message.bot.send_message(oid, f"✅ Клиент {client.name} подключился к боту.")
                except Exception:
                    log.warning("owner notify failed")
        if client is None:
            await message.answer("Здравствуйте! Чтобы видеть свой баланс, откройте ссылку, которую дал продавец.")
            return
        await message.answer(f"Здравствуйте, {client.name}!", reply_markup=CLIENT_KB)


# ================= клиент =================


def _client_of(db, uid: int) -> Client | None:
    return db.scalar(select(Client).where(Client.telegram_id == uid))


@router.message(F.text == BTN_MY_DEBT)
async def my_debt(message: Message):
    with SessionLocal() as db:
        c = _client_of(db, message.from_user.id)
        if not c:
            return
        await message.answer("Ваш долг:\n" + debt_text(ledger.client_balance(db, c.id)))


@router.message(F.text == BTN_HISTORY)
async def my_history(message: Message):
    with SessionLocal() as db:
        c = _client_of(db, message.from_user.id)
        if not c:
            return
        ops = [o for o in ledger.client_history(db, c.id, limit=30) if o.status != OpStatus.CANCELLED][:20]
        if not ops:
            await message.answer("Операций пока нет.")
            return
        await message.answer("Последние операции:\n" + "\n".join(op_line(o) for o in ops))


class Dispute(StatesGroup):
    reason = State()


@router.callback_query(F.data.startswith("ok:"))
async def client_ok(cb: CallbackQuery):
    await _client_answer(cb, int(cb.data[3:]), True)


@router.callback_query(F.data.startswith("no:"))
async def client_no(cb: CallbackQuery, state: FSMContext):
    op_id = int(cb.data[3:])
    if await _client_answer(cb, op_id, False):
        await state.set_state(Dispute.reason)
        await state.update_data(op_id=op_id)
        await cb.message.answer("Напишите, пожалуйста, что не так (количество, цена и т.п.).")


@router.message(Dispute.reason)
async def dispute_reason(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    with SessionLocal() as db:
        op = db.get(Operation, data["op_id"])
        if op and op.client.telegram_id == message.from_user.id:
            op.client_comment = message.text
            db.commit()
            await _notify_owners(message.bot, f"✍️ {op.client.name} пишет по операции:\n{op_line(op)}\n«{message.text}»")
    await message.answer("Спасибо, передал продавцу.")


async def _client_answer(cb: CallbackQuery, op_id: int, agree: bool) -> bool:
    with SessionLocal() as db:
        try:
            op = ledger.client_answer(db, op_id, cb.from_user.id, agree)
        except ledger.LedgerError as e:
            await cb.answer(str(e), show_alert=True)
            return False
        op = db.scalars(select(Operation).options(selectinload(Operation.product), selectinload(Operation.client))
                        .where(Operation.id == op_id)).first()
        text = op_line(op)
        name = op.client.name
    await cb.message.edit_text(text + ("\n✅ Вы подтвердили" if agree else "\n❌ Вы не согласны"))
    await cb.answer()
    await _notify_owners(cb.bot, f"{'✅' if agree else '❌'} {name} {'подтвердил' if agree else 'НЕ согласен'}:\n{text}")
    return True


async def _notify_owners(bot: Bot, text: str):
    for oid in settings.owner_telegram_ids:
        try:
            await bot.send_message(oid, text)
        except Exception:
            log.warning("owner notify failed")


async def notify_client(bot: Bot, op_id: int):
    """Сообщить клиенту о новой операции (товар: с кнопками подтверждения)."""
    with SessionLocal() as db:
        op = db.scalars(select(Operation).options(selectinload(Operation.product), selectinload(Operation.client))
                        .where(Operation.id == op_id)).first()
        if not op or not op.client.telegram_id:
            return
        bal = ledger.client_balance(db, op.client_id)
        chat = op.client.telegram_id
        text = f"Новая запись:\n{op_line(op)}\n\nВаш долг теперь:\n{debt_text(bal)}"
        kb = None
        if op.status == OpStatus.PENDING:
            text += "\n\nПодтвердите, что получили товар:"
            kb = ikb([[("✅ Получил", f"ok:{op.id}"), ("❌ Не согласен", f"no:{op.id}")]])
    try:
        await bot.send_message(chat, text, reply_markup=kb)
    except Exception:
        log.warning("client notify failed for op %s", op_id)


# ================= владелец =================


class IsOwner(Filter):
    async def __call__(self, event) -> bool:
        return is_owner(event.from_user.id)


owner_router = Router()
owner_router.message.filter(IsOwner())
owner_router.callback_query.filter(IsOwner())


@owner_router.message(F.text == BTN_RATE)
async def show_rate(message: Message):
    with SessionLocal() as db:
        r = rate_on(db, date.today())
    await message.answer(f"Курс ЦБ: 1 USD = {ledger.fmt(r, Currency.UZS)}" if r else "Курса пока нет.")


@owner_router.message(F.text == BTN_TOTAL)
async def show_total(message: Message):
    with SessionLocal() as db:
        rows = ledger.all_balances(db)
    total = ledger.total_balance(rows)
    await message.answer("Все клиенты должны вам:\n" + owner_debt_text(total))


@owner_router.message(F.text == BTN_CLIENTS)
async def list_clients(message: Message):
    with SessionLocal() as db:
        rows = ledger.all_balances(db)
    if not rows:
        await message.answer("Клиентов пока нет. Добавьте их в веб-программе.")
        return
    buttons = [[(f"{c.name}: {ledger.fmt(b.usd, Currency.USD)} | {ledger.fmt(b.uzs, Currency.UZS)}", f"c:{c.id}")]
               for c, b in rows]
    await message.answer("Клиенты (долг USD | сум):", reply_markup=ikb(buttons))


def client_card(db, client_id: int) -> tuple[str, InlineKeyboardMarkup]:
    c = db.get(Client, client_id)
    bal = ledger.client_balance(db, client_id)
    ops = ledger.client_history(db, client_id, limit=10)
    text = f"👤 {c.name}{' ' + c.phone if c.phone else ''}\nДолг:\n{owner_debt_text(bal)}"
    if ops:
        text += "\n\nПоследние:\n" + "\n".join(op_line(o) for o in ops)
    if not c.telegram_id:
        link = f"https://t.me/{settings.bot_username}?start={c.invite_code}" if settings.bot_username else f"/start {c.invite_code}"
        text += f"\n\nКлиент не подключён к боту. Ссылка для него:\n{link}"
    kb = ikb([
        [("📦 Дал товар", f"a:{client_id}:give_goods")],
        [("💵 Получил деньги", f"a:{client_id}:receive_money"), ("📥 Получил товар", f"a:{client_id}:receive_goods")],
    ])
    return text, kb


@owner_router.callback_query(F.data.startswith("c:"))
async def open_client(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    with SessionLocal() as db:
        text, kb = client_card(db, int(cb.data[2:]))
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


class AddOp(StatesGroup):
    numbers = State()


@owner_router.callback_query(F.data.startswith("a:"))
async def add_op_start(cb: CallbackQuery, state: FSMContext):
    _, cid, t = cb.data.split(":")
    await state.clear()
    await state.update_data(client_id=int(cid), type=t)
    if t in ("give_goods", "receive_goods"):
        with SessionLocal() as db:
            cats = db.scalars(select(Category).order_by(Category.name)).all()
            loose = db.scalar(select(Product.id).where(Product.category_id.is_(None)).limit(1))
        rows = [[(c.name, f"cat:{c.id}")] for c in cats]
        if loose:
            rows.append([("Без категории", "cat:0")])
        if t == "receive_goods":
            rows.append([("Без товара из списка (только сумма)", "p:0")])
        if not rows:
            await cb.message.answer("Сначала добавьте товары в веб-программе.")
        else:
            await cb.message.answer("Выберите категорию:", reply_markup=ikb(rows))
    else:
        await state.set_state(AddOp.numbers)
        await cb.message.answer("Введите сумму, например: 500 или 2 000 000")
    await cb.answer()


@owner_router.callback_query(F.data.startswith("cat:"))
async def pick_category(cb: CallbackQuery):
    cat_id = int(cb.data[4:])
    with SessionLocal() as db:
        stmt = select(Product).order_by(Product.name)
        stmt = stmt.where(Product.category_id.is_(None)) if cat_id == 0 else stmt.where(Product.category_id == cat_id)
        products = db.scalars(stmt).all()
    if not products:
        await cb.answer("В категории нет товаров", show_alert=True)
        return
    await cb.message.edit_text("Выберите товар:", reply_markup=ikb([[(p.name, f"p:{p.id}")] for p in products]))
    await cb.answer()


@owner_router.callback_query(F.data.startswith("p:"))
async def pick_product(cb: CallbackQuery, state: FSMContext):
    pid = int(cb.data[2:])
    await state.update_data(product_id=pid or None)
    await state.set_state(AddOp.numbers)
    if pid:
        await cb.message.edit_text("Введите количество и цену за 1 через пробел, например: 10 15\n"
                                   "или 10 180000")
    else:
        await cb.message.edit_text("Введите сумму, например: 500 или 2 000 000")
    await cb.answer()


def parse_numbers(text: str) -> list[Decimal]:
    """«10 180 000» для суммы — одно число; «10 180000» для товара — два."""
    out = []
    for part in text.replace(",", ".").split():
        try:
            out.append(Decimal(part))
        except InvalidOperation:
            raise ValueError(part)
    return out


@owner_router.message(AddOp.numbers)
async def got_numbers(message: Message, state: FSMContext):
    data = await state.get_data()
    try:
        nums = parse_numbers(message.text or "")
    except ValueError:
        await message.answer("Не понял число. Попробуйте ещё раз.")
        return
    if data.get("product_id"):
        if len(nums) != 2:
            await message.answer("Нужно два числа: количество и цена за 1. Например: 10 15")
            return
        await state.update_data(qty=str(nums[0]), price=str(nums[1]), amount=None)
        summary = f"{nums[0].normalize()} × {nums[1].normalize()}"
    else:
        if not nums:
            await message.answer("Введите сумму.")
            return
        # «2 000 000» -> 2000000
        try:
            amount = Decimal((message.text or "").replace(" ", "").replace(",", "."))
        except InvalidOperation:
            await message.answer("Не понял сумму. Попробуйте ещё раз.")
            return
        await state.update_data(amount=str(amount), qty=None, price=None)
        summary = f"{amount.normalize()}"
    await message.answer(f"{summary}. В какой валюте?", reply_markup=ikb([[("USD $", "cur:USD"), ("Сум", "cur:UZS")]]))


@owner_router.callback_query(F.data.startswith("cur:"))
async def pick_currency(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if "client_id" not in data:
        await cb.answer("Начните заново", show_alert=True)
        return
    await state.clear()
    with SessionLocal() as db:
        try:
            op = ledger.create_operation(
                db,
                client_id=data["client_id"],
                type=OpType(data["type"]),
                currency=Currency(cb.data[4:]),
                amount=Decimal(data["amount"]) if data.get("amount") else None,
                product_id=data.get("product_id"),
                qty=Decimal(data["qty"]) if data.get("qty") else None,
                price=Decimal(data["price"]) if data.get("price") else None,
            )
        except ledger.LedgerError as e:
            await cb.message.edit_text(f"Ошибка: {e}")
            await cb.answer()
            return
        op = db.scalars(select(Operation).options(selectinload(Operation.product), selectinload(Operation.client))
                        .where(Operation.id == op.id)).first()
        bal = ledger.client_balance(db, op.client_id)
        text = f"✅ Сохранено: {op.client.name}\n{op_line(op)}\n\nДолг клиента:\n{owner_debt_text(bal)}"
    await cb.message.edit_text(text, reply_markup=ikb([[("↩️ Отменить", f"x:{op.id}")]]))
    await cb.answer()
    await notify_client(cb.bot, op.id)


@owner_router.callback_query(F.data.startswith("x:"))
async def cancel_op(cb: CallbackQuery):
    with SessionLocal() as db:
        op = ledger.cancel_operation(db, int(cb.data[2:]))
        chat = op.client.telegram_id
        bal = ledger.client_balance(db, op.client_id)
    await cb.message.edit_text(cb.message.text + "\n\n↩️ Отменено")
    await cb.answer()
    if chat:
        try:
            await cb.bot.send_message(chat, f"Продавец отменил одну запись. Ваш долг теперь:\n{debt_text(bal)}")
        except Exception:
            pass


# ---------- подтверждение входа в APK ----------


async def ask_login(bot: Bot, req) -> None:
    text = (f"🔐 Кто-то вошёл с паролем в MY HISSOBOT и ждёт вашего разрешения.\n"
            f"IP: {req.ip}\nУстройство: {req.device or '—'}\n\nРазрешить вход?")
    kb = ikb([[("✅ Разрешить", f"la:{req.id}"), ("⛔ Запретить", f"ld:{req.id}")]])
    sent = 0
    for oid in settings.owner_telegram_ids:
        try:
            await bot.send_message(oid, text, reply_markup=kb)
            sent += 1
        except Exception:
            log.warning("login request notify failed")
    if not sent:
        raise RuntimeError("no owner reachable")


@owner_router.callback_query(F.data.startswith("la:") | F.data.startswith("ld:"))
async def answer_login(cb: CallbackQuery):
    from app.services import login_requests

    approve = cb.data.startswith("la:")
    req = login_requests.answer(cb.data[3:], approve)
    if req is None:
        await cb.message.edit_text(cb.message.text + "\n\n⌛ Запрос устарел или уже обработан.")
    else:
        await cb.message.edit_text(cb.message.text + ("\n\n✅ Вход разрешён" if approve else "\n\n⛔ Вход запрещён"))
    await cb.answer()


def build() -> tuple[Bot, Dispatcher]:
    bot = Bot(settings.bot_token)
    dp = Dispatcher()
    dp.include_router(owner_router)
    dp.include_router(router)
    return bot, dp
