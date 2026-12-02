import html
import re

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, TelegramObject
from sqlalchemy import case, func, select

from app.botapp import BOT_INFO, bot
from app.config import ADMIN_IDS
from app.db import SessionLocal
from app.models import (Reward, SpinLog, Task, TaskDone, User, Withdrawal)
from app.services import fmt, get_settings, now_utc, set_setting, window_info

esc = html.escape


class IsAdmin(BaseFilter):
    async def __call__(self, event: TelegramObject) -> bool:
        return bool(getattr(event, "from_user", None)) and event.from_user.id in ADMIN_IDS


router = Router()
router.message.filter(IsAdmin(), F.chat.type == "private")
router.callback_query.filter(IsAdmin())


class A(StatesGroup):
    user_search = State()
    user_value = State()
    task_chat = State()
    task_url = State()
    task_spins = State()
    reward_label = State()
    reward_amount = State()
    reward_weight = State()
    setting_value = State()
    reject_note = State()


def btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=rows)


BACK = [btn("⬅️ Admin menyu", "adm:home")]


async def show(ev, text, markup=None):
    if isinstance(ev, CallbackQuery):
        try:
            await ev.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as e:
            if "not modified" not in str(e):
                await ev.message.answer(text, reply_markup=markup)
        await ev.answer()
    else:
        await ev.answer(text, reply_markup=markup)


def menu_kb():
    return kb([
        [btn("📊 Statistika", "adm:stats"), btn("👥 Foydalanuvchilar", "adm:users")],
        [btn("📋 Vazifalar", "adm:tasks"), btn("🎁 Mukofotlar", "adm:rewards")],
        [btn("🤝 Referallar", "adm:refs"), btn("⚙️ Sozlamalar", "adm:settings")],
        [btn("💸 So'rovlar", "adm:wd"), btn("📢 Xabar", "adm:bc")],
        [btn("🎟 Promokodlar", "adm:promo"), btn("🎨 Emoji", "adm:emoji")],
        [btn("🧾 Isbot kanal", "adm:proof"), btn("📌 Majburiy obuna", "adm:fc")],
    ])


@router.message(Command("admin"))
async def admin_cmd(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🛠 <b>Admin panel</b>", reply_markup=menu_kb())


@router.callback_query(F.data == "adm:home")
async def admin_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, "🛠 <b>Admin panel</b>", menu_kb())


def to_int(text, minimum=None):
    try:
        v = int(re.sub(r"[\s_]", "", text or ""))
    except ValueError:
        return None
    return v if minimum is None or v >= minimum else None


# ───────────────────────── Statistika ─────────────────────────
@router.callback_query(F.data == "adm:stats")
async def stats(cb: CallbackQuery):
    async with SessionLocal() as s:
        users = await s.scalar(select(func.count()).select_from(User))
        banned = await s.scalar(select(func.count()).select_from(User).where(User.is_banned.is_(True)))
        bal = await s.scalar(select(func.coalesce(func.sum(User.balance), 0)))
        spins = await s.scalar(select(func.count()).select_from(SpinLog))
        won = await s.scalar(select(func.coalesce(func.sum(SpinLog.amount), 0)))
        pend, pend_sum = (await s.execute(select(func.count(), func.coalesce(func.sum(Withdrawal.amount), 0))
                                          .where(Withdrawal.status == "pending"))).one()
        paid = await s.scalar(select(func.coalesce(func.sum(Withdrawal.amount), 0))
                              .where(Withdrawal.status == "approved"))
        tasks = await s.scalar(select(func.count()).select_from(Task).where(Task.is_active.is_(True)))
        done = await s.scalar(select(func.count()).select_from(TaskDone))
    await show(cb, (
        "📊 <b>Statistika</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{users}</b> (bloklangan: {banned})\n"
        f"🎰 Aylantirishlar: <b>{spins}</b>, berilgan mukofot: <b>{fmt(won)}</b> so'm\n"
        f"💰 Foydalanuvchilar balansi jami: <b>{fmt(bal)}</b> so'm\n"
        f"⏳ Kutilayotgan so'rovlar: <b>{pend}</b> ({fmt(pend_sum)} so'm)\n"
        f"✅ Tasdiqlangan so'rovlar jami: <b>{fmt(paid)}</b> so'm\n"
        f"📋 Faol vazifalar: <b>{tasks}</b>, bajarilganlar: <b>{done}</b>"), kb([BACK]))


