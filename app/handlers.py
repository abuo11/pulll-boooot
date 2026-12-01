from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from app.config import WEBAPP_URL
from app.db import SessionLocal
from app.services import PROOF, Err, fmt, get_or_create_user, redeem_promo

router = Router()


def open_kb() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="💰 Pul ishlashni davom ettirish", web_app=WebAppInfo(url=WEBAPP_URL))]]
    if PROOF["url"]:
        rows.append([InlineKeyboardButton(text="🧾 Isbot kanal", url=PROOF["url"])])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def start(m: Message, command: CommandObject):
    ref = None
    if command.args and command.args.startswith("ref_") and command.args[4:].isdigit():
        ref = int(command.args[4:])
    async with SessionLocal() as s:
        u, new = await get_or_create_user(s, m.from_user, ref)
    if u.is_banned:
        await m.answer("🚫 Hisobingiz bloklangan.")
        return
    text = (f"Salom, <b>{m.from_user.first_name}</b>! 👋\n\n"
            "🎰 Vazifalarni bajaring, 👥 do'stlaringizni taklif qiling va 🎁 g'ildirakni aylantirib mukofot yuting.\n"
            "💰 Pul ishlashni davom ettiring!\n🎟 Promokod: <code>/promo KOD</code>")
    if new:
        text += "\n\n🎁 Sizga boshlang'ich aylantirish berildi."
    await m.answer(text, reply_markup=open_kb())


@router.message(Command("promo"))
async def promo_cmd(m: Message, command: CommandObject):
    if not command.args:
        await m.answer("🎟 Promokodni shunday yuboring: <code>/promo KOD</code>")
        return
    async with SessionLocal() as s:
        try:
            p = await redeem_promo(s, m.from_user.id, command.args)
        except Err as e:
            await m.answer(f"❌ {e}")
            return
    await m.answer("🎉 Promokod qabul qilindi! " + (f"🎟 +{p.value} aylantirish" if p.kind == "spins" else f"💰 +{fmt(p.value)} so'm"),
                   reply_markup=open_kb())


@router.message(Command("id"))
async def my_id(m: Message):
    await m.answer(f"🆔 Sizning ID: <code>{m.from_user.id}</code>")


@router.message(Command("admin"))
async def admin_denied(m: Message):
    """Admin routeri faqat ADMIN_IDS dagilarga ishlaydi; boshqalarga sababini ko'rsatamiz."""
    from app.config import ADMIN_IDS
    text = (f"⛔ Siz admin emassiz.\n🆔 Sizning ID: <code>{m.from_user.id}</code>\n\n"
            "Render → Environment → <code>ADMIN_IDS</code> ga shu raqamni yozing (bir nechta bo'lsa vergul bilan) "
            "va xizmatni qayta ishga tushiring.")
    if not ADMIN_IDS:
        text += "\n\n⚠️ Hozir ADMIN_IDS bo'sh."
    await m.answer(text)


@router.message()
async def fallback(m: Message):
    await m.answer("Mini Appni ochish uchun tugmani bosing 👇", reply_markup=open_kb())
