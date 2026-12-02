import calendar
import html
import random
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import case, delete, desc, func, select
from sqlalchemy import text as sqltext
from sqlalchemy.exc import IntegrityError

import time

from app.config import ADMIN_IDS, TZ_NAME
from app.db import SessionLocal
from app import emoji
from app.models import (ForcedChannel, Promo, PromoUse, Reward, Setting, SpinLog, Task, TaskDone, User, Withdrawal)

_rng = random.SystemRandom()


class Err(Exception):
    """Foydalanuvchiga ko'rsatiladigan xato."""


DEFAULTS = {
    "welcome_spins": "1",
    "daily_spins": "0",   # kunlik bonus o'chirilgan: aylantirish faqat vazifa/referal/promokoddan
    "min_withdraw": "10000",
    "required_refs": "10",
    "ref_bonus_spins": "1",
    "leave_mult": "1",        # kanaldan chiqib ketsa jarima = olingan_aylantirish × leave_mult + leave_extra
    "leave_extra": "1",       # (standart: 3 ta olgan bo'lsa -4; 2x qilish uchun mult=2, extra=0 → -6)
    "withdraw_day": "30",     # oyning qaysi kuni yechish oynasi ochiladi
    "withdraw_hour": "20",    # ochilish soati (TZ_NAME vaqti bilan)
    "withdraw_hours": "6",
    "jackpot_chance": "20",   # 100 000 aylantirishda necha marta (oyiga faqat 1 marta tushadi)
    "rating_win_1": "100000", "rating_win_2": "50000", "rating_win_3": "25000",
    "rating_ref_1": "100000", "rating_ref_2": "50000", "rating_ref_3": "25000",    # oyna necha soat ochiq turadi (20:00 -> 02:00 = 6 soat)
}

DEFAULT_REWARDS = [  # (label, amount, weight, pity, kind) — pity: har N aylantirishda kamida bitta
    ("😔 Omadsiz", 0, 1000, 0, "normal"),
    ("10 000 so'm", 10000, 100, 0, "normal"),
    ("500 so'm", 500, 700, 0, "normal"),
    ("50 000 so'm", 50000, 17, 0, "normal"),
    ("1 000 so'm", 1000, 500, 0, "normal"),
    ("200 000 so'm", 200000, 5, 10, "normal"),     # ~har 10 ta aylantirishda
    ("2 000 so'm", 2000, 330, 0, "normal"),
    ("25 000 so'm", 25000, 40, 0, "normal"),
    ("5 000 so'm", 5000, 200, 0, "normal"),
    ("300 000 so'm", 300000, 2, 15, "normal"),     # ~har 15 ta aylantirishda
    ("100 000 so'm", 100000, 7, 0, "normal"),
    ("1 000 000 so'm", 1000000, 1, 200, "normal"), # ~har 200 ta aylantirishda
    ("💎 JACKPOT", 5000000, 0, 0, "jackpot"),      # oyiga faqat 1 marta (butun bot bo'yicha)
]


def today():
    return datetime.now(ZoneInfo(TZ_NAME)).date()


def window_info(st: dict, now=None) -> dict:
    """Oylik yechish oynasi: har oy `withdraw_day`-kuni `withdraw_hour`:00 da ochiladi,
    `withdraw_hours` soatdan keyin yopiladi. Qisqa oylarda oxirgi kun olinadi."""
    tz = ZoneInfo(TZ_NAME)
    now = now or datetime.now(tz)
    dur = timedelta(hours=st["withdraw_hours"])

    def start_of(y, m):
        d = min(st["withdraw_day"], calendar.monthrange(y, m)[1])
        return datetime(y, m, d, st["withdraw_hour"], 0, tzinfo=tz)

    starts = []
    for off in (-1, 0, 1):
        y, m = now.year, now.month + off
        if m < 1:
            y, m = y - 1, m + 12
        elif m > 12:
            y, m = y + 1, m - 12
        starts.append(start_of(y, m))
    for a in starts:
        if a <= now < a + dur:
            return {"open": True, "start": a, "end": a + dur}
    nxt = min(a for a in starts if a > now)
    return {"open": False, "start": nxt, "end": nxt + dur}


