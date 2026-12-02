import asyncio
import random
import re
import string

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from app import emoji as em
from app.admin import BACK, IsAdmin, btn, esc, kb, show, to_int, user_card
from app.botapp import bot
from app.db import SessionLocal
from app.jobs import broadcast
from app.models import EmojiMap, Promo, User
from app.services import PROOF, set_proof

router = Router()
router.message.filter(IsAdmin(), F.chat.type == "private")
router.callback_query.filter(IsAdmin())
_tasks = set()


class B(StatesGroup):
    bc_ids = State()
    bc_text = State()
    pr_value = State()
    pr_uses = State()
    pr_code = State()
    em_wait = State()
    proof_wait = State()


# ───────── Xabar yuborish ─────────
@router.callback_query(F.data == "adm:bc")
async def bc_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, "📢 <b>Xabar yuborish</b>\n\nKimga yuboramiz?", kb([
        [btn("👥 Hammaga", "adm:bct:all")], [btn("🎯 Tanlangan foydalanuvchilarga", "adm:bct:ids")], BACK]))


def kinds_kb():
    return kb([[btn("📢 Oddiy xabar", "adm:bck:n"), btn("⚠️ Xatolik / ogohlantirish", "adm:bck:e")], BACK])


@router.callback_query(F.data.startswith("adm:bct:"))
async def bc_target(cb: CallbackQuery, state: FSMContext):
    if cb.data.endswith("ids"):
        await state.set_state(B.bc_ids)
        await show(cb, "🎯 Foydalanuvchi ID larini yuboring (bo'sh joy yoki vergul bilan).", kb([BACK]))
    else:
        await state.update_data(ids=None)
        await show(cb, "Xabar turini tanlang:", kinds_kb())


@router.message(B.bc_ids)
async def bc_ids(m: Message, state: FSMContext):
    ids = [int(x) for x in re.findall(r"\d+", m.text or "")]
    if not ids:
        await m.answer("ID topilmadi. Raqamlarni yuboring.")
        return
    await state.update_data(ids=ids)
    await m.answer(f"🎯 {len(ids)} ta foydalanuvchi. Xabar turini tanlang:", reply_markup=kinds_kb())


@router.callback_query(F.data.startswith("adm:bck:"))
async def bc_kind(cb: CallbackQuery, state: FSMContext):
    await state.update_data(kind=cb.data.split(":")[2])
    await state.set_state(B.bc_text)
    await show(cb, "✏️ Xabar matnini yuboring (HTML mumkin: <code>&lt;b&gt;qalin&lt;/b&gt;</code>).", kb([BACK]))


@router.message(B.bc_text)
async def bc_text(m: Message, state: FSMContext):
    d = await state.get_data()
    head = "⚠️ <b>Xatolik haqida ogohlantirish</b>\n\n" if d.get("kind") == "e" else "📢 "
    msg = head + (m.html_text or m.text or "")
    await state.update_data(msg=msg)
    await m.answer("👁 <b>Ko'rinishi:</b>\n\n" + msg, reply_markup=kb([[btn("✅ Yuborish", "adm:bcgo")], BACK]))


