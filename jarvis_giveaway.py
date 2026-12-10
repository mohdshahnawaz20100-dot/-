"""Jarvis Giveaway Finder + owner-controlled scheduler add-on.

Register once for each logged-in Telethon user client:
    register_jarvis_giveaway(ub, OWNER_ID, int(uid))

This module scans only chats the account is already a member of. It never
posts contest comments automatically. Giveaway comments are draft-only.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from telethon import Button, events

log = logging.getLogger("JARVIS.giveaway")
TZ = ZoneInfo("Asia/Kolkata")
KEYWORDS = re.compile(
    r"\b(give\s?away|giveaway|winner|first\s+comment|first\s+dm|dm\s+first|"
    r"comment\s+first|free\s+gift|prize|tag\s+friends|claim\s+prize)\b",
    re.I,
)
MAX_SCAN_DIALOGS = 120
MAX_MATCHES = 25


def _db_path() -> Path:
    root = Path(os.getenv("DATA_DIR", "./clonex_data"))
    root.mkdir(parents=True, exist_ok=True)
    return root / "clonex.sqlite3"


def _connect():
    con = sqlite3.connect(_db_path(), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS gw_global (
      id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL DEFAULT 0
    );
    INSERT OR IGNORE INTO gw_global(id, enabled) VALUES(1, 0);
    CREATE TABLE IF NOT EXISTS gw_users (
      user_id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1,
      banned INTEGER NOT NULL DEFAULT 0, touched REAL NOT NULL
    );
    CREATE TABLE IF NOT EXISTS gw_logs (
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
      action TEXT NOT NULL, detail TEXT, created REAL NOT NULL
    );
    CREATE TABLE IF NOT EXISTS gw_schedules (
      id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, target TEXT NOT NULL,
      message TEXT NOT NULL, run_at REAL NOT NULL, status TEXT NOT NULL,
      created REAL NOT NULL
    );
    """)
    return con


@contextmanager
def _db():
    con = _connect()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _log(user_id: int, action: str, detail: str = ""):
    with _db() as con:
        con.execute("INSERT INTO gw_logs(user_id,action,detail,created) VALUES(?,?,?,?)",
                    (int(user_id), action, detail[:500], time.time()))


def _global_enabled() -> bool:
    with _db() as con:
        row = con.execute("SELECT enabled FROM gw_global WHERE id=1").fetchone()
        return bool(row and row[0])


def _user_allowed(user_id: int) -> bool:
    with _db() as con:
        row = con.execute("SELECT enabled,banned FROM gw_users WHERE user_id=?", (int(user_id),)).fetchone()
        if row is None:
            con.execute("INSERT OR IGNORE INTO gw_users(user_id,enabled,banned,touched) VALUES(?,1,0,?)",
                        (int(user_id), time.time()))
            return _global_enabled()
        return _global_enabled() and bool(row[0]) and not bool(row[1])


def _schedule_add(user_id: int, target: str, message: str, run_at: datetime) -> str:
    sid = uuid.uuid4().hex[:10]
    with _db() as con:
        con.execute("INSERT INTO gw_schedules(id,user_id,target,message,run_at,status,created) VALUES(?,?,?,?,?,?,?)",
                    (sid, int(user_id), target, message, run_at.timestamp(), "pending", time.time()))
    return sid


