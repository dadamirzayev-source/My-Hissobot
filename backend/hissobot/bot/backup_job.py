"""Каждый день (по умолчанию в 23:00 по Ташкенту) бот присылает владельцу копию данных:
Excel для чтения и файл .json.gz для восстановления. По воскресеньям — ещё фото товаров и чеков.
Если копия не сделалась — бот пишет об этом."""

import asyncio
import logging
from datetime import datetime, timedelta

from aiogram.types import BufferedInputFile

from hissobot.bot import texts as tx
from hissobot.config import settings
from hissobot.services import auth, backup

log = logging.getLogger("hissobot.backup")


def _owner_chats(db) -> list[int]:
    ids = {o.telegram_id for o in auth.owners(db) if o.telegram_id}
    return sorted(ids | set(settings.owner_telegram_ids))


async def send_backup(bot, photos: bool = False) -> None:
    from hissobot.db import SessionLocal

    def build():
        with SessionLocal() as db:
            return _owner_chats(db), backup.caption(db), backup.build_excel(db), backup.export_json(db)

    chats: list[int] = []
    try:
        chats, caption, xlsx, blob = await asyncio.to_thread(build)
        d = datetime.now(tx.TZ).strftime("%Y-%m-%d")
        for chat in chats:
            await bot.send_document(chat, BufferedInputFile(xlsx, f"nano-energy-{d}.xlsx"), caption=caption)
            await bot.send_document(chat, BufferedInputFile(blob, f"nano-energy-backup-{d}.json.gz"),
                                    caption="🗄 Файл для восстановления всех данных")
        if photos:
            zips = await asyncio.to_thread(backup.media_zips)
            for chat in chats:
                for name, data in zips:
                    await bot.send_document(chat, BufferedInputFile(data, name), caption="🖼 Фото товаров и чеков")
        log.info("Копия отправлена владельцу (%s чатов)", len(chats))
    except Exception as e:
        log.exception("Копия данных не сделалась")
        for chat in chats:
            try:
                await bot.send_message(chat, f"⚠️ Копия данных сегодня не сделалась: {tx.e(str(e))[:300]}\n"
                                             f"Нажмите в приложении «Настройки → Копия сейчас».")
            except Exception:
                pass


def next_run(now: datetime) -> datetime:
    h, m = (int(x) for x in settings.backup_time.split(":"))
    local = now.astimezone(tx.TZ)
    run = local.replace(hour=h, minute=m, second=0, microsecond=0)
    return run if run > local else run + timedelta(days=1)


async def backup_loop(bot) -> None:
    while True:
        now = datetime.now(tx.TZ)
        run = next_run(now)
        await asyncio.sleep((run - now).total_seconds())
        await send_backup(bot, photos=run.weekday() == 6)  # воскресенье — ещё и фото
        await asyncio.sleep(61)