# ───────────────────────── Foydalanuvchilar ─────────────────────────
async def user_card(uid: int):
    async with SessionLocal() as s:
        u = await s.get(User, uid)
        if not u:
            return None, None
        total = await s.scalar(select(func.count()).select_from(User).where(User.referrer_id == uid))
        valid = await s.scalar(select(func.count()).select_from(User)
                               .where(User.referrer_id == uid, User.ref_valid.is_(True)))
    uname = f"@{esc(u.username)}" if u.username else "—"
    text = (f"👤 <a href=\"tg://user?id={u.id}\">{esc(u.first_name or 'Foydalanuvchi')}</a> ({uname})\n"
            f"🆔 <code>{u.id}</code>\n"
            f"💰 Balans: <b>{fmt(u.balance)}</b> so'm\n🎟 Aylantirish: <b>{u.spins}</b>\n"
            f"🎰 Jami aylantirgan: {u.total_spins}, yutgan: {fmt(u.total_won)} so'm\n"
            f"👥 Takliflar: {total} (faol: {valid})\n"
            f"Holat: {'🚫 Bloklangan' if u.is_banned else '✅ Faol'}" + ("\n⚠️ Takroriy qurilma — referal/yechish bloklangan" if u.dup else ""))
    markup = kb([
        [btn("✅ Blokdan chiqarish" if u.is_banned else "🚫 Bloklash", f"adm:ub:{u.id}")],
        [btn("🎟 Aylantirish ±", f"adm:us:{u.id}"), btn("💰 Balans ±", f"adm:ubal:{u.id}")],
        *([[btn("✅ Dublikat belgisini olib tashlash", f"adm:dup:{u.id}")]] if u.dup else []),
        [btn("🔎 Boshqa foydalanuvchi", "adm:users")], BACK])
    return text, markup


@router.callback_query(F.data == "adm:users")
async def users(cb: CallbackQuery, state: FSMContext):
    await state.set_state(A.user_search)
    async with SessionLocal() as s:
        last = (await s.execute(select(User).order_by(User.created_at.desc()).limit(10))).scalars().all()
    lines = "\n".join(f"• <code>{u.id}</code> {esc(u.first_name or '')}" for u in last) or "—"
    await show(cb, f"👥 <b>Foydalanuvchilar</b>\n\nID yoki @username yuboring.\n\nOxirgi qo'shilganlar:\n{lines}",
               kb([BACK]))


@router.message(A.user_search)
async def user_find(m: Message, state: FSMContext):
    q = (m.text or "").strip()
    async with SessionLocal() as s:
        if q.isdigit():
            u = await s.get(User, int(q))
        else:
            u = (await s.execute(select(User).where(func.lower(User.username) == q.lstrip("@").lower()))).scalar_one_or_none()
    if not u:
        await m.answer("Topilmadi. ID yoki @username ni qayta yuboring.", reply_markup=kb([BACK]))
        return
    await state.clear()
    text, markup = await user_card(u.id)
    await m.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("adm:ub:"))
async def user_ban(cb: CallbackQuery):
    uid = int(cb.data.split(":")[2])
    async with SessionLocal() as s:
        u = await s.get(User, uid)
        u.is_banned = not u.is_banned
        await s.commit()
    text, markup = await user_card(uid)
    await show(cb, text, markup)


@router.callback_query(F.data.startswith(("adm:us:", "adm:ubal:")))
async def user_edit_ask(cb: CallbackQuery, state: FSMContext):
    _, kind, uid = cb.data.split(":")
    await state.set_state(A.user_value)
    await state.update_data(uid=int(uid), field="spins" if kind == "us" else "balance")
    what = "aylantirish soni" if kind == "us" else "balans (so'm)"
    await show(cb, f"Qo'shiladigan {what} ni yuboring. Ayirish uchun minus bilan (masalan: -5).", kb([BACK]))