def _parse_human_schedule(text: str, default_target=None):
    """Parse natural Hinglish schedule with optional reply-target.

    Examples:
      Jarvis, kal 8:24:05 PM par @username ko Hello bhej dena
      Jarvis, is bande ko aaj 8:24:05 PM par ye message bhej dena (reply required)
    """
    pat = re.compile(
        r"(?is)^\s*jarvis[, ]+"
        r"(?:is bande ko\s+)?"
        r"(?:(aaj|kal)\s+)?"
        r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)\s+par\s+"
        r"(?:(@[A-Za-z0-9_]{5,}|\d{5,})\s+ko\s+)?"
        r"(?:ye\s+message\s+|message\s+)?(.+?)\s+bhej dena\.?\s*$"
    )
    m = pat.match(text or "")
    if not m:
        return None
    day, hh, mm, ss, ap, target, message = m.groups()
    target = target or default_target
    if not target:
        return None
    hour, minute, second = int(hh), int(mm), int(ss or 0)
    if not (1 <= hour <= 12 and 0 <= minute <= 59 and 0 <= second <= 59):
        return None
    hour = hour % 12 + (12 if ap.upper() == "PM" else 0)
    now = datetime.now(TZ)
    date = now.date() + (timedelta(days=1) if (day or "").lower() == "kal" else timedelta())
    run_at = datetime(date.year, date.month, date.day, hour, minute, second, tzinfo=TZ)
    if run_at <= now and not day:
        run_at += timedelta(days=1)
    if run_at <= now or run_at > now + timedelta(days=30):
        return None
    return target, message.strip(), run_at


