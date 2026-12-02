"""Admin: majburiy obuna kanallari."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from app.admin import BACK, IsAdmin, btn, esc, kb, parse_chat_ref, show
from app.botapp import BOT_INFO, bot
from app.db import SessionLocal
from app.models import ForcedChannel
from app.services import gate_reset

router = Router()
router.message.filter(IsAdmin(), F.chat.type == "private")
router.callback_query.filter(IsAdmin())


class C(StatesGroup):
    chat = State()
    url = State()


async def fc_view(ev):
    async with SessionLocal() as s:
        rows = (await s.execute(select(ForcedChannel).order_by(ForcedChannel.id))).scalars().all()
    lines, btns = [], []
    for c in rows:
        lines.append(f"{'🟢' if c.is_active else '⚪️'} #{c.id} {esc(c.title)}")
        btns.append([btn(f"{'⏸ O‘chirish' if c.is_active else '▶️ Yoqish'} #{c.id}", f"adm:fct:{c.id}"),
                     btn(f"🗑 #{c.id}", f"adm:fcd:{c.id}")])
    await show(ev, "📌 <b>Majburiy obuna</b>\n\nFoydalanuvchi botdan (Mini App va /start) foydalanishi uchun "
                   "quyidagi kanallarning <b>hammasiga</b> obuna bo'lishi shart.\n\n"
                   + ("\n".join(lines) or "Hali kanal qo'shilmagan — majburiy obuna o'chiq."),
               kb(btns + [[btn("➕ Kanal qo'shish", "adm:fca")], BACK]))


@router.callback_query(F.data == "adm:fc")
async def fc_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await fc_view(cb)


@router.callback_query(F.data.regexp(r"^adm:fc[td]:\d+$"))
async def fc_edit(cb: CallbackQuery):
    _, kind, cid = cb.data.split(":")
    async with SessionLocal() as s:
        c = await s.get(ForcedChannel, int(cid))
        if c:
            if kind == "fct":
                c.is_active = not c.is_active
            else:
                await s.delete(c)
            await s.commit()
    gate_reset()
    await fc_view(cb)


@router.callback_query(F.data == "adm:fca")
async def fc_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(C.chat)
    await show(cb, "Kanalni yuboring: <code>@username</code>, <code>t.me/username</code> yoki maxfiy kanal ID si "
                   "(<code>-100...</code>).\n\n⚠️ Bot shu kanalda <b>admin</b> bo'lishi shart (aks holda obunani tekshira olmaydi).",
               kb([[btn("⬅️ Bekor qilish", "adm:fc")]]))


async def _save(m: Message, state: FSMContext, url: str):
    d = await state.get_data()
    async with SessionLocal() as s:
        s.add(ForcedChannel(title=d["title"], chat_id=d["chat_id"], url=url))
        await s.commit()
    gate_reset()
    await state.clear()
    await m.answer("✅ Majburiy obuna kanali qo'shildi.", reply_markup=kb([[btn("📌 Majburiy obuna", "adm:fc")], BACK]))


@router.message(C.chat)
async def fc_chat(m: Message, state: FSMContext):
    ref = parse_chat_ref(m.text)
    if ref is None:
        await m.answer("Format noto'g'ri. @username, t.me/username yoki -100... ID yuboring.")
        return
    try:
        chat = await bot.get_chat(ref)
        me = await bot.get_chat_member(chat.id, BOT_INFO["id"])
    except Exception as e:  # noqa: BLE001
        await m.answer(f"❌ Kanal topilmadi yoki bot u yerda yo'q: {esc(str(e))[:150]}")
        return
    if me.status not in ("administrator", "creator"):
        await m.answer("❌ Bot bu kanalda admin emas. Botni admin qiling va qayta yuboring.")
        return
    await state.update_data(chat_id=str(chat.id), title=chat.title or str(chat.id))
    if chat.username:
        await _save(m, state, f"https://t.me/{chat.username}")
    else:
        await state.set_state(C.url)
        await m.answer("Bu maxfiy kanal. Qo'shilish havolasini yuboring (<code>https://t.me/+...</code>).")


@router.message(C.url)
async def fc_url(m: Message, state: FSMContext):
    url = (m.text or "").strip()
    if not url.startswith("https://t.me/"):
        await m.answer("Havola https://t.me/ bilan boshlanishi kerak.")
        return
    await _save(m, state, url)