async def window_state(s, uid: int, st: dict) -> dict:
    w = window_info(st)
    used = False
    if w["open"]:
        used = bool(await s.scalar(select(Withdrawal.id).where(
            Withdrawal.user_id == uid, Withdrawal.created_at >= w["start"],
            Withdrawal.status != "rejected").limit(1)))
    return {"open": w["open"], "used": used,
            "start_iso": w["start"].isoformat(), "end_iso": w["end"].isoformat(),
            "start_text": f"{w['start']:%d.%m.%Y %H:%M}", "end_text": f"{w['end']:%d.%m.%Y %H:%M}"}


async def seed():
    async with SessionLocal() as s:
        for k, v in DEFAULTS.items():
            if await s.get(Setting, k) is None:
                s.add(Setting(key=k, value=v))
        if await s.get(Setting, "rewards_v3") is None:
            await s.execute(delete(Reward))
            for i, (label, amount, weight, pity, kind) in enumerate(DEFAULT_REWARDS):
                s.add(Reward(label=label, amount=amount, weight=weight, pity=pity, kind=kind, sort=i))
            s.add(Setting(key="rewards_v3", value="1"))
            row = await s.get(Setting, "daily_spins")
            if row:
                row.value = "0"
        try:
            await s.commit()
        except IntegrityError:
            await s.rollback()
    await emoji.load()
    await load_proof()


PROOF = {"url": ""}   # «Isbot kanal» tugmasi havolasi (bo'sh bo'lsa tugma ko'rinmaydi)


async def load_proof():
    async with SessionLocal() as s:
        row = await s.get(Setting, "proof_url")
    PROOF["url"] = row.value if row else ""


async def set_proof(url: str):
    async with SessionLocal() as s:
        row = await s.get(Setting, "proof_url")
        if url:
            if row:
                row.value = url
            else:
                s.add(Setting(key="proof_url", value=url))
        elif row:
            await s.delete(row)
        await s.commit()
    PROOF["url"] = url


async def get_settings(s) -> dict:
    d = {k: int(v) for k, v in DEFAULTS.items()}
    for row in (await s.execute(select(Setting))).scalars():
        if row.key in d:
            try:
                d[row.key] = int(row.value)
            except ValueError:
                pass
    return d


async def set_setting(s, key: str, value: int):
    row = await s.get(Setting, key)
    if row:
        row.value = str(value)
    else:
        s.add(Setting(key=key, value=str(value)))
    await s.commit()


async def get_or_create_user(s, tg, ref_id=None):
    """tg: .id .username .first_name atributlari bor ob'ekt. (user, yangi_mi) qaytaradi."""
    u = await s.get(User, tg.id)
    if u:
        name = tg.first_name or ""
        if u.username != tg.username or u.first_name != name:
            u.username, u.first_name = tg.username, name
            await s.commit()
        return u, False
    st = await get_settings(s)
    referrer = ref_id if (ref_id and ref_id != tg.id and await s.get(User, ref_id)) else None
    u = User(id=tg.id, username=tg.username, first_name=tg.first_name or "",
             spins=st["welcome_spins"], referrer_id=referrer)
    s.add(u)
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        return await s.get(User, tg.id), False
    return u, True


async def lock_user(s, uid: int) -> User:
    u = (await s.execute(select(User).where(User.id == uid).with_for_update())).scalar_one_or_none()
    if not u:
        raise Err("Foydalanuvchi topilmadi")
    if u.is_banned:
        raise Err("Hisobingiz bloklangan")
    return u


async def ref_counts(s, uid: int):
    row = (await s.execute(
        select(func.count(), func.coalesce(func.sum(case((User.ref_valid.is_(True), 1), else_=0)), 0))
        .where(User.referrer_id == uid))).one()
    return int(row[0]), int(row[1])


async def active_rewards(s):
    q = select(Reward).where(Reward.is_active.is_(True)).order_by(Reward.sort, Reward.id)
    return list((await s.execute(q)).scalars())