def register_jarvis_giveaway(client, owner_id: int, user_id: int):
    """Attach shared giveaway commands to one logged-in user's Telethon client."""
    owner_id, user_id = int(owner_id), int(user_id)
    pending_confirmations = {}
    task_holder = {"task": None}

    def allowed(event):
        return int(event.sender_id or 0) == user_id and _user_allowed(user_id)

    async def deliver_schedule(row):
        sid = row["id"]
        try:
            delay = max(0, float(row["run_at"]) - time.time())
            await asyncio.sleep(delay)
            with _db() as con:
                current = con.execute("SELECT * FROM gw_schedules WHERE id=? AND status='pending'", (sid,)).fetchone()
            if not current or not _global_enabled():
                return
            with _db() as con:
                state = con.execute("SELECT enabled,banned FROM gw_users WHERE user_id=?", (user_id,)).fetchone()
            if not state or not state[0] or state[1]:
                return
            entity = await client.get_entity(current["target"])
            await client.send_message(entity, current["message"])
            with _db() as con:
                con.execute("UPDATE gw_schedules SET status='sent' WHERE id=?", (sid,))
            _log(user_id, "scheduled_dm_sent", f"{sid} -> {current['target']}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Giveaway scheduler failed (%s)", sid)
            with _db() as con:
                con.execute("UPDATE gw_schedules SET status='failed' WHERE id=?", (sid,))
            try:
                await client.send_message("me", f"⚠️ Jarvis schedule `{sid}` send nahi hua: {type(exc).__name__}")
            except Exception:
                pass

    async def restore_schedules():
        with _db() as con:
            rows = con.execute("SELECT * FROM gw_schedules WHERE user_id=? AND status='pending' ORDER BY run_at LIMIT 50",
                               (user_id,)).fetchall()
        for row in rows:
            if row["run_at"] > time.time() - 60:
                asyncio.create_task(deliver_schedule(row))
            else:
                with _db() as con:
                    con.execute("UPDATE gw_schedules SET status='expired' WHERE id=?", (row["id"],))

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?is)^\.gw(?:\s+([\s\S]*))?$"))
    async def giveaway_command(event):
        if not allowed(event):
            await event.reply("⛔ Giveaway feature abhi owner ne enable nahi kiya hai, ya tumhara access off hai.")
            return
        arg = (event.pattern_match.group(1) or "").strip().lower()
        if arg in ("", "help"):
            await event.reply(
                "🎁 **JARVIS GIVEAWAY FINDER**\n\n"
                "`.gw scan` — joined groups/channels mein giveaway posts dhoondo\n"
                "`.gwstatus` — access status\n`.gwon` / `.gwoff` — personal ON/OFF\n"
                "`.gwcomment <draft>` — comment draft taiyar karo (auto-post nahi)\n"
                "`.gwschedules` — scheduled DMs\n"
                "Human schedule: `Jarvis, kal 8:24:05 PM par @username ko Hello bhej dena`\n\n"
                "Finder sirf tumhare joined chats scan karta hai."
            )
            return
        if arg != "scan":
            await event.reply("Usage: `.gw scan` ya `.gw help`")
            return
        status = await event.reply("🔎 Joined groups/channels scan kar raha hoon…")
        found = []
        scanned = 0
        try:
            async for dialog in client.iter_dialogs(limit=MAX_SCAN_DIALOGS):
                if not (dialog.is_group or dialog.is_channel):
                    continue
                scanned += 1
                try:
                    async for msg in client.iter_messages(dialog.entity, limit=12):
                        body = (msg.raw_text or "").strip()
                        if body and KEYWORDS.search(body):
                            link = f"https://t.me/c/{str(dialog.entity.id)[4:]}/{msg.id}" if getattr(dialog.entity, "megagroup", False) else ""
                            if getattr(dialog.entity, "username", None):
                                link = f"https://t.me/{dialog.entity.username}/{msg.id}"
                            found.append((dialog.name or str(dialog.id), body[:420], link))
                            break
                except Exception:
                    continue
                if len(found) >= MAX_MATCHES:
                    break
            if not found:
                await status.edit(f"🔍 {scanned} joined groups/channels check kiye. Giveaway keyword wali recent post nahi mili.")
                _log(user_id, "scan", f"scanned={scanned}, found=0")
                return
            lines = [f"🎁 **Giveaway candidates** — {len(found)} found / {scanned} chats scanned\n"]
            for i, (name, body, link) in enumerate(found, 1):
                lines.append(f"**{i}. {name}**\n{body}" + (f"\n{link}" if link else "") + "\n")
            await status.edit("\n".join(lines)[:3900], link_preview=False)
            _log(user_id, "scan", f"scanned={scanned}, found={len(found)}")
        except Exception as exc:
            await status.edit(f"❌ Scan error: {type(exc).__name__}: {str(exc)[:160]}")

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwstatus$"))
    async def giveaway_status(event):
        with _db() as con:
            row = con.execute("SELECT enabled,banned FROM gw_users WHERE user_id=?", (user_id,)).fetchone()
        enabled = bool(row[0]) if row else True
        banned = bool(row[1]) if row else False
        await event.reply(f"🌐 Global: {'ON' if _global_enabled() else 'OFF'}\n👤 Your access: {'BANNED' if banned else ('ON' if enabled else 'OFF')}")

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gw(on|off)$"))
    async def personal_toggle(event):
        on = event.pattern_match.group(1).lower() == "on"
        with _db() as con:
            con.execute("INSERT INTO gw_users(user_id,enabled,banned,touched) VALUES(?,?,0,?) "
                        "ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled,touched=excluded.touched",
                        (user_id, int(on), time.time()))
            if not on:
                con.execute("UPDATE gw_schedules SET status='cancelled' WHERE user_id=? AND status='pending'", (user_id,))
        await event.reply(f"✅ Tumhara Giveaway access {'ON' if on else 'OFF'} hai. Global OFF ko override nahi kar sakta.")
        _log(user_id, "personal_toggle", str(on))

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?is)^\.gwcomment\s+([\s\S]+)$"))
    async def comment_draft(event):
        if not allowed(event):
            return await event.reply("⛔ Giveaway access OFF hai.")
        draft = event.pattern_match.group(1).strip()
        if len(draft) > 500:
            return await event.reply("Comment draft 500 characters se chhota rakho.")
        await event.reply("📝 **Comment draft ready**\n\n" + draft + "\n\nIsse automatically post nahi kiya gaya. Contest rules check karke khud post karo.")
        _log(user_id, "comment_draft", draft[:200])

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?is)^\.gwschedule\s+at\s+(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM))\s+(@[A-Za-z0-9_]{5,}|\d{5,})\s*\|\s*(.+)$"))
    async def explicit_schedule(event):
        if not allowed(event):
            return await event.reply("⛔ Giveaway access OFF hai.")
        raw_time, target, message = event.pattern_match.groups()
        m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)", raw_time.strip(), re.I)
        if not m:
            return await event.reply("Time format: `8:24:05 PM`")
        hh, mm, ss, ap = m.groups()
        hour = int(hh) % 12 + (12 if ap.upper() == "PM" else 0)
        now = datetime.now(TZ)
        run_at = datetime(now.year, now.month, now.day, hour, int(mm), int(ss or 0), tzinfo=TZ)
        if run_at <= now:
            run_at += timedelta(days=1)
        pending_confirmations["explicit"] = (target, message.strip(), run_at)
        await event.reply(f"⏰ **Confirm scheduled DM**\nTo: `{target}`\nTime: `{run_at:%d-%b-%Y %I:%M:%S %p} IST`\nMessage: {message[:300]}",
                          buttons=[[Button.inline("Confirm schedule", b"gwsch:yes"), Button.inline("Cancel", b"gwsch:no")]])

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?is)^Jarvis[, ]+.*bhej dena\.?$"))
    async def natural_schedule(event):
        if not allowed(event):
            return
        default_target = None
        if event.is_reply:
            replied = await event.get_reply_message()
            if replied and replied.sender_id:
                default_target = str(replied.sender_id)
        parsed = _parse_human_schedule(event.raw_text, default_target=default_target)
        if not parsed:
            return await event.reply("Format: `Jarvis, kal 8:24:05 PM par @username ko Hello bhej dena` ya kisi message par reply karke `Jarvis, is bande ko kal 8:24:05 PM par ye message Hello bhej dena`.")
        target, message, run_at = parsed
        pending_confirmations["natural"] = (target, message, run_at)
        await event.reply(f"🧠 **Jarvis ne schedule samjha**\nTo: `{target}`\nTime: `{run_at:%d-%b-%Y %I:%M:%S %p} IST`\nMessage: {message[:300]}\n\nConfirm karna hai?",
                          buttons=[[Button.inline("Confirm", b"gwsch:yes"), Button.inline("Cancel", b"gwsch:no")]])

    @client.on(events.CallbackQuery(pattern=rb"^gwsch:(yes|no)$"))
    async def schedule_confirm(event):
        if int(event.sender_id or 0) != user_id:
            return await event.answer("Not authorized", alert=True)
        choice = event.data.decode().split(":", 1)[1]
        item = pending_confirmations.pop("explicit", None) or pending_confirmations.pop("natural", None)
        if not item:
            return await event.answer("Confirmation expire ho gaya.", alert=True)
        if choice == "no":
            return await event.edit("❎ Schedule cancelled.")
        if not allowed(event):
            return await event.edit("⛔ Owner ne feature OFF kar diya hai.")
        target, message, run_at = item
        sid = _schedule_add(user_id, target, message, run_at)
        with _db() as con:
            row = con.execute("SELECT * FROM gw_schedules WHERE id=?", (sid,)).fetchone()
        asyncio.create_task(deliver_schedule(row))
        _log(user_id, "schedule_created", f"{sid} -> {target} at {run_at.isoformat()}")
        await event.edit(f"✅ Schedule saved. ID `{sid}`\n⏰ {run_at:%d-%b-%Y %I:%M:%S %p} IST")

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwschedules$"))
    async def list_schedules(event):
        if not allowed(event):
            return await event.reply("⛔ Giveaway access OFF hai.")
        with _db() as con:
            rows = con.execute("SELECT id,target,run_at,status FROM gw_schedules WHERE user_id=? AND status='pending' ORDER BY run_at LIMIT 20", (user_id,)).fetchall()
        if not rows:
            return await event.reply("📭 Pending schedule nahi hai.")
        lines = ["⏰ **Your pending scheduled DMs**"]
        for r in rows:
            dt = datetime.fromtimestamp(r["run_at"], TZ)
            lines.append(f"`{r['id']}` · {dt:%d-%b %I:%M:%S %p} · {r['target']}")
        await event.reply("\n".join(lines))

    @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwcancel\s+([a-f0-9]{10})$"))
    async def cancel_schedule(event):
        sid = event.pattern_match.group(1)
        with _db() as con:
            cur = con.execute("UPDATE gw_schedules SET status='cancelled' WHERE id=? AND user_id=? AND status='pending'", (sid, user_id))
        await event.reply("🛑 Schedule cancelled." if cur.rowcount else "Schedule nahi mila ya already complete hai.")
        _log(user_id, "schedule_cancel", sid)

    # Owner-only central controls run from the owner's own logged-in session.
    if user_id == owner_id:
        @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwall\s+(on|off)$"))
        async def global_toggle(event):
            enabled = event.pattern_match.group(1).lower() == "on"
            with _db() as con:
                con.execute("UPDATE gw_global SET enabled=? WHERE id=1", (int(enabled),))
                if not enabled:
                    con.execute("UPDATE gw_schedules SET status='cancelled' WHERE status='pending'")
            await event.reply(f"👑 Global Giveaway System {'ON' if enabled else 'OFF'} for all users.")
            _log(owner_id, "global_toggle", str(enabled))

        @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwban\s+(\d{5,})$"))
        async def ban_user(event):
            target_uid = int(event.pattern_match.group(1))
            with _db() as con:
                con.execute("INSERT INTO gw_users(user_id,enabled,banned,touched) VALUES(?,0,1,?) "
                            "ON CONFLICT(user_id) DO UPDATE SET enabled=0,banned=1,touched=excluded.touched",
                            (target_uid, time.time()))
                con.execute("UPDATE gw_schedules SET status='cancelled' WHERE user_id=? AND status='pending'", (target_uid,))
            await event.reply(f"🚫 Giveaway access disabled for `{target_uid}`; pending schedules cancelled.")
            _log(owner_id, "ban_user", str(target_uid))

        @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwallow\s+(\d{5,})$"))
        async def allow_user(event):
            target_uid = int(event.pattern_match.group(1))
            with _db() as con:
                con.execute("INSERT INTO gw_users(user_id,enabled,banned,touched) VALUES(?,1,0,?) "
                            "ON CONFLICT(user_id) DO UPDATE SET enabled=1,banned=0,touched=excluded.touched",
                            (target_uid, time.time()))
            await event.reply(f"✅ Giveaway access restored for `{target_uid}`. Global switch must also be ON.")
            _log(owner_id, "allow_user", str(target_uid))

        @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwusers$"))
        async def list_users(event):
            with _db() as con:
                rows = con.execute("SELECT user_id,enabled,banned FROM gw_users ORDER BY touched DESC LIMIT 50").fetchall()
            lines = ["👥 **Giveaway users (last 50)**"]
            lines += [f"`{r['user_id']}` · {'BANNED' if r['banned'] else ('ON' if r['enabled'] else 'OFF')}" for r in rows]
            await event.reply("\n".join(lines))

        @client.on(events.NewMessage(outgoing=True, pattern=r"(?i)^\.gwlogs$"))
        async def owner_logs(event):
            with _db() as con:
                rows = con.execute("SELECT user_id,action,detail,created FROM gw_logs ORDER BY id DESC LIMIT 25").fetchall()
            lines = ["📜 **Recent Giveaway activity**"]
            for r in rows:
                dt = datetime.fromtimestamp(r["created"], TZ).strftime("%d-%b %I:%M:%S %p")
                lines.append(f"{dt} · `{r['user_id']}` · {r['action']} · {r['detail'][:80]}")
            await event.reply("\n".join(lines)[:3900])

    asyncio.create_task(restore_schedules())
    log.info("Giveaway add-on registered for user %s", user_id)
    return True