@router.message(A.user_value)
async def user_edit_do(m: Message, state: FSMContext):
    v = to_int(m.text)
    if v is None:
        await m.answer("Butun son yuboring.")
        return
    data = await state.get_data()
    async with SessionLocal() as s:
        u = await s.get(User, data["uid"])
        setattr(u, data["field"], max(0, getattr(u, data["field"]) + v))
        await s.commit()
    await state.clear()
    text, markup = await user_card(data["uid"])
    await m.answer(text, reply_markup=markup)


# ───────────────────────── Vazifalar ─────────────────────────
def parse_chat_ref(t: str):
    t = (t or "").strip()
    if re.fullmatch(r"-?\d{5,}", t):
        return int(t)
    m = re.fullmatch(r"(?:https?://)?(?:t|telegram)\.me/([A-Za-z][A-Za-z0-9_]{3,})/?", t)
    if m:
        return "@" + m.group(1)
    if re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{3,}", t):
        return t
    return None


async def tasks_view(ev):
    async with SessionLocal() as s:
        ts = (await s.execute(select(Task).order_by(Task.id))).scalars().all()
    lines, rows = [], []
    for t in ts:
        lines.append(f"{'🟢' if t.is_active else '⚪️'} #{t.id} {esc(t.title)} — +{t.spins} aylantirish")
        rows.append([btn(f"{'⏸ O‘chirish' if t.is_active else '▶️ Yoqish'} #{t.id}", f"adm:tt:{t.id}"),
                     btn(f"🗑 #{t.id}", f"adm:td:{t.id}")])
    rows += [[btn("➕ Vazifa qo'shish", "adm:ta")], BACK]
    await show(ev, "📋 <b>Vazifalar</b>\n\n" + ("\n".join(lines) or "Hali vazifa yo'q."), kb(rows))


@router.callback_query(F.data == "adm:tasks")
async def tasks_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await tasks_view(cb)


@router.callback_query(F.data.startswith("adm:tt:"))
async def task_toggle(cb: CallbackQuery):
    async with SessionLocal() as s:
        t = await s.get(Task, int(cb.data.split(":")[2]))
        if t:
            t.is_active = not t.is_active
            await s.commit()
    await tasks_view(cb)


@router.callback_query(F.data.startswith("adm:td:"))
async def task_delete(cb: CallbackQuery):
    async with SessionLocal() as s:
        t = await s.get(Task, int(cb.data.split(":")[2]))
        if t:
            await s.delete(t)
            await s.commit()
    await tasks_view(cb)


@router.callback_query(F.data == "adm:ta")
async def task_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(A.task_chat)
    await show(cb, "Kanalni yuboring: <code>@username</code>, <code>t.me/username</code> havolasi yoki "
                   "maxfiy kanal uchun ID (<code>-100...</code>).\n\n⚠️ Bot shu kanalda <b>admin</b> bo'lishi shart.",
               kb([BACK]))


@router.message(A.task_chat)
async def task_chat(m: Message, state: FSMContext):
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
        await state.update_data(url=f"https://t.me/{chat.username}")
        await state.set_state(A.task_spins)
        await m.answer("Bu vazifa necha ta bepul aylantirish bersin? (son yuboring)")
    else:
        await state.set_state(A.task_url)
        await m.answer("Bu maxfiy kanal. Qo'shilish havolasini yuboring (<code>https://t.me/+...</code>).")


@router.message(A.task_url)
async def task_url(m: Message, state: FSMContext):
    url = (m.text or "").strip()
    if not url.startswith("https://t.me/"):
        await m.answer("Havola https://t.me/ bilan boshlanishi kerak.")
        return
    await state.update_data(url=url)
    await state.set_state(A.task_spins)
    await m.answer("Bu vazifa necha ta bepul aylantirish bersin? (son yuboring)")


@router.message(A.task_spins)
async def task_spins(m: Message, state: FSMContext):
    n = to_int(m.text, 1)
    if n is None or n > 1000:
        await m.answer("1 dan 1000 gacha son yuboring.")
        return
    d = await state.get_data()
    async with SessionLocal() as s:
        s.add(Task(title=d["title"], chat_id=d["chat_id"], url=d["url"], spins=n))
        await s.commit()
    await state.clear()
    await m.answer("✅ Vazifa qo'shildi.", reply_markup=kb([[btn("📋 Vazifalar", "adm:tasks")], BACK]))


