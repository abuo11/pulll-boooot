"""Premium (custom) emoji: admin xaritasi + botdagi barcha matn va tugmalarga avtomatik qo'llash."""
import re

from aiogram.client.default import Default
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select

from app.db import SessionLocal
from app.models import EmojiMap

ALL = ("🎰 🎁 💰 💸 👥 📋 🏠 🏆 🤝 🎟 ✅ ❌ ⚠️ ⏰ 🔒 🗓 💳 🎉 😔 💎 🔥 ⭐ 📢 🎨 🛠 📊 ⚙️ ⬅️ ➕ 🗑 ⏸ ▶️ "
       "🟢 ⚪️ 🚫 👤 🆔 ⏳ 🔎 ✏️ 🥇 🥈 🥉 🧪 🌙 👈 ❗️ 👁 🎯 📌 🧾").split()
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


def _icon_markup(mk):
    """Tugma boshidagi emojini ikonkaga aylantirilgan YANGI klaviatura. Asl tugmalar o'zgarmaydi
    (BACK kabi umumiy tugmalar buzilib qolmasligi uchun). O'zgarish bo'lmasa None."""
    changed, rows = False, []
    for row in mk.inline_keyboard:
        new_row = []
        for b in row:
            cid, rest = split_lead(b.text)
            if cid and rest:
                d = b.model_dump(exclude_none=True)
                d["text"], d["icon_custom_emoji_id"] = rest, cid
                new_row.append(InlineKeyboardButton(**d))
                changed = True
            else:
                new_row.append(b)
        rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=rows) if changed else None


async def mw(make_request, bot, method):
    """Bot barcha so'rovlari: matndagi emojilar <tg-emoji>ga, tugma boshidagi emoji ikonkaga aylanadi.
    Telegram rad etsa: 1) faqat matn emojilari bilan, 2) butunlay asl holda qayta yuboriladi."""
    texts = {}
    new_markup = None
    orig_markup = getattr(method, "reply_markup", None)
    if EMOJI:
        pm = getattr(method, "parse_mode", None)
        if isinstance(pm, Default) or pm in (None, "HTML"):
            for a in ("text", "caption"):
                v = getattr(method, a, None)
                if isinstance(v, str):
                    texts[a] = (v, apply(v))
        if isinstance(orig_markup, InlineKeyboardMarkup):
            new_markup = _icon_markup(orig_markup)
    if not texts and new_markup is None:
        return await make_request(bot, method)

    attempts = [(True, new_markup if new_markup is not None else orig_markup)]
    if new_markup is not None and texts:
        attempts.append((True, orig_markup))      # ikonkasiz, faqat matn emojilari
    attempts.append((False, orig_markup))         # asl holat
    last = None
    for use_text, markup in attempts:
        for a, (orig, conv) in texts.items():
            setattr(method, a, conv if use_text else orig)
        if new_markup is not None:
            method.reply_markup = markup
        try:
            return await make_request(bot, method)
        except TelegramBadRequest as e:
            last = e
    raise last
