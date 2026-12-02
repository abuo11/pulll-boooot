from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from app.botapp import bot
from app.config import WEBAPP_URL
from app.db import SessionLocal
from app.services import PROOF, Err, fmt, get_or_create_user, missing_forced, redeem_promo

router = Router()
# Bot faqat shaxsiy chatda javob beradi: guruh/kanalda web_app tugmasi yuborib bo'lmaydi (BUTTON_TYPE_INVALID)
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")


def open_kb() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="💰 Pul ishlashni davom ettirish", web_app=WebAppInfo(url=WEBAPP_URL))]]
    if PROOF["url"]:
        rows.append([InlineKeyboardButton(text="🧾 Isbot kanal", url=PROOF["url"])])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def gate_kb(miss: list) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"📢 {c['title'][:40]}", url=c["url"])] for c in miss]
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="fs:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


GATE_TEXT = "📌 Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling, so'ng «✅ Tekshirish» ni bosing."


async def gate_block(m: Message) -> bool:
    """Majburiy obuna bajarilmagan bo'lsa kanallar ro'yxatini ko'rsatadi va True qaytaradi."""
    async with SessionLocal() as s:
        miss = await missing_forced(s, bot, m.from_user.id)
    if miss:
        await m.answer(GATE_TEXT, reply_markup=gate_kb(miss))
        return True
    return False


def welcome(name: str, new: bool) -> str:
    text = (f"Salom, <b>{name}</b>! 👋\n\n"
            "🎰 Vazifalarni bajaring, 👥 do'stlaringizni taklif qiling va 🎁 g'ildirakni aylantirib mukofot yuting.\n"
            "💰 Pul ishlashni davom ettiring!\n🎟 Promokod: <code>/promo KOD</code>")
    if new:
        text += "\n\n🎁 Sizga boshlang'ich aylantirish berildi."
    return text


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
    if await gate_block(m):
        return
    await m.answer(welcome(m.from_user.first_name, new), reply_markup=open_kb())


@router.callback_query(F.data == "fs:check")
async def gate_check(cb: CallbackQuery):
    async with SessionLocal() as s:
        miss = await missing_forced(s, bot, cb.from_user.id, fresh=True)
    if miss:
        await cb.answer("Hali hammasiga obuna bo'lmagansiz", show_alert=True)
        try:
            await cb.message.edit_reply_markup(reply_markup=gate_kb(miss))
        except Exception:  # noqa: BLE001
            pass
        return
    await cb.answer("✅ Rahmat!")
    await cb.message.answer(welcome(cb.from_user.first_name, False), reply_markup=open_kb())


@router.message(Command("promo"))
async def promo_cmd(m: Message, command: CommandObject):
    if await gate_block(m):
        return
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
    if await gate_block(m):
        return
    await m.answer("Mini Appni ochish uchun tugmani bosing 👇", reply_markup=open_kb())