async def claim_daily(s, uid: int) -> int:
    u = await lock_user(s, uid)
    st = await get_settings(s)
    if st["daily_spins"] <= 0:
        raise Err("Kunlik bonus o'chirilgan")
    if u.last_daily == today():
        raise Err("Bugungi bonus allaqachon olingan")
    u.last_daily = today()
    u.spins += st["daily_spins"]
    await s.commit()
    return st["daily_spins"]


async def ensure_schema():
    """Migratsiya ishlamagan bo'lsa ham yangi jadval/ustunlarni xavfsiz (IF NOT EXISTS) yaratadi."""
    from sqlalchemy import text
    from app.db import engine
    stmts = [
        "ALTER TABLE task_done ADD COLUMN IF NOT EXISTS bonus INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE task_done ADD COLUMN IF NOT EXISTS penalized BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE task_done ADD COLUMN IF NOT EXISTS checked_at TIMESTAMPTZ",
        "UPDATE task_done SET bonus = (SELECT spins FROM tasks WHERE tasks.id = task_done.task_id) WHERE bonus = 0",
        """CREATE TABLE IF NOT EXISTS forced_channels (
            id SERIAL PRIMARY KEY, title VARCHAR(200) NOT NULL, chat_id VARCHAR(64) NOT NULL,
            url VARCHAR(300) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
    ]
    async with engine.begin() as conn:
        for q in stmts:
            await conn.execute(text(q))


async def member_status(bot, chat_id, uid: int):
    """True — a'zo, False — a'zo emas (chiqib ketgan/haydalgan), None — tekshirib bo'lmadi."""
    try:
        m = await bot.get_chat_member(int(chat_id), uid)
    except Exception:  # noqa: BLE001
        return None
    return m.status in ("member", "administrator", "creator") or (
        m.status == "restricted" and bool(getattr(m, "is_member", False)))


async def penalize_leave(s, uid: int, task_id: int):
    """Vazifa uchun obuna bo'lib bonus olgan foydalanuvchi kanaldan chiqib ketsa jarima soladi.
    Jarima = bonus × leave_mult + leave_extra. Aylantirish yetmasa manfiyga tushadi (qarz).
    Har vazifa uchun bir marta. {penalty, bonus, spins, title} yoki None qaytaradi."""
    u = (await s.execute(select(User).where(User.id == uid).with_for_update())).scalar_one_or_none()
    td = (await s.execute(select(TaskDone).where(TaskDone.user_id == uid, TaskDone.task_id == task_id)
                          .with_for_update())).scalar_one_or_none()
    task = await s.get(Task, task_id)
    if not u or not td or td.penalized or not task or not task.is_active:
        await s.rollback()
        return None
    st = await get_settings(s)
    bonus = td.bonus or task.spins
    pen = bonus * st["leave_mult"] + st["leave_extra"]
    td.penalized = True
    u.spins -= pen
    await s.commit()
    return {"penalty": pen, "bonus": bonus, "spins": u.spins, "title": task.title}


def leave_text(r: dict) -> str:
    t = (f"⚠️ Siz «<b>{html.escape(r['title'])}</b>» kanalidan chiqib ketdingiz.\n"
         f"Obuna uchun {r['bonus']} ta aylantirish olgandingiz, shuning uchun jarima: <b>−{r['penalty']} aylantirish</b>.\n"
         f"🎟 Hozirgi aylantirishlaringiz: <b>{r['spins']}</b>")
    if r["spins"] < 0:
        t += "\n❗️ Aylantirishlar yetmagani uchun hisobingiz manfiyga tushdi. Vazifa bajarib yoki do'st taklif qilib to'ldiring."
    return t


# ───────────── Majburiy obuna ─────────────
_gate_ok: dict = {}   # uid -> oxirgi muvaffaqiyatli tekshiruv vaqti (60 soniya keshi)


def gate_reset():
    _gate_ok.clear()


async def missing_forced(s, bot, uid: int, fresh: bool = False) -> list:
    """Foydalanuvchi obuna bo'lmagan majburiy kanallar [{id,title,url}]. Tekshirib bo'lmasa kanal o'tkazib yuboriladi."""
    if uid in ADMIN_IDS:
        return []
    if not fresh and _gate_ok.get(uid, 0) > time.time() - 60:
        return []
    chans = (await s.execute(select(ForcedChannel).where(ForcedChannel.is_active.is_(True))
                             .order_by(ForcedChannel.id))).scalars().all()
    miss = []
    for c in chans:
        if await member_status(bot, c.chat_id, uid) is False:
            miss.append({"id": c.id, "title": c.title, "url": c.url})
    if not miss:
        if len(_gate_ok) > 50000:
            _gate_ok.clear()
        _gate_ok[uid] = time.time()
    return miss


async def complete_task(s, bot, uid: int, task_id: int):
    """Obunani tekshiradi, aylantirish beradi. (berilgan_spin, referrer_id|None) qaytaradi."""
    task = await s.get(Task, task_id)
    if not task or not task.is_active:
        raise Err("Vazifa topilmadi")
    u = await lock_user(s, uid)
    if await s.scalar(select(TaskDone.id).where(TaskDone.user_id == uid, TaskDone.task_id == task_id)):
        raise Err("Bu vazifa allaqachon bajarilgan")
    ok = await member_status(bot, task.chat_id, uid)
    if ok is None:
        raise Err("Obunani tekshirib bo'lmadi. Birozdan keyin qayta urinib ko'ring.")
    if not ok:
        raise Err("Siz hali kanalga obuna bo'lmagansiz")
    s.add(TaskDone(user_id=uid, task_id=task_id, bonus=task.spins))
    u.spins += task.spins
    notify = None
    if u.referrer_id and not u.ref_valid and u.lsid and not u.dup:  # soxta (bir qurilma) referal hisoblanmaydi
        u.ref_valid = True
        notify = u.referrer_id
        ref = await s.get(User, u.referrer_id)
        bonus = (await get_settings(s))["ref_bonus_spins"]
        if ref and bonus > 0:
            ref.spins += bonus
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        raise Err("Bu vazifa allaqachon bajarilgan")
    return task.spins, notify


def luhn_ok(num: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(num)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


async def create_withdrawal(s, uid: int, amount: int, card: str) -> Withdrawal:
    card = re.sub(r"\D", "", card or "")
    if len(card) != 16 or not luhn_ok(card):
        raise Err("Karta raqami noto'g'ri")
    u = await lock_user(s, uid)
    if u.dup:
        raise Err("Bir qurilmadan bir nechta akkaunt aniqlandi. Admin bilan bog'laning.")
    st = await get_settings(s)
    w = await window_state(s, uid, st)
    if not w["open"]:
        raise Err(f"Pul yechish hozir yopiq. Keyingi oyna: {w['start_text']} — {w['end_text']}")
    if w["used"]:
        raise Err("Bu oyda siz allaqachon so'rov yuborgansiz")
    _, valid = await ref_counts(s, uid)
    if valid < st["required_refs"]:
        raise Err(f"So'rov yuborish uchun {st['required_refs']} ta faol do'st kerak (hozir {valid} ta)")
    if amount < st["min_withdraw"]:
        raise Err(f"Minimal summa {st['min_withdraw']:,} so'm".replace(",", " "))
    if amount > u.balance:
        raise Err("Balansingiz yetarli emas")
    u.balance -= amount
    w = Withdrawal(user_id=uid, amount=amount, card=card)
    s.add(w)
    await s.commit()
    return w


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def now_utc():
    return datetime.now(timezone.utc)


# ───────────── v3: jackpot, kafolat, himoya, promokod, reyting ─────────────
def month_start():
    return datetime.now(ZoneInfo(TZ_NAME)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def do_spin(s, uid: int):
    """(reward, user, jackpot_mi). Tartib: 1) oylik jackpot  2) kafolat (pity)  3) og'irlik bo'yicha."""
    u = await lock_user(s, uid)
    if u.spins < 0:
        raise Err(f"Aylantirishlaringiz manfiy ({u.spins}) — kanaldan chiqib ketgansiz. Vazifa bajarib to'ldiring.")
    if u.spins < 1:
        raise Err("Aylantirish qolmagan. Vazifa bajaring yoki do'st taklif qiling.")
    st = await get_settings(s)
    rw = await active_rewards(s)
    normal = [r for r in rw if r.kind != "jackpot" and r.weight > 0]
    jack = next((r for r in rw if r.kind == "jackpot"), None)
    if not normal:
        raise Err("Hozircha mukofotlar sozlanmagan")
    n, r, is_jack = u.total_spins + 1, None, False
    if jack and _rng.random() < st["jackpot_chance"] / 100000:
        await s.execute(sqltext("select pg_advisory_xact_lock(7001)"))
        if not await s.scalar(select(SpinLog.id).where(SpinLog.jackpot.is_(True), SpinLog.created_at >= month_start()).limit(1)):
            r, is_jack = jack, True
    if r is None:
        pit = [x for x in normal if x.pity > 0]
        if pit:
            last = dict((await s.execute(select(SpinLog.reward_id, func.max(SpinLog.n)).where(
                SpinLog.user_id == uid, SpinLog.reward_id.in_([x.id for x in pit])).group_by(SpinLog.reward_id))).all())
            due = [x for x in pit if n - (last.get(x.id) or 0) >= x.pity]
            if due:
                r = max(due, key=lambda x: x.amount)
    if r is None:
        r = _rng.choices(normal, weights=[x.weight for x in normal])[0]
    u.spins -= 1
    u.total_spins = n
    u.balance += r.amount
    u.total_won += r.amount
    s.add(SpinLog(user_id=uid, label=r.label, amount=r.amount, reward_id=r.id, n=n, jackpot=is_jack))
    await s.commit()
    return r, u, is_jack


async def bind_device(s, u, lsid: str, fp: str, ip: str):
    """Qurilmani akkauntga bog'laydi. Boshqa akkaunt bilan bir xil qurilma bo'lsa u.dup=True."""
    if not lsid or u.lsid:
        return
    u.lsid, u.fp, u.ip = lsid[:64], (fp or "")[:64], (ip or "")[:64]
    from sqlalchemy import and_, or_
    same = or_(User.lsid == u.lsid, and_(User.fp == u.fp, User.ip == u.ip, User.fp != ""))
    u.dup = bool(await s.scalar(select(User.id).where(User.id != u.id, same).limit(1)))
    await s.commit()


async def redeem_promo(s, uid: int, code: str):
    code = (code or "").strip().upper()
    p = (await s.execute(select(Promo).where(Promo.code == code).with_for_update())).scalar_one_or_none()
    if not p or not p.is_active or (p.max_uses and p.used >= p.max_uses):
        raise Err("Promokod noto'g'ri yoki muddati tugagan")
    u = await lock_user(s, uid)
    if await s.scalar(select(PromoUse.id).where(PromoUse.user_id == uid, PromoUse.promo_id == p.id)):
        raise Err("Bu promokod sizda allaqachon ishlatilgan")
    s.add(PromoUse(user_id=uid, promo_id=p.id))
    p.used += 1
    if p.kind == "spins":
        u.spins += p.value
    else:
        u.balance += p.value
    await s.commit()
    return p


async def rating(s):
    """Joriy oy: eng ko'p yutganlar va eng ko'p faol do'st taklif qilganlar (top 10)."""
    ms = month_start()
    win = (await s.execute(select(SpinLog.user_id, func.sum(SpinLog.amount).label("v")).where(SpinLog.created_at >= ms)
                           .group_by(SpinLog.user_id).having(func.sum(SpinLog.amount) > 0).order_by(desc("v")).limit(10))).all()
    inv = (await s.execute(select(User.referrer_id, func.count().label("v")).where(
        User.referrer_id.isnot(None), User.ref_valid.is_(True), User.created_at >= ms)
        .group_by(User.referrer_id).order_by(desc("v")).limit(10))).all()
    return win, inv
