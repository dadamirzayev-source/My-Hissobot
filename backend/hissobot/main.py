"""Одно серверное приложение: API + Telegram-бот + курс ЦБ.

Запуск: uvicorn hissobot.main:app --host 0.0.0.0 --port 8000
"""

import asyncio
import contextlib
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from hissobot.api.routes import api, public
from hissobot.api.webapp import page as tma_page, tma
from hissobot.config import settings
from hissobot.db import SessionLocal
from hissobot.errors import DomainError
from hissobot.services import auth, rates
from hissobot.services.notify import Notifier

log = logging.getLogger("hissobot")


def _update_rate():
    with SessionLocal() as db:
        rates.fetch_and_save(db)


async def rate_loop():
    while True:
        await asyncio.to_thread(_update_rate)
        await asyncio.sleep(3 * 60 * 60)


async def set_menu_button(bot):
    """Кнопка «Приложение» слева от поля ввода в боте открывает мини-приложение."""
    from aiogram.types import MenuButtonCommands, MenuButtonWebApp, WebAppInfo

    try:
        if settings.webapp_url.startswith("https://"):
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="📱 Nano", web_app=WebAppInfo(url=settings.webapp_url)))
        else:
            await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    except Exception:
        log.exception("Не удалось поставить кнопку мини-приложения")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as db:
        auth.bootstrap_owners(db)
    tasks = []
    bot = None
    if settings.rates_enabled:
        tasks.append(asyncio.create_task(rate_loop()))
    if settings.bot_token:
        from hissobot.bot.handlers import build

        bot, dp, app.state.notifier = build(settings.bot_token)
        try:
            me = await bot.get_me()
            settings.bot_username = me.username or settings.bot_username
        except Exception:
            log.exception("Не удалось связаться с Telegram")
        await set_menu_button(bot)
        tasks.append(asyncio.create_task(dp.start_polling(bot, handle_signals=False)))
        if settings.daily_report_time:
            from hissobot.bot.daily import daily_loop

            tasks.append(asyncio.create_task(daily_loop(bot)))
        if settings.backup_time:
            from hissobot.bot.backup_job import backup_loop

            tasks.append(asyncio.create_task(backup_loop(bot)))
    else:
        log.warning("BOT_TOKEN не задан — бот не запущен")
    yield
    for t in tasks:
        t.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await t
    if bot:
        await bot.session.close()


def create_app(with_lifespan: bool = True) -> FastAPI:
    app = FastAPI(title="MY HISSOBOT API", version="2.0", lifespan=lifespan if with_lifespan else None)
    app.state.notifier = Notifier()
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def slow_log(request: Request, call_next):
        """Медленные запросы пишем в журнал: docker compose logs app | grep МЕДЛЕННО"""
        t0 = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - t0) * 1000
        if ms > 1500:
            logging.getLogger("hissobot").warning("МЕДЛЕННО %s %s — %.0f мс", request.method, request.url.path, ms)
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "Проверьте введённые данные", "errors": exc.errors()}, status_code=422)

    app.include_router(public)
    app.include_router(api)
    app.include_router(tma)
    app.include_router(tma_page)
    os.makedirs(settings.media_dir, exist_ok=True)

    @app.get("/media/receipts/{rest:path}", include_in_schema=False)
    def no_public_receipts(rest: str):
        # чеки лежат в media/receipts, но наружу без входа их не отдаём
        return JSONResponse({"detail": "Не найдено"}, status_code=404)

    app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
    return app


app = create_app()
