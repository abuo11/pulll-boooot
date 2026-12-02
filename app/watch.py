"""Kanaldan chiqib ketishni kuzatish: tezkor (chat_member) + zaxira (har 10 daqiqada tekshiruv)."""
import asyncio
import logging

from aiogram import Router
from aiogram.types import ChatMemberUpdated
from sqlalchemy import select

from app.botapp import bot
from app.db import SessionLocal
from app.models import Task, TaskDone
from app.services import leave_text, member_status, now_utc, penalize_leave

log = logging.getLogger("watch")
router = Router()


async def apply_penalty(uid: int, task_id: int) -> bool:
    async with SessionLocal() as s:
        r = await penalize_leave(s, uid, task_id)
    if not r:
        return False
    try:
        await bot.send_message(uid, leave_text(r))
    except Exception:  # noqa: BLE001
        pass
    return True


@router.chat_member()
async def on_member(ev: ChatMemberUpdated):
    """Bot kanalda admin bo'lsa, a'zo chiqib ketgani haqida Telegram o'zi xabar beradi."""
    nm = ev.new_chat_member
    left = nm.status in ("left", "kicked") or (nm.status == "restricted" and not getattr(nm, "is_member", True))
    if not left:
        return
    uid, cid = nm.user.id, str(ev.chat.id)
    async with SessionLocal() as s:
        ids = list((await s.execute(
            select(Task.id).join(TaskDone, TaskDone.task_id == Task.id)
            .where(Task.chat_id == cid, Task.is_active.is_(True), TaskDone.user_id == uid,
                   TaskDone.penalized.is_(False)))).scalars())
    for tid in ids:
        await apply_penalty(uid, tid)


async def sweep(limit: int = 200):
    """Zaxira: chat_member xabari o'tib ketgan bo'lsa ham, chiqib ketganlarni aniqlaydi."""
    async with SessionLocal() as s:
        rows = (await s.execute(
            select(TaskDone.id, TaskDone.user_id, TaskDone.task_id, Task.chat_id)
            .join(Task, Task.id == TaskDone.task_id)
            .where(Task.is_active.is_(True), TaskDone.penalized.is_(False))
            .order_by(TaskDone.checked_at.asc().nulls_first(), TaskDone.id).limit(limit))).all()
    for did, uid, tid, cid in rows:
        st = await member_status(bot, cid, uid)
        if st is False:
            await apply_penalty(uid, tid)
        elif st is True:
            async with SessionLocal() as s:
                td = await s.get(TaskDone, did)
                if td:
                    td.checked_at = now_utc()
                    await s.commit()
        await asyncio.sleep(0.06)


async def loop():
    await asyncio.sleep(60)
    while True:
        try:
            await sweep()
        except Exception:  # noqa: BLE001
            log.exception("watch.sweep")
        await asyncio.sleep(600)
