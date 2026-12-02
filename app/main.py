import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.types import BotCommand, BotCommandScopeChat, MenuButtonWebApp, Update, WebAppInfo
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import admin, admin2, admin3, emoji, handlers, jobs, watch
from app.api import router as api_router
from app.botapp import BOT_INFO, bot, dp
from app.config import ADMIN_IDS, WEBAPP_URL, WEBHOOK_SECRET
from app.services import ensure_schema, seed

logging.basicConfig(level=logging.INFO)
ROOT = Path(__file__).resolve().parent.parent / "webapp"

dp.include_router(admin.router)   # admin birinchi — FSM holatlari to'g'ri ishlashi uchun
dp.include_router(admin2.router)
dp.include_router(admin3.router)
dp.include_router(watch.router)   # chat_member: kanaldan chiqib ketishni kuzatish
dp.include_router(handlers.router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not WEBAPP_URL.startswith("https://"):
        raise RuntimeError("WEBAPP_URL (yoki RENDER_EXTERNAL_URL) https:// bilan boshlanishi kerak")
    await ensure_schema()
    await seed()
    bot.session.middleware(emoji.mw)
    job = asyncio.create_task(jobs.loop())
    job2 = asyncio.create_task(watch.loop())
    me = await bot.get_me()
    BOT_INFO.update(id=me.id, username=me.username)
    await bot.set_webhook(f"{WEBAPP_URL}/webhook", secret_token=WEBHOOK_SECRET,
                          allowed_updates=dp.resolve_used_update_types())
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="🎰 Omad", web_app=WebAppInfo(url=WEBAPP_URL)))
    if not ADMIN_IDS:
        logging.warning("ADMIN_IDS bo'sh — /admin hech kimga ishlamaydi")
    try:
        base = [BotCommand(command="start", description="Boshlash"),
                BotCommand(command="promo", description="Promokod kiritish"),
                BotCommand(command="id", description="Mening ID raqamim")]
        await bot.set_my_commands(base)
        for a in ADMIN_IDS:
            await bot.set_my_commands(base + [BotCommand(command="admin", description="Admin panel")],
                                      scope=BotCommandScopeChat(chat_id=a))
    except Exception:  # noqa: BLE001
        logging.exception("set_my_commands xatosi")
    yield
    job.cancel()
    job2.cancel()
    await bot.session.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(api_router)
app.mount("/static", StaticFiles(directory=ROOT), name="static")


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/")
async def index():
    return FileResponse(ROOT / "index.html", headers={"Cache-Control": "no-cache"})


@app.post("/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default="")):
    if x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(403)
    update = Update.model_validate(await request.json(), context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}


@dp.error()
async def on_error(event):
    """Kutilmagan xatolar adminlarga bot orqali yuboriladi (qaysi tugma/buyruq sabab bo'lgani bilan)."""
    logging.getLogger("bot").error("handler xatosi", exc_info=event.exception)
    if "BUTTON_TYPE_INVALID" in str(event.exception):
        return True   # guruh/kanal ichidagi xabarlar; adminni bezovta qilmaymiz
    upd, where = event.update, ""
    if upd.callback_query:
        where = f"tugma: {upd.callback_query.data}"
    elif upd.message:
        where = f"xabar: {(upd.message.text or '')[:60]}"
    body = (where + "\n" if where else "") + repr(event.exception)[:500]
    for a in ADMIN_IDS:
        try:
            await bot.send_message(a, "❗️ <b>Bot xatosi</b>\n<code>" + body.replace("&", "&amp;").replace("<", "&lt;") + "</code>")
        except Exception:  # noqa: BLE001
            pass
    return True