@router.callback_query(F.data == "adm:bcgo")
async def bc_go(cb: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    await state.clear()
    if not d.get("msg"):
        await cb.answer("Xabar yo'q", show_alert=True)
        return

    async def run():
        ok, fail = await broadcast(d["msg"], d.get("ids"))
        await bot.send_message(cb.from_user.id, f"📢 Yuborildi: ✅ {ok} ta, ❌ {fail} ta")
    t = asyncio.create_task(run())
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    await show(cb, "⏳ Yuborilmoqda… tugagach natija keladi.", kb([BACK]))


# ───────── Promokodlar ─────────
async def promo_view(ev):
    async with SessionLocal() as s:
        ps = (await s.execute(select(Promo).order_by(Promo.id.desc()).limit(15))).scalars().all()
    lines, rows = [], []
    for p in ps:
        what = f"🎟 {p.value} aylantirish" if p.kind == "spins" else f"💰 {p.value} so'm"
        lines.append(f"{'🟢' if p.is_active else '⚪️'} <code>{esc(p.code)}</code> — {what}, {p.used}/{p.max_uses or '∞'}")
        rows.append([btn(f"{'⏸' if p.is_active else '▶️'} {p.code}", f"adm:prt:{p.id}"), btn("🗑", f"adm:prd:{p.id}")])
    await show(ev, "🎟 <b>Promokodlar</b>\n\n" + ("\n".join(lines) or "Hali yo'q."),
               kb(rows + [[btn("➕ Promokod yaratish", "adm:pra")], BACK]))


@router.callback_query(F.data == "adm:promo")
async def promo_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await promo_view(cb)


@router.callback_query(F.data.regexp(r"^adm:pr[td]:\d+$"))
async def promo_edit(cb: CallbackQuery):
    _, kind, pid = cb.data.split(":")
    async with SessionLocal() as s:
        p = await s.get(Promo, int(pid))
        if p:
            if kind == "prt":
                p.is_active = not p.is_active
            else:
                await s.delete(p)
            await s.commit()
    await promo_view(cb)


@router.callback_query(F.data == "adm:pra")
async def promo_add(cb: CallbackQuery):
    await show(cb, "Promokod nima bersin?", kb([[btn("🎟 Aylantirish", "adm:prk:spins"), btn("💰 So'm", "adm:prk:money")], BACK]))


@router.callback_query(F.data.startswith("adm:prk:"))
async def promo_kind(cb: CallbackQuery, state: FSMContext):
    kind = cb.data.split(":")[2]
    await state.update_data(kind=kind)
    await state.set_state(B.pr_value)
    await show(cb, "Qiymat: nechta aylantirish" if kind == "spins" else "Qiymat: necha so'm", kb([BACK]))


@router.message(B.pr_value)
async def promo_value(m: Message, state: FSMContext):
    v = to_int(m.text, 1)
    if v is None:
        await m.answer("Musbat butun son yuboring.")
        return
    await state.update_data(value=v)
    await state.set_state(B.pr_uses)
    await m.answer("Necha kishi ishlata oladi? (0 = cheksiz)")


@router.message(B.pr_uses)
async def promo_uses(m: Message, state: FSMContext):
    v = to_int(m.text, 0)
    if v is None:
        await m.answer("0 yoki undan katta son yuboring.")
        return
    await state.update_data(uses=v)
    await state.set_state(B.pr_code)
    await m.answer("Kod matnini yuboring (lotin harf/raqam) yoki <code>-</code> — o'zim yarataman.")


@router.message(B.pr_code)
async def promo_code(m: Message, state: FSMContext):
    code = (m.text or "").strip().upper()
    if code == "-":
        code = "".join(random.SystemRandom().choices(string.ascii_uppercase + string.digits, k=8))
    if not re.fullmatch(r"[A-Z0-9_]{3,32}", code):
        await m.answer("Kod 3–32 ta lotin harf/raqam bo'lsin.")
        return
    d = await state.get_data()
    async with SessionLocal() as s:
        if await s.scalar(select(Promo.id).where(Promo.code == code)):
            await m.answer("Bu kod mavjud. Boshqasini yuboring.")
            return
        s.add(Promo(code=code, kind=d["kind"], value=d["value"], max_uses=d["uses"]))
        await s.commit()
    await state.clear()
    await m.answer(f"✅ Promokod tayyor: <code>{code}</code>\nFoydalanuvchi: Mini App → Bosh sahifa yoki <code>/promo {code}</code>",
                   reply_markup=kb([[btn("🎟 Promokodlar", "adm:promo")], BACK]))


# ───────── Emoji sozlash ─────────
async def emoji_view(ev):
    have = [c for c in em.ALL if em.norm(c) in em.EMOJI]
    miss = [c for c in em.ALL if em.norm(c) not in em.EMOJI]
    await show(ev, ("🎨 <b>Premium emoji sozlash</b>\n\n"
                    f"✅ Sozlangan ({len(have)}): {' '.join(have) or '—'}\n\n"
                    f"▫️ Sozlanmagan ({len(miss)}): {' '.join(miss) or '—'}\n\n"
                    "«Qo'shish» ni bosing va <b>premium emojilarni</b> bitta xabarda yuboring — har bir premium emoji "
                    "oddiy emoji o'rniga botdagi hamma matn va tugmalarda ishlatiladi."),
               kb([[btn("➕ Premium emoji qo'shish", "adm:ema")], [btn("🧪 Sinov", "adm:emt"), btn("🗑 Tozalash", "adm:emc")], BACK]))


@router.callback_query(F.data == "adm:emoji")
async def emoji_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await emoji_view(cb)


@router.callback_query(F.data == "adm:ema")
async def emoji_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(B.em_wait)
    await show(cb, "💎 Premium emojilarni yuboring (bitta xabarda bir nechta bo'lishi mumkin).\n"
                   "Tugagach «⬅️ Emoji» ni bosing.", kb([[btn("⬅️ Emoji", "adm:emoji")]]))


@router.message(B.em_wait)
async def emoji_save(m: Message):
    ents = [e for e in (m.entities or []) if e.type == "custom_emoji"]
    if not ents:
        await m.answer("❌ Premium emoji topilmadi. Premium emojini yuboring.")
        return
    async with SessionLocal() as s:
        for e in ents:
            ch = em.norm(e.extract_from(m.text))
            await s.merge(EmojiMap(char=ch, custom_id=e.custom_emoji_id))
        await s.commit()
    await em.load()
    await m.answer(f"✅ {len(ents)} ta premium emoji saqlandi. Yana yuborishingiz mumkin.", reply_markup=kb([[btn("⬅️ Emoji", "adm:emoji")]]))


@router.callback_query(F.data == "adm:emt")
async def emoji_test(cb: CallbackQuery):
    chars = " ".join(c for c in em.ALL if em.norm(c) in em.EMOJI) or "Hali emoji yo'q"
    await bot.send_message(cb.from_user.id, "🧪 Sinov: " + chars)
    await cb.answer("Yuborildi")


@router.callback_query(F.data == "adm:emc")
async def emoji_clear(cb: CallbackQuery):
    async with SessionLocal() as s:
        for r in (await s.execute(select(EmojiMap))).scalars():
            await s.delete(r)
        await s.commit()
    await em.load()
    await emoji_view(cb)


# ───────── Qurilma dublikatini tozalash ─────────
@router.callback_query(F.data.startswith("adm:dup:"))
async def dup_clear(cb: CallbackQuery):
    uid = int(cb.data.split(":")[2])
    async with SessionLocal() as s:
        u = await s.get(User, uid)
        if u:
            u.dup = False
            await s.commit()
    text, markup = await user_card(uid)
    await show(cb, text, markup)


# ───────── Isbot kanal tugmasi ─────────
def norm_channel(t: str):
    t = (t or "").strip()
    m = re.fullmatch(r"@([A-Za-z][A-Za-z0-9_]{3,})", t)
    if m:
        return f"https://t.me/{m.group(1)}"
    m = re.fullmatch(r"(?:https?://)?(?:t|telegram)\.me/([A-Za-z][A-Za-z0-9_]{3,})/?", t)
    if m:
        return f"https://t.me/{m.group(1)}"
    m = re.fullmatch(r"(?:https?://)?(?:t|telegram)\.me/(\+[A-Za-z0-9_-]+|joinchat/[A-Za-z0-9_-]+)/?", t)
    if m:
        return f"https://t.me/{m.group(1)}"
    return None


async def proof_view(ev):
    url = PROOF["url"]
    text = ("🧾 <b>Isbot kanal</b>\n\nBotda (/start) va Mini Appning bosh sahifasida «🧾 Isbot kanal» tugmasi chiqadi. "
            "Bot kanalga hech narsa yozmaydi — tugma faqat havolani ochadi.\n\n"
            + (f"✅ Ulangan: {esc(url)}" if url else "⚪️ Hozircha kanal ulanmagan — tugma ko'rinmaydi."))
    rows = [[btn("✏️ Kanalni almashtirish" if url else "➕ Kanalni ulash", "adm:proofa")]]
    if url:
        rows.append([btn("🗑 Tugmani o'chirish", "adm:proofd")])
    await show(ev, text, kb(rows + [BACK]))


@router.callback_query(F.data == "adm:proof")
async def proof_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await proof_view(cb)


@router.callback_query(F.data == "adm:proofa")
async def proof_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(B.proof_wait)
    await show(cb, "Isbot kanalini yuboring:\n• <code>@kanal_nomi</code>\n• <code>https://t.me/kanal_nomi</code>\n"
                   "• yopiq kanal uchun taklif havolasi <code>https://t.me/+AbCd...</code>",
               kb([[btn("⬅️ Bekor qilish", "adm:proof")]]))


@router.message(B.proof_wait)
async def proof_save(m: Message, state: FSMContext):
    url = norm_channel(m.text)
    if not url:
        await m.answer("❌ Format noto'g'ri. @kanal_nomi yoki t.me havolasini yuboring.")
        return
    await set_proof(url)
    await state.clear()
    await m.answer(f"✅ Isbot kanal ulandi: {esc(url)}", reply_markup=kb([[btn("🧾 Isbot kanal", "adm:proof")], BACK]))


@router.callback_query(F.data == "adm:proofd")
async def proof_del(cb: CallbackQuery):
    await set_proof("")
    await proof_view(cb)
