"""Точка входа: веб-программа + Telegram-бот + автообновление курса в одном процессе.

Запуск: uvicorn app.main:app --host 127.0.0.1 --port 8000
"""

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.db import SessionLocal, init_db
from app.services.rates import update_today
from app.web.api import api
from app.web.routes import NeedLogin, router

log = logging.getLogger("hissobot")
RATE_EVERY_SECONDS = 3 * 60 * 60


async def rate_loop():
    while True:
        try:
            with SessionLocal() as db:
                await asyncio.to_thread(update_today, db)
        except Exception:
            log.exception("rate loop")
        await asyncio.sleep(RATE_EVERY_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO)
    init_db()
    tasks = [asyncio.create_task(rate_loop())]
    bot = None
    if settings.bot_token:
        from app.bot.bot import ask_login, build, notify_client

        bot, dp = build()
        try:  # имя бота берём у Telegram, чтобы ссылки для клиентов были верными
            me = await bot.get_me()
            settings.bot_username = me.username or settings.bot_username
        except Exception:
            log.exception("get_me failed")
        app.state.notify_client = lambda op_id: notify_client(bot, op_id)
        if settings.owner_telegram_ids:
            app.state.ask_login = lambda req: ask_login(bot, req)
        tasks.append(asyncio.create_task(dp.start_polling(bot, handle_signals=False)))
    else:
        log.warning("BOT_TOKEN не задан: бот не запущен")
    yield
    for t in tasks:
        t.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await t
    if bot:
        await bot.session.close()


def create_app(run_background: bool = True) -> FastAPI:
    app = FastAPI(title="MY HISSOBOT", lifespan=lifespan if run_background else None,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, max_age=60 * 60 * 24 * 30,
                       https_only=settings.public_url.startswith("https"))

    @app.exception_handler(NeedLogin)
    async def need_login(request: Request, exc: NeedLogin):
        return RedirectResponse("/login", status_code=303)

    app.include_router(api)
    app.include_router(router)
    return app


app = create_app()