# ───────────────────────── Mukofotlar ─────────────────────────
async def rewards_view(ev):
    async with SessionLocal() as s:
        rs = (await s.execute(select(Reward).order_by(Reward.sort, Reward.id))).scalars().all()
    total = sum(r.weight for r in rs if r.is_active) or 1
    lines, rows = [], []
    for r in rs:
        p = f"{r.weight * 100 / total:.1f}%" if r.is_active else "o'chiq"
        lines.append(f"{'🟢' if r.is_active else '⚪️'} #{r.id} {esc(r.label)} — {fmt(r.amount)} so'm, og'irlik {r.weight} ({p}){f', kafolat har {r.pity} ta' if r.pity else ''}{' 💎' if r.kind == 'jackpot' else ''}")
        rows.append([btn(f"{'⏸' if r.is_active else '▶️'} #{r.id}", f"adm:rt:{r.id}"), btn(f"🗑 #{r.id}", f"adm:rd:{r.id}")])
    rows += [[btn("➕ Mukofot qo'shish", "adm:ra")], BACK]
    await show(ev, "🎁 <b>Mukofotlar (g'ildirak)</b>\n\n" + ("\n".join(lines) or "Mukofot yo'q."), kb(rows))


@router.callback_query(F.data == "adm:rewards")
async def rewards_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await rewards_view(cb)


@router.callback_query(F.data.startswith("adm:rt:"))
async def reward_toggle(cb: CallbackQuery):
    async with SessionLocal() as s:
        r = await s.get(Reward, int(cb.data.split(":")[2]))
        if r:
            r.is_active = not r.is_active
            await s.commit()
    await rewards_view(cb)


@router.callback_query(F.data.startswith("adm:rd:"))
async def reward_delete(cb: CallbackQuery):
    async with SessionLocal() as s:
        r = await s.get(Reward, int(cb.data.split(":")[2]))
        if r:
            await s.delete(r)
            await s.commit()
    await rewards_view(cb)


@router.callback_query(F.data == "adm:ra")
async def reward_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(A.reward_label)
    await show(cb, "G'ildirakda ko'rinadigan nomni yuboring (masalan: <code>5 000 so'm</code>, 20 belgigacha).", kb([BACK]))


@router.message(A.reward_label)
async def reward_label(m: Message, state: FSMContext):
    t = (m.text or "").strip()
    if not t or len(t) > 20:
        await m.answer("Nom 1–20 belgi bo'lsin.")
        return
    await state.update_data(label=t)
    await state.set_state(A.reward_amount)
    await m.answer("Yutuq summasi (so'm). Yutuqsiz sektor uchun 0 yuboring.")


@router.message(A.reward_amount)
async def reward_amount(m: Message, state: FSMContext):
    v = to_int(m.text, 0)
    if v is None:
        await m.answer("0 yoki undan katta butun son yuboring.")
        return
    await state.update_data(amount=v)
    await state.set_state(A.reward_weight)
    await m.answer("Tushish og'irligi (1–1000). Katta son — tez-tez tushadi.")


@router.message(A.reward_weight)
async def reward_weight(m: Message, state: FSMContext):
    w = to_int(m.text, 1)
    if w is None or w > 1000:
        await m.answer("1 dan 1000 gacha son yuboring.")
        return
    d = await state.get_data()
    async with SessionLocal() as s:
        mx = await s.scalar(select(func.coalesce(func.max(Reward.sort), -1)))
        s.add(Reward(label=d["label"], amount=d["amount"], weight=w, sort=mx + 1))
        await s.commit()
    await state.clear()
    await m.answer("✅ Mukofot qo'shildi.", reply_markup=kb([[btn("🎁 Mukofotlar", "adm:rewards")], BACK]))


