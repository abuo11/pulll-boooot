"""Premium (custom) emoji: admin xaritasi + botdagi barcha matn va tugmalarga avtomatik qo'llash."""
import re

from aiogram.client.default import Default
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy import select

from app.db import SessionLocal
from app.models import EmojiMap

ALL = ("🎰 🎁 💰 💸 👥 📋 🏠 🏆 🤝 🎟 ✅ ❌ ⚠️ ⏰ 🔒 🗓 💳 🎉 😔 💎 🔥 ⭐ 📢 🎨 🛠 📊 ⚙️ ⬅️ ➕ 🗑 ⏸ ▶️ "
       "🟢 ⚪️ 🚫 👤 🆔 ⏳ 🔎 ✏️ 🥇 🥈 🥉 🧪 🌙 👈 ❗️ 👁 🎯 📌").split()
EMOJI: dict = {}
_rx = None


def norm(c: str) -> str:
    return c.replace("\ufe0f", "")


def rebuild():
    global _rx
    keys = sorted(EMOJI, key=len, reverse=True)
    _rx = re.compile("(" + "|".join(re.escape(k) + "\ufe0f?" for k in keys) + ")") if keys else None


async def load():
    async with SessionLocal() as s:
        rows = (await s.execute(select(EmojiMap))).scalars().all()
    EMOJI.clear()
    EMOJI.update({norm(r.char): r.custom_id for r in rows})
    rebuild()


def apply(text: str) -> str:
    if not _rx or not text:
        return text
    out = []
    for p in re.split(r"(<[^>]*>)", text):
        out.append(p if p.startswith("<") else _rx.sub(
            lambda m: f'<tg-emoji emoji-id="{EMOJI[norm(m.group(0))]}">{m.group(0)}</tg-emoji>', p))
    return "".join(out)


def split_lead(t: str):
    for k in sorted(EMOJI, key=len, reverse=True):
        for v in (k + "\ufe0f", k):
            if t.startswith(v):
                return EMOJI[k], t[len(v):].lstrip()
    return None, t


async def mw(make_request, bot, method):
    """Bot barcha so'rovlari: matndagi emojilar <tg-emoji>ga, tugma boshidagi emoji ikonkaga aylanadi.
    Telegram rad etsa — asl holda qayta yuboriladi (xabar yo'qolmaydi)."""
    saved, btns = {}, []
    if EMOJI:
        pm = getattr(method, "parse_mode", None)
        if isinstance(pm, Default) or pm in (None, "HTML"):
            for a in ("text", "caption"):
                v = getattr(method, a, None)
                if isinstance(v, str):
                    saved[a] = v
                    setattr(method, a, apply(v))
        mk = getattr(method, "reply_markup", None)
        if isinstance(mk, InlineKeyboardMarkup):
            for row in mk.inline_keyboard:
                for b in row:
                    cid, rest = split_lead(b.text)
                    if cid:
                        btns.append((b, b.text))
                        b.text, b.icon_custom_emoji_id = rest, cid
    try:
        return await make_request(bot, method)
    except TelegramBadRequest:
        if not (saved or btns):
            raise
        for a, v in saved.items():
            setattr(method, a, v)
        for b, t in btns:
            b.text, b.icon_custom_emoji_id = t, None
        return await make_request(bot, method)
