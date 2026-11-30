import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.botapp import bot
from app.config import TZ_NAME, WEBAPP_URL
from app.db import SessionLocal
from app.models import Setting, User
from app.services import fmt, get_settings, rating, window_info

log = logging.getLogger("jobs")


def cont_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="💰 Pul ishlashni davom ettirish", web_app=WebAppInfo(url=WEBAPP_URL))]])


async def broadcast(text: str, ids=None, kb=True):
    """Foydalanuvchilarga bot orqali (kanalga emas) xabar. ids=None — hammaga."""
    async with SessionLocal() as s:
        q = select(User.id).where(User.is_banned.is_(False))
        if ids is not None:
            q = q.where(User.id.in_(ids))
        uids = list((await s.execute(q)).scalars())
    ok = fail = 0
    for uid in uids:
        for _ in range(2):
            try:
                await bot.send_message(uid, text, reply_markup=cont_kb() if kb else None)
                ok += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except Exception:  # noqa: BLE001
                fail += 1
                break
        await asyncio.sleep(0.04)
    return ok, fail


async def claim(key: str) -> bool:
    async with SessionLocal() as s:
        s.add(Setting(key=key, value="1"))
        try:
            await s.commit()
            return True
        except IntegrityError:
            await s.rollback()
            return False


async def award_ratings(st: dict):
    """Oy reytingi g'oliblariga (top-3 yutuq / top-3 taklif) sovg'a — balansga tushadi."""
    msgs = []
    async with SessionLocal() as s:
        win, inv = await rating(s)
        for rows, key, title in ((win, "rating_win_", "🏆 Oyning eng ko'p yutganlari"),
                                 (inv, "rating_ref_", "🤝 Eng ko'p do'st taklif qilganlar")):
            for i, (uid, _) in enumerate(rows[:3], 1):
                amt = st[f"{key}{i}"]
                u = await s.get(User, uid)
                if amt > 0 and u:
                    u.balance += amt
                    msgs.append((uid, f"🎁 {title} reytingida <b>{i}-o'rin</b>! 🎉\n💰 Sovg'a: <b>{fmt(amt)} so'm</b> balansingizga qo'shildi."))
        await s.commit()
    for uid, t in msgs:
        try:
            await bot.send_message(uid, t, reply_markup=cont_kb())
        except Exception:  # noqa: BLE001
            pass


async def tick():
    async with SessionLocal() as s:
        st = await get_settings(s)
    now = datetime.now(ZoneInfo(TZ_NAME))
    w = window_info(st)
    tag = f"{w['start']:%Y%m%d%H}"
    if not w["open"]:
        if 0 < (w["start"] - now).total_seconds() <= 3600 and await claim("n_rem_" + tag):
            await broadcast(f"⏰ <b>1 soatdan keyin</b> pul yechish oynasi ochiladi!\n🗓 {w['start']:%d.%m.%Y %H:%M} — {w['end']:%H:%M}\n"
                            "💳 Kartangizni tayyorlab qo'ying va 🎰 omadingizni sinab, 💰 pul ishlashni davom ettiring!")
        p = window_info(st, now - timedelta(minutes=10))
        if p["open"] and await claim(f"n_close_{p['start']:%Y%m%d%H}"):
            await broadcast("🔒 Yechish oynasi yopildi. Balansingiz saqlanadi.\n🔥 Pul ishlashni davom ettiring — keyingi oyda yana imkon bor!")
    elif await claim("n_open_" + tag):
        await award_ratings(st)
        await broadcast(f"🟢 <b>Pul yechish oynasi ochildi!</b> 💸\n⏳ {w['end']:%d.%m.%Y %H:%M} gacha so'rov yuboring.\n"
                        "🏆 Oy reytingi g'oliblariga sovg'alar balansga tushdi 🎁")


async def loop():
    await asyncio.sleep(5)
    while True:
        try:
            await tick()
        except Exception:  # noqa: BLE001
            log.exception("jobs.tick")
        await asyncio.sleep(30)
