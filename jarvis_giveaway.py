#!/usr/bin/env python3
# SHAHNAWAZ JARVIS - safe Telegram giveaway helper
# Register with register_jarvis_giveaway(userbot, OWNER_ID, ACCOUNT_ID)

import os
import re
import time
import sqlite3
import secrets
import logging
from pathlib import Path
from contextlib import contextmanager

from telethon import events

log = logging.getLogger("SHAHNAWAZ_GIVEAWAY")
DATA_DIR = Path(os.getenv("JARVIS_DATA_DIR", os.getenv("DATA_DIR", "./clonex_data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "jarvis_giveaway.sqlite3"


@contextmanager
def _db():
    conn = sqlite3.connect(DB_PATH, timeout=25)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS own_giveaways (
        giveaway_id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL, chat_id INTEGER NOT NULL,
        title TEXT NOT NULL, status TEXT NOT NULL, winner_id INTEGER,
        created_at INTEGER NOT NULL, closed_at INTEGER)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS giveaway_entries (
        giveaway_id TEXT NOT NULL, user_id INTEGER NOT NULL, display_name TEXT,
        username TEXT, joined_at INTEGER NOT NULL,
        PRIMARY KEY(giveaway_id,user_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS tracked_giveaways (
        track_id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL, url TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL)""")
    conn.commit()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def register_jarvis_giveaway(client, owner_id, account_id):
    owner_id = int(owner_id or 0)
    account_id = int(account_id or 0)
    if not owner_id or account_id != owner_id:
        log.info("Giveaway helper skipped for non-owner account")
        return False

    async def is_owner(event):
        return int(event.sender_id or 0) == owner_id

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwhelp$"))
    async def gw_help(event):
        if not await is_owner(event):
            return
        await event.reply(
            "🎁 **JARVIS GIVEAWAY COMMANDS**\n\n"
            "Own giveaway:\n"
            "`.gwcreate Prize / title` — create in this chat\n"
            "`.gwjoin ID` — participant joins\n"
            "`.gwparticipants ID` — participant count/list\n"
            "`.gwdraw ID` — close and choose one random winner\n"
            "`.gwclose ID` — close without drawing\n\n"
            "Other Telegram giveaways:\n"
            "`.gwtrack https://t.me/...` — save giveaway link\n"
            "`.gwtracks` — show saved links\n"
            "`.gwuntrack ID` — remove a saved link\n\n"
            "Note: external Telegram giveaway mein official Join/Participate action tumhe khud karna hoga. Jarvis fake entries, mass-join ya automatic spam nahi karta."
        )

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwcreate\s+([\s\S]+)$"))
    async def gw_create(event):
        if not await is_owner(event):
            return
        title = event.pattern_match.group(1).strip()[:180]
        gid = secrets.token_hex(4)
        with _db() as conn:
            conn.execute("INSERT INTO own_giveaways VALUES(?,?,?,?,?,?,?,?)",
                         (gid, owner_id, int(event.chat_id), title, "open", None, int(time.time()), None))
        await event.reply(
            f"🎁 **Giveaway created**\nID: `{gid}`\nPrize/title: **{title}**\n"
            f"Participants can enter with `.gwjoin {gid}` in this chat.\n"
            f"After entries close, run `.gwparticipants {gid}` and `.gwdraw {gid}`."
        )

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwjoin\s+([a-f0-9]{8})$"))
    async def gw_join(event):
        gid = event.pattern_match.group(1).lower()
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False):
            await event.reply("Telegram user account se hi entry allowed hai.")
            return
        with _db() as conn:
            row = conn.execute("SELECT chat_id,status FROM own_giveaways WHERE giveaway_id=?", (gid,)).fetchone()
            if not row or int(row[0]) != int(event.chat_id):
                await event.reply("Giveaway ID is chat mein nahi mila.")
                return
            if row[1] != "open":
                await event.reply("Is giveaway ki entries close ho chuki hain.")
                return
            cur = conn.execute("INSERT OR IGNORE INTO giveaway_entries VALUES(?,?,?,?,?)",
                (gid, int(sender.id), (getattr(sender, "first_name", "") or "User")[:100],
                 (getattr(sender, "username", "") or "")[:64], int(time.time())))
        await event.reply("✅ Entry recorded!" if cur.rowcount else "ℹ️ Tumhari entry pehle se recorded hai.")

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwparticipants\s+([a-f0-9]{8})$"))
    async def gw_participants(event):
        if not await is_owner(event):
            return
        gid = event.pattern_match.group(1).lower()
        with _db() as conn:
            giveaway = conn.execute("SELECT title,status,chat_id FROM own_giveaways WHERE giveaway_id=? AND owner_id=?", (gid, owner_id)).fetchone()
            rows = conn.execute("SELECT user_id,display_name,username FROM giveaway_entries WHERE giveaway_id=? ORDER BY joined_at", (gid,)).fetchall()
        if not giveaway:
            await event.reply("Giveaway ID nahi mila.")
            return
        text = [f"🎁 **{giveaway[0]}** — {giveaway[1]}", f"Participants: **{len(rows)}**"]
        text.extend(f"{i}. {name} (@{username}) — `{uid}`" for i,(uid,name,username) in enumerate(rows[:60],1))
        if len(rows) > 60:
            text.append(f"... plus {len(rows)-60} more.")
        await event.reply("\n".join(text))

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwdraw\s+([a-f0-9]{8})$"))
    async def gw_draw(event):
        if not await is_owner(event):
            return
        gid = event.pattern_match.group(1).lower()
        with _db() as conn:
            giveaway = conn.execute("SELECT title,status FROM own_giveaways WHERE giveaway_id=? AND owner_id=?", (gid, owner_id)).fetchone()
            rows = conn.execute("SELECT user_id,display_name,username FROM giveaway_entries WHERE giveaway_id=?", (gid,)).fetchall()
            if not giveaway:
                await event.reply("Giveaway ID nahi mila.")
                return
            if giveaway[1] != "open":
                await event.reply("Giveaway already close/drawn hai.")
                return
            if not rows:
                await event.reply("Abhi koi participant nahi. Draw nahi kiya.")
                return
            winner = secrets.choice(rows)
            conn.execute("UPDATE own_giveaways SET status='drawn',winner_id=?,closed_at=? WHERE giveaway_id=?",
                         (int(winner[0]), int(time.time()), gid))
        await event.reply(
            f"🏆 **GIVEAWAY DRAW COMPLETE**\n{giveaway[0]}\n"
            f"Winner: **{winner[1]}** (@{winner[2] or 'no_username'})\n"
            f"Telegram ID: `{winner[0]}`\nEntries: **{len(rows)}**\n"
            f"Selection: random draw from recorded unique participants."
        )

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwclose\s+([a-f0-9]{8})$"))
    async def gw_close(event):
        if not await is_owner(event):
            return
        gid = event.pattern_match.group(1).lower()
        with _db() as conn:
            cur = conn.execute("UPDATE own_giveaways SET status='closed',closed_at=? WHERE giveaway_id=? AND owner_id=? AND status='open'",
                               (int(time.time()), gid, owner_id))
        await event.reply("🔒 Giveaway closed." if cur.rowcount else "Open giveaway nahi mila.")

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwtrack\s+(https?://\S+)(?:\s+([\s\S]+))?$"))
    async def gw_track(event):
        if not await is_owner(event):
            return
        url = event.pattern_match.group(1).strip()
        note = (event.pattern_match.group(2) or "External giveaway — check eligibility and enter manually").strip()[:250]
        if not re.match(r"^https?://(?:t\.me|telegram\.me)/", url, re.I):
            await event.reply("Telegram link do, e.g. `.gwtrack https://t.me/channel/123`")
            return
        tid = secrets.token_hex(4)
        with _db() as conn:
            conn.execute("INSERT INTO tracked_giveaways VALUES(?,?,?,?,?)",
                         (tid, owner_id, url[:1000], note, int(time.time())))
        await event.reply(f"🔖 Giveaway link saved. ID: `{tid}`\n{url}\n{note}\n\nJarvis link track karega; official Join action tumhe khud karna hoga.")

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwtracks$"))
    async def gw_tracks(event):
        if not await is_owner(event):
            return
        with _db() as conn:
            rows = conn.execute("SELECT track_id,url,note FROM tracked_giveaways WHERE owner_id=? ORDER BY created_at DESC LIMIT 30", (owner_id,)).fetchall()
        if not rows:
            await event.reply("No tracked giveaways.")
            return
        await event.reply("🔖 **Tracked giveaways**\n" + "\n".join(f"`{tid}` {url}\n{note}" for tid,url,note in rows))

    @client.on(events.NewMessage(incoming=True, outgoing=True, pattern=r"(?i)^\.gwuntrack\s+([a-f0-9]{8})$"))
    async def gw_untrack(event):
        if not await is_owner(event):
            return
        tid = event.pattern_match.group(1).lower()
        with _db() as conn:
            cur = conn.execute("DELETE FROM tracked_giveaways WHERE track_id=? AND owner_id=?", (tid, owner_id))
        await event.reply("🗑️ Tracked link removed." if cur.rowcount else "Tracking ID nahi mila.")

    log.info("JARVIS giveaway helper registered for owner %s", owner_id)
    return True
