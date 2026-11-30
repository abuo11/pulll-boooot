import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.types import MenuButtonWebApp, Update, WebAppInfo
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import admin, admin2, emoji, handlers, jobs
from app.api import router as api_router
from app.botapp import BOT_INFO, bot, dp
from app.config import WEBAPP_URL, WEBHOOK_SECRET
from app.services import seed

logging.basicConfig(level=logging.INFO)
ROOT = Path(__file__).resolve().parent.parent / "webapp"

dp.include_router(admin.router)   # admin birinchi — FSM holatlari to'g'ri ishlashi uchun
dp.include_router(admin2.router)
dp.include_router(handlers.router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not WEBAPP_URL.startswith("https://"):
        raise RuntimeError("WEBAPP_URL (yoki RENDER_EXTERNAL_URL) https:// bilan boshlanishi kerak")
    await seed()
    bot.session.middleware(emoji.mw)
    job = asyncio.create_task(jobs.loop())
    me = await bot.get_me()
    BOT_INFO.update(id=me.id, username=me.username)
    await bot.set_webhook(f"{WEBAPP_URL}/webhook", secret_token=WEBHOOK_SECRET,
                          allowed_updates=dp.resolve_used_update_types())
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="🎰 Omad", web_app=WebAppInfo(url=WEBAPP_URL)))
    yield
    job.cancel()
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
    """Kutilmagan xatolar adminlarga bot orqali yuboriladi."""
    from app.config import ADMIN_IDS
    logging.getLogger("bot").error("handler xatosi", exc_info=event.exception)
    for a in ADMIN_IDS:
        try:
            await bot.send_message(a, "❗️ <b>Bot xatosi</b>\n<code>" + repr(event.exception)[:500].replace("<", "&lt;") + "</code>")
        except Exception:  # noqa: BLE001
            pass
    return True
