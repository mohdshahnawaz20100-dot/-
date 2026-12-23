"""SHAHNAWAZ JARVIS - ADVANCE text studio and owner control module.

Integration (main bot):
    from advance import register_advance
    register_advance(bot, OWNER_ID, mode="bot")

Integration (owner's userbot, inside start_ub after `await ub.start()`):
    if int(uid) == OWNER_ID:
        register_advance(ub, OWNER_ID, mode="userbot")

The module deliberately uses unique command names so it does not replace the
existing .animate/.wave/.gm/.gn/.hi handlers in the supplied project.
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Optional

from telethon import Button, events

LOG = logging.getLogger("SHAHNAWAZ_ADVANCE")
BRAND = "⚡ SHAHNAWAZ BOT"
PANEL = "⚡ SHAHNAWAZ BOT — ADVANCE CONTROL"
DATA_DIR = Path(os.getenv("JARVIS_DATA_DIR", os.getenv("DATA_DIR", "./clonex_data")))
DB_PATH = DATA_DIR / "advance.sqlite3"

_BOLD = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭"
    "𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇"
    "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵"
)
_ITALIC = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    "𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍"
    "𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧"
)
_SMALL = str.maketrans({
    "a":"ᴀ", "b":"ʙ", "c":"ᴄ", "d":"ᴅ", "e":"ᴇ", "f":"ꜰ", "g":"ɢ",
    "h":"ʜ", "i":"ɪ", "j":"ᴊ", "k":"ᴋ", "l":"ʟ", "m":"ᴍ", "n":"ɴ",
    "o":"ᴏ", "p":"ᴘ", "q":"ǫ", "r":"ʀ", "s":"ꜱ", "t":"ᴛ", "u":"ᴜ",
    "v":"ᴠ", "w":"ᴡ", "x":"x", "y":"ʏ", "z":"ᴢ"
})


def _db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("""CREATE TABLE IF NOT EXISTS advance_usage (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER NOT NULL,
        chat_id INTEGER,
        command TEXT NOT NULL,
        created_at INTEGER NOT NULL
    )""")
    con.commit()
    return con


def _log_use(owner_id: int, chat_id: int, command: str):
    try:
        with _db() as con:
            con.execute(
                "INSERT INTO advance_usage(owner_id,chat_id,command,created_at) VALUES(?,?,?,?)",
                (owner_id, chat_id, command, int(time.time()))
            )
    except Exception:
        LOG.exception("Could not save advance usage")


def _decorate(style: str, value: str) -> str:
    value = value.strip()
    if style == "bigtext":
        return "╔" + "═" * min(max(len(value), 12), 38) + "╗\n" + value.upper() + "\n╚" + "═" * min(max(len(value), 12), 38) + "╝"
    if style == "smalltext":
        return value.lower().translate(_SMALL)
    if style == "boldtext":
        return value.translate(_BOLD)
    if style == "italictext":
        return value.translate(_ITALIC)
    if style == "undertext":
        return "".join(ch + ("\u0332" if ch != " " else "") for ch in value)
    if style == "striketext":
        return "".join(ch + ("\u0336" if ch != " " else "") for ch in value)
    if style == "reverse":
        return value[::-1]
    if style == "fancy":
        return "✦ " + value.translate(_BOLD) + " ✦"
    if style == "boxtext":
        lines = value.splitlines() or [value]
        width = min(max(max(map(len, lines)), 8), 48)
        return "┏" + "━" * (width + 2) + "┓\n" + "\n".join("┃ " + x[:width].ljust(width) + " ┃" for x in lines) + "\n┗" + "━" * (width + 2) + "┛"
    return value


def register_advance(client, owner_id: int, mode: str = "bot") -> bool:
    """Register non-conflicting advance commands on an existing Telethon client.

    mode='bot': adds /Advance, /Advhelp, /Advstatus for the owner.
    mode='userbot': adds dot-prefixed text-studio commands for the owner.
    """
    owner_id = int(owner_id or 0)
    if client is None or not owner_id:
        raise ValueError("register_advance requires a connected client and numeric OWNER_ID")
    if mode not in {"bot", "userbot"}:
        raise ValueError("mode must be 'bot' or 'userbot'")

    async def owner_only(event):
        return int(event.sender_id or 0) == owner_id

    async def send_panel(event):
        if not await owner_only(event):
            return
        text = (
            f"**{PANEL}**\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🧠 AI Brain — existing Jarvis module\n"
            "✨ Text Studio — custom typography\n"
            "⏱ Automation — existing Jarvis scheduler\n"
            "📚 Study Assistant — existing quiz modules\n"
            "🛡 Security — owner checks enabled\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Use `/Advhelp` for bot commands or `.advhelp` on the owner userbot."
        )
        await event.respond(text, buttons=[
            [Button.inline("✨ Text Studio", b"shadv:text"), Button.inline("📊 Status", b"shadv:status")],
            [Button.inline("📖 Help", b"shadv:help")]
        ])

    async def help_cmd(event):
        if not await owner_only(event):
            return
        await event.respond(
            f"**{BRAND} — ADVANCE TEXT STUDIO**\n\n"
            "`.bigtext <text>` — framed large text\n"
            "`.smalltext <text>` — small-cap style\n"
            "`.boldtext <text>` — bold Unicode\n"
            "`.italictext <text>` — italic Unicode\n"
            "`.undertext <text>` — underline effect\n"
            "`.striketext <text>` — strike-through effect\n"
            "`.fancy <text>` — decorative bold\n"
            "`.boxtext <text>` — boxed text\n"
            "`.reverse <text>` — reverse text\n\n"
            "Reply to a message with any command to format its text.\n"
            "Existing `.animate`, `.wave`, `.gm`, `.gn`, `.hi` commands remain unchanged."
        )

    async def status_cmd(event):
        if not await owner_only(event):
            return
        try:
            with _db() as con:
                total = con.execute("SELECT COUNT(*) FROM advance_usage WHERE owner_id=?", (owner_id,)).fetchone()[0]
                recent = con.execute("SELECT COUNT(*) FROM advance_usage WHERE owner_id=? AND created_at>=?", (owner_id, int(time.time()) - 86400)).fetchone()[0]
            db_status = "✅ Ready"
        except Exception as exc:
            total, recent, db_status = 0, 0, f"⚠️ {type(exc).__name__}"
        await event.respond(
            f"**{BRAND} — ADVANCE STATUS**\n\n"
            f"Owner verification: ✅ Active\nSQLite: {db_status}\n"
            f"Text Studio uses: `{total}` total / `{recent}` today\n"
            f"Mode: `{mode}`\n\n"
            "Existing Jarvis, scheduler and study modules are managed by your current project."
        )

    async def text_effect(event):
        if not await owner_only(event):
            return
        raw = (event.raw_text or "").strip()
        command, _, value = raw.partition(" ")
        command = command.lstrip(".").lower()
        if not value.strip() and event.is_reply:
            reply = await event.get_reply_message()
            value = (reply.raw_text or "") if reply else ""
        if not value.strip():
            await event.respond(f"Usage: `.{command} Your custom text` (or reply to a text message)")
            return
        result = _decorate(command, value)
        _log_use(owner_id, int(event.chat_id or 0), command)
        await event.respond(result[:3900])

    async def callback(event):
        if not await owner_only(event):
            await event.answer("Owner only", alert=True)
            return
        key = event.data.decode("utf-8", "ignore")
        if key == "shadv:text":
            await event.answer("Text commands: .bigtext, .smalltext, .boldtext, .italictext, .undertext, .striketext, .fancy, .boxtext, .reverse", alert=True)
        elif key == "shadv:status":
            await event.answer("Run /Advstatus or .advstatus for details.", alert=True)
        elif key == "shadv:help":
            await event.answer("Run /Advhelp or .advhelp for the command list.", alert=True)

    if mode == "bot":
        client.add_event_handler(send_panel, events.NewMessage(pattern=r"(?i)^/(?:Advance|Advpanel)(?:@\w+)?$"))
        client.add_event_handler(help_cmd, events.NewMessage(pattern=r"(?i)^/Advhelp(?:@\w+)?$"))
        client.add_event_handler(status_cmd, events.NewMessage(pattern=r"(?i)^/Advstatus(?:@\w+)?$"))
    else:
        names = "bigtext|smalltext|boldtext|italictext|undertext|striketext|fancy|boxtext|reverse"
        client.add_event_handler(help_cmd, events.NewMessage(outgoing=True, pattern=r"(?i)^\.advhelp$"))
        client.add_event_handler(status_cmd, events.NewMessage(outgoing=True, pattern=r"(?i)^\.advstatus$"))
        client.add_event_handler(text_effect, events.NewMessage(outgoing=True, pattern=rf"(?i)^\.(?:{names})(?:\s|$)"))
    client.add_event_handler(callback, events.CallbackQuery(data=re.compile(rb"^shadv:")))
    LOG.info("Advance module registered: mode=%s owner=%s", mode, owner_id)
    return True
