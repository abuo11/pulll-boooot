from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from app.botapp import BOT_INFO, bot
from app.config import BOT_TOKEN
from app.db import SessionLocal
from app.models import SpinLog, Task, TaskDone, User, Withdrawal
from app.security import validate_init_data
from app.services import (PROOF, missing_forced, Err, active_rewards, bind_device, rating, redeem_promo, claim_daily, complete_task, create_withdrawal,
                          get_or_create_user, get_settings, ref_counts, today, window_state)

router = APIRouter(prefix="/api")


async def _auth(request: Request, gate: bool) -> int:
    tg = validate_init_data(request.headers.get("X-Init-Data", ""), BOT_TOKEN)
    if not tg or "id" not in tg:
        raise HTTPException(401, "Avtorizatsiya xatosi. Mini Appni bot orqali oching.")
    async with SessionLocal() as s:
        u, _ = await get_or_create_user(
            s, SimpleNamespace(id=tg["id"], username=tg.get("username"), first_name=tg.get("first_name", "")))
        ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
        await bind_device(s, u, request.headers.get("X-Lsid", ""), request.headers.get("X-Fp", ""), ip)
    if u.is_banned:
        raise HTTPException(403, "Hisobingiz bloklangan")
    if gate:
        async with SessionLocal() as s:
            miss = await missing_forced(s, bot, u.id)
        if miss:   # majburiy obuna bajarilmagan: frontend obuna ekranini ko'rsatadi
            raise HTTPException(403, {"gate": miss})
    return u.id


async def auth(request: Request) -> int:
    return await _auth(request, True)


async def auth_nogate(request: Request) -> int:
    return await _auth(request, False)


@router.get("/gate")
async def gate_api(uid: int = Depends(auth_nogate)):
    async with SessionLocal() as s:
        return {"missing": await missing_forced(s, bot, uid, fresh=True)}


def bad(e: Err):
    return HTTPException(400, str(e))


def link(uid: int) -> str:
    return f"https://t.me/{BOT_INFO.get('username', '')}?start=ref_{uid}"


@router.get("/me")
async def me(uid: int = Depends(auth)):
    async with SessionLocal() as s:
        u = await s.get(User, uid)
        st = await get_settings(s)
        total, valid = await ref_counts(s, uid)
        rewards = await active_rewards(s)
        window = await window_state(s, uid, st)
        tasks_total = await s.scalar(select(func.count()).select_from(Task).where(Task.is_active.is_(True)))
        tasks_done = await s.scalar(
            select(func.count()).select_from(TaskDone).join(Task, Task.id == TaskDone.task_id)
            .where(TaskDone.user_id == uid, Task.is_active.is_(True)))
    return {
        "user": {"id": u.id, "name": u.first_name or "Do'st", "balance": u.balance, "spins": u.spins,
                 "total_spins": u.total_spins, "total_won": u.total_won},
        "settings": {"min_withdraw": st["min_withdraw"], "required_refs": st["required_refs"],
                     "daily_available": st["daily_spins"] > 0 and u.last_daily != today(),
                     "daily_spins": st["daily_spins"],
                     "leave_mult": st["leave_mult"], "leave_extra": st["leave_extra"]},
        "total_refs": total, "valid_refs": valid,
        "tasks_total": tasks_total or 0, "tasks_done": tasks_done or 0,
        "rewards": [{"id": r.id, "label": r.label, "amount": r.amount} for r in rewards],
        "window": window,
        "proof_url": PROOF["url"],
        "link": link(uid),
    }


@router.post("/daily")
async def daily(uid: int = Depends(auth)):
    async with SessionLocal() as s:
        try:
            n = await claim_daily(s, uid)
        except Err as e:
            raise bad(e)
    return {"spins": n}


@router.get("/tasks")
async def tasks(uid: int = Depends(auth)):
    async with SessionLocal() as s:
        rows = (await s.execute(select(Task).where(Task.is_active.is_(True)).order_by(Task.id))).scalars().all()
        done = {r[0]: r[1] for r in (await s.execute(
            select(TaskDone.task_id, TaskDone.penalized).where(TaskDone.user_id == uid))).all()}
        st = await get_settings(s)
    return [{"id": t.id, "title": t.title, "url": t.url, "spins": t.spins, "done": t.id in done,
             "penalized": bool(done.get(t.id)), "penalty": t.spins * st["leave_mult"] + st["leave_extra"]}
            for t in rows]