# ───────────────────────── Referallar ─────────────────────────
@router.callback_query(F.data == "adm:refs")
async def refs(cb: CallbackQuery):
    async with SessionLocal() as s:
        total = await s.scalar(select(func.count()).select_from(User).where(User.referrer_id.isnot(None)))
        valid = await s.scalar(select(func.count()).select_from(User).where(User.ref_valid.is_(True)))
        st = await get_settings(s)
        rows = (await s.execute(
            select(User.referrer_id, func.count(), func.sum(case((User.ref_valid.is_(True), 1), else_=0)))
            .where(User.referrer_id.isnot(None)).group_by(User.referrer_id)
            .order_by(func.count().desc()).limit(10))).all()
    top = "\n".join(f"{i}. <a href=\"tg://user?id={r[0]}\">{r[0]}</a> — {r[1]} ta (faol: {int(r[2] or 0)})"
                    for i, r in enumerate(rows, 1)) or "—"
    await show(cb, (f"🤝 <b>Referallar</b>\n\nJami takliflar: <b>{total}</b>\nFaol (1-vazifa bajargan): <b>{valid}</b>\n"
                    f"Yechish uchun kerak: <b>{st['required_refs']}</b> ta faol do'st\n\n🏆 Eng ko'p taklif qilganlar:\n{top}"),
               kb([BACK]))


# ───────────────────────── Sozlamalar ─────────────────────────
SETTING_LABELS = {
    "welcome_spins": "Yangi foydalanuvchiga aylantirish",
    "daily_spins": "Kunlik bepul aylantirish (0 = o'chiq)",
    "min_withdraw": "Minimal yechish summasi (so'm)",
    "required_refs": "Kerakli faol do'stlar soni",
    "ref_bonus_spins": "Faol do'st uchun bonus aylantirish",
    "leave_mult": "Kanaldan chiqsa jarima: olingan aylantirish × necha (1 yoki 2)",
    "leave_extra": "Kanaldan chiqsa jarima: qo'shimcha aylantirish (+)",
    "withdraw_day": "Yechish oynasi: oyning qaysi kuni (1-31)",
    "withdraw_hour": "Yechish oynasi: ochilish soati (0-23)",
    "withdraw_hours": "Yechish oynasi: davomiyligi, soat (1-72)",
    "jackpot_chance": "Jackpot ehtimoli (100 000 aylantirishda necha marta)",
    "rating_win_1": "🏆 Reyting (yutuq) 1-o'rin sovg'asi, so'm", "rating_win_2": "🏆 Reyting (yutuq) 2-o'rin sovg'asi", "rating_win_3": "🏆 Reyting (yutuq) 3-o'rin sovg'asi",
    "rating_ref_1": "🤝 Reyting (taklif) 1-o'rin sovg'asi, so'm", "rating_ref_2": "🤝 Reyting (taklif) 2-o'rin sovg'asi", "rating_ref_3": "🤝 Reyting (taklif) 3-o'rin sovg'asi",
}
BOUNDS = {"withdraw_day": (1, 31), "withdraw_hour": (0, 23), "withdraw_hours": (1, 72)}