@router.post("/tasks/{task_id}/check")
async def check_task(task_id: int, uid: int = Depends(auth)):
    async with SessionLocal() as s:
        try:
            spins, notify = await complete_task(s, bot, uid, task_id)
        except Err as e:
            raise bad(e)
    if notify:
        try:
            await bot.send_message(notify, "🎉 Do'stingiz birinchi vazifani bajardi — siz faol do'st va bonus oldingiz!")
        except Exception:  # noqa: BLE001
            pass
    return {"spins": spins}


@router.post("/spin")
async def spin(uid: int = Depends(auth)):
    from app.services import do_spin
    async with SessionLocal() as s:
        try:
            r, u, jack = await do_spin(s, uid)
        except Err as e:
            raise bad(e)
    if jack:
        from app.config import ADMIN_IDS
        for a in ADMIN_IDS:
            try:
                await bot.send_message(a, f"💎 JACKPOT! <code>{uid}</code> yutdi: {r.amount:,} so'm".replace(",", " "))
            except Exception:  # noqa: BLE001
                pass
    return {"jackpot": jack, "reward": {"id": r.id, "label": r.label, "amount": r.amount}, "balance": u.balance, "spins": u.spins}


@router.get("/friends")
async def friends(uid: int = Depends(auth)):
    async with SessionLocal() as s:
        rows = (await s.execute(select(User).where(User.referrer_id == uid)
                                .order_by(User.created_at.desc()).limit(50))).scalars().all()
        total, valid = await ref_counts(s, uid)
        st = await get_settings(s)
    return {"total": total, "valid": valid, "required": st["required_refs"], "link": link(uid),
            "list": [{"name": f.first_name or "Do'st", "valid": f.ref_valid, "date": f.created_at.strftime("%d.%m.%Y")}
                     for f in rows]}


@router.get("/history")
async def history(uid: int = Depends(auth)):
    async with SessionLocal() as s:
        spins = (await s.execute(select(SpinLog).where(SpinLog.user_id == uid)
                                 .order_by(SpinLog.id.desc()).limit(30))).scalars().all()
        wds = (await s.execute(select(Withdrawal).where(Withdrawal.user_id == uid)
                               .order_by(Withdrawal.id.desc()).limit(30))).scalars().all()
    return {"spins": [{"label": x.label, "amount": x.amount, "at": x.created_at.isoformat()} for x in spins],
            "withdrawals": [{"id": w.id, "amount": w.amount, "status": w.status, "note": w.note,
                             "card": "•••• " + w.card[-4:], "at": w.created_at.isoformat()} for w in wds]}


class WithdrawIn(BaseModel):
    amount: int
    card: str


@router.post("/withdraw")
async def withdraw(body: WithdrawIn, uid: int = Depends(auth)):
    async with SessionLocal() as s:
        try:
            w = await create_withdrawal(s, uid, body.amount, body.card)
        except Err as e:
            raise bad(e)
    from app.config import ADMIN_IDS
    for a in ADMIN_IDS:
        try:
            await bot.send_message(a, f"💸 Yangi yechish so'rovi #{w.id}: {w.amount:,} so'm\n/admin → So'rovlar".replace(",", " "))
        except Exception:  # noqa: BLE001
            pass
    return {"id": w.id}


class PromoIn(BaseModel):
    code: str


@router.post("/promo")
async def promo(body: PromoIn, uid: int = Depends(auth)):
    async with SessionLocal() as s:
        try:
            p = await redeem_promo(s, uid, body.code)
        except Err as e:
            raise bad(e)
    return {"kind": p.kind, "value": p.value}


@router.get("/rating")
async def rating_api(uid: int = Depends(auth)):
    async with SessionLocal() as s:
        win, inv = await rating(s)
        st = await get_settings(s)
        ids = {r[0] for r in list(win) + list(inv)}
        names = {x.id: (x.first_name or "Do'st") for x in (await s.execute(select(User).where(User.id.in_(ids)))).scalars()} if ids else {}
    f = lambda rows: [{"name": names.get(r[0], "?"), "v": int(r[1]), "me": r[0] == uid} for r in rows]  # noqa: E731
    return {"win": f(win), "ref": f(inv),
            "prizes": {"win": [st[f"rating_win_{i}"] for i in (1, 2, 3)], "ref": [st[f"rating_ref_{i}"] for i in (1, 2, 3)]}}