@router.callback_query(F.data == "adm:settings")
async def settings_view(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    async with SessionLocal() as s:
        st = await get_settings(s)
    w = window_info(st)
    text = ("⚙️ <b>Sozlamalar</b>\n\n" + "\n".join(f"• {lbl}: <b>{fmt(st[k])}</b>" for k, lbl in SETTING_LABELS.items())
            + f"\n\n🗓 Yechish oynasi: {'🟢 ochiq' if w['open'] else '🔒 yopiq'} — {w['start']:%d.%m.%Y %H:%M} → {w['end']:%d.%m.%Y %H:%M}")
    rows = [[btn(f"✏️ {lbl}", f"adm:set:{k}")] for k, lbl in SETTING_LABELS.items()] + [BACK]
    await show(cb, text, kb(rows))


@router.callback_query(F.data.startswith("adm:set:"))
async def setting_ask(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":")[2]
    if key not in SETTING_LABELS:
        await cb.answer("Noma'lum sozlama", show_alert=True)
        return
    await state.set_state(A.setting_value)
    await state.update_data(key=key)
    await show(cb, f"<b>{SETTING_LABELS[key]}</b> uchun yangi qiymat (0 yoki undan katta butun son):", kb([BACK]))


@router.message(A.setting_value)
async def setting_set(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    lo, hi = BOUNDS.get(key, (0, 10**9))
    v = to_int(m.text, lo)
    if v is None or v > hi:
        await m.answer(f"{lo} dan {hi} gacha butun son yuboring.")
        return
    async with SessionLocal() as s:
        await set_setting(s, key, v)
    await state.clear()
    await m.answer("✅ Saqlandi.", reply_markup=kb([[btn("⚙️ Sozlamalar", "adm:settings")], BACK]))


# ───────────────────────── So'rovlar ─────────────────────────
@router.callback_query(F.data == "adm:wd")
async def wd_view(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    async with SessionLocal() as s:
        rows = (await s.execute(select(Withdrawal, User).join(User, User.id == Withdrawal.user_id)
                                .where(Withdrawal.status == "pending").order_by(Withdrawal.id).limit(10))).all()
        cnt = await s.scalar(select(func.count()).select_from(Withdrawal).where(Withdrawal.status == "pending"))
    if not rows:
        await show(cb, "💸 <b>So'rovlar</b>\n\nKutilayotgan so'rov yo'q.", kb([BACK]))
        return
    blocks, btns = [], []
    for w, u in rows:
        blocks.append(f"#{w.id} • <a href=\"tg://user?id={u.id}\">{esc(u.first_name or str(u.id))}</a> (<code>{u.id}</code>)\n"
                      f"💰 {fmt(w.amount)} so'm\n💳 <code>{w.card}</code>")
        btns.append([btn(f"✅ #{w.id}", f"adm:wa:{w.id}"), btn(f"❌ #{w.id}", f"adm:wr:{w.id}")])
    await show(cb, f"💸 <b>Kutilayotgan so'rovlar ({cnt})</b>\n\n" + "\n\n".join(blocks), kb(btns + [BACK]))


@router.callback_query(F.data.startswith("adm:wa:"))
async def wd_approve(cb: CallbackQuery, state: FSMContext):
    wid = int(cb.data.split(":")[2])
    async with SessionLocal() as s:
        w = (await s.execute(select(Withdrawal).where(Withdrawal.id == wid).with_for_update())).scalar_one_or_none()
        if not w or w.status != "pending":
            await cb.answer("Bu so'rov allaqachon ko'rib chiqilgan", show_alert=True)
            return
        w.status, w.reviewed_at = "approved", now_utc()
        uid, amount = w.user_id, w.amount
        await s.commit()
    try:
        await bot.send_message(uid, f"✅ <b>{fmt(amount)} so'm</b> so'rovingiz tasdiqlandi.")
    except Exception:  # noqa: BLE001
        pass
    await wd_view(cb, state)


@router.callback_query(F.data.startswith("adm:wr:"))
async def wd_reject_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(A.reject_note)
    await state.update_data(wid=int(cb.data.split(":")[2]))
    await show(cb, "Rad etish sababini yuboring (sababsiz bo'lsa <code>-</code>). Summa foydalanuvchi balansiga qaytariladi.",
               kb([[btn("⬅️ Bekor qilish", "adm:wd")]]))


@router.message(A.reject_note)
async def wd_reject_do(m: Message, state: FSMContext):
    wid = (await state.get_data())["wid"]
    note = (m.text or "").strip()
    note = None if note in ("", "-") else note[:300]
    async with SessionLocal() as s:
        w = (await s.execute(select(Withdrawal).where(Withdrawal.id == wid).with_for_update())).scalar_one_or_none()
        if not w or w.status != "pending":
            await state.clear()
            await m.answer("Bu so'rov allaqachon ko'rib chiqilgan.", reply_markup=kb([BACK]))
            return
        u = await s.get(User, w.user_id)
        u.balance += w.amount
        w.status, w.note, w.reviewed_at = "rejected", note, now_utc()
        uid, amount = w.user_id, w.amount
        await s.commit()
    await state.clear()
    try:
        await bot.send_message(uid, f"❌ <b>{fmt(amount)} so'm</b> so'rovingiz rad etildi, summa balansingizga qaytarildi."
                                    + (f"\nSabab: {esc(note)}" if note else ""))
    except Exception:  # noqa: BLE001
        pass
    await m.answer("✅ Rad etildi, balans qaytarildi.", reply_markup=kb([[btn("💸 So'rovlar", "adm:wd")], BACK]))
