#!/usr/bin/env python3
# SHAHNAWAZ JARVIS - add-on for the existing Telethon bot/userbot
# Register with: register_jarvis(bot, OWNER_ID, auto_reply=True)

import os
import re
import asyncio
import html
from urllib.parse import quote_plus
import json
import time
import sqlite3
import logging
import tempfile
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime

import aiohttp
from telethon import events, Button

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

log = logging.getLogger("SHAHNAWAZ_JARVIS")

DATA_DIR = Path(os.getenv("JARVIS_DATA_DIR", os.getenv("DATA_DIR", "./clonex_data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "jarvis_memory.sqlite3"
MAX_FILE_MB = max(1, min(int(os.getenv("JARVIS_MAX_FILE_MB", "20")), 50))
MAX_TEXT_CHARS = 24000
DEFAULT_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
SYSTEM_PROMPT = (
    "You are SHAHNAWAZ JARVIS, a capable, honest personal assistant. "
    "Reply in the language the person uses, including natural Hinglish. "
    "Use supplied conversation memory when relevant. Never claim you performed an action "
    "unless the connected Telegram tool actually completed it. Be clear about limitations. "
    "For medical, legal, financial or religious matters, give careful educational information "
    "and distinguish facts from uncertainty."
)


@contextmanager
def _db():
    conn = sqlite3.connect(DB_PATH, timeout=25)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS memories (
        owner_id INTEGER NOT NULL, chat_id INTEGER NOT NULL, role TEXT NOT NULL,
        content TEXT NOT NULL, created_at INTEGER NOT NULL)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_chat ON memories(owner_id, chat_id, created_at)")
    conn.execute("""CREATE TABLE IF NOT EXISTS scheduled_jobs (
        task_id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL, chat_id INTEGER NOT NULL,
        target_id INTEGER NOT NULL, target_label TEXT NOT NULL, message TEXT NOT NULL,
        due_at INTEGER NOT NULL, status TEXT NOT NULL, created_at INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS authorized_groups (
        owner_id INTEGER NOT NULL, chat_id INTEGER NOT NULL, title TEXT,
        PRIMARY KEY(owner_id, chat_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS jarvis_settings (
        owner_id INTEGER NOT NULL, setting TEXT NOT NULL, value TEXT NOT NULL,
        PRIMARY KEY(owner_id, setting))""")
    conn.commit()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _save_memory(owner_id, chat_id, role, content):
    content = (content or "").strip()[:5000]
    if not content:
        return
    with _db() as conn:
        conn.execute("INSERT INTO memories VALUES(?,?,?,?,?)",
                     (int(owner_id), int(chat_id), role, content, int(time.time())))
        conn.execute("""DELETE FROM memories WHERE rowid IN (
            SELECT rowid FROM memories WHERE owner_id=? AND chat_id=?
            ORDER BY created_at DESC LIMIT -1 OFFSET 30)""", (int(owner_id), int(chat_id)))


def _get_memory(owner_id, chat_id):
    with _db() as conn:
        rows = conn.execute("SELECT role,content FROM memories WHERE owner_id=? AND chat_id=? ORDER BY created_at DESC LIMIT 12",
                            (int(owner_id), int(chat_id))).fetchall()
    return list(reversed(rows))


async def _groq_chat(prompt, history=None, system_prompt=None):
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY Render Environment mein set nahi hai.")
    messages = [{"role": "system", "content": system_prompt or SYSTEM_PROMPT}]
    for role, content in (history or [])[-10:]:
        messages.append({"role": role if role in ("user", "assistant") else "user", "content": content})
    messages.append({"role": "user", "content": prompt[:MAX_TEXT_CHARS]})
    timeout = aiohttp.ClientTimeout(total=60)
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = {"model": DEFAULT_MODEL, "messages": messages, "temperature": 0.4, "max_tokens": 1800}
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post("https://api.groq.com/openai/v1/chat/completions", json=payload, headers=headers) as resp:
            data = await resp.json(content_type=None)
            if resp.status != 200:
                detail = data.get("error", {}).get("message", str(data)) if isinstance(data, dict) else str(data)
                raise RuntimeError(f"Groq HTTP {resp.status}: {detail[:350]}")
            return data["choices"][0]["message"]["content"].strip()


async def _transcribe(path):
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Voice transcription ke liye GROQ_API_KEY chahiye.")
    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {key}"}
    timeout = aiohttp.ClientTimeout(total=90)
    with open(path, "rb") as audio:
        form = aiohttp.FormData()
        form.add_field("file", audio, filename=Path(path).name, content_type="application/octet-stream")
        form.add_field("model", os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo"))
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, data=form, headers=headers) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    raise RuntimeError(f"Transcription HTTP {resp.status}: {str(data)[:250]}")
                return (data.get("text") or "").strip()


def _extract_text(path, filename):
    suffix = Path(filename or path).suffix.lower()
    if suffix == ".pdf":
        if PdfReader is None:
            raise RuntimeError("PDF reader missing. requirements.txt mein pypdf add karo.")
        reader = PdfReader(path)
        parts = []
        for page in reader.pages[:100]:
            parts.append(page.extract_text() or "")
        text = "\n".join(parts)
    elif suffix in (".txt", ".md", ".py", ".js", ".json", ".yaml", ".yml", ".html", ".css", ".xml", ".csv", ".log", ".ini", ".sh"):
        for encoding in ("utf-8", "utf-8-sig", "latin-1"):
            try:
                text = Path(path).read_text(encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
    elif suffix == ".docx":
        try:
            from docx import Document
            doc = Document(path)
            text = "\n".join(p.text for p in doc.paragraphs)
            for table in doc.tables:
                for row in table.rows:
                    text += "\n" + " | ".join(cell.text for cell in row.cells)
        except ImportError:
            raise RuntimeError("DOCX support ke liye requirements.txt mein python-docx add karo.")
    else:
        raise RuntimeError("Supported files: PDF, TXT, MD, DOCX, PY, JS, JSON, CSV, HTML, CSS, XML, LOG.")
    return (text or "").strip()[:MAX_TEXT_CHARS]


def register_jarvis(client, owner_id, auto_reply=True):
    """Attach Jarvis to an existing Telethon client. No second Telegram session is created."""
    owner_id = int(owner_id or 0)
    if not owner_id:
        log.warning("Jarvis disabled: OWNER_ID is not configured")
        return

    async def owner_only(event):
        return int(event.sender_id or 0) == owner_id

    async def answer(event, prompt, attachment_context=""):
        status = await event.reply("🤖 **JARVIS is thinking...**")
        try:
            history = _get_memory(owner_id, event.chat_id)
            full_prompt = (attachment_context + "\n\n" if attachment_context else "") + prompt
            with _db() as conn:
                pref = conn.execute("SELECT value FROM jarvis_settings WHERE owner_id=? AND setting='language'", (owner_id,)).fetchone()
            language_mode = pref[0] if pref else "auto"
            style_prompt = SYSTEM_PROMPT + (" Reply naturally in Hinglish by default." if language_mode == "hinglish" else " Follow the user's language." if language_mode == "auto" else " Reply in clear English.")
            result = await _groq_chat(full_prompt, history, style_prompt)
            _save_memory(owner_id, event.chat_id, "user", prompt)
            _save_memory(owner_id, event.chat_id, "assistant", result)
            await status.edit("🤖 **JARVIS**\n\n" + result[:3900])
        except Exception as exc:
            await status.edit("❌ **JARVIS Error**\n" + str(exc)[:900])

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvis(?:\s+([\s\S]+))?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvis(?:\s+([\s\S]+))?$"))
    async def jarvis_command(event):
        if not await owner_only(event):
            return
        prompt = (event.pattern_match.group(1) or "").strip()
        if not prompt:
            await event.reply("Use: `.jarvis apne aaj ke tasks plan karo`\nYa `.jarvis <question>`")
            return
        await answer(event, prompt)

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvisfiles(?:\s+([\s\S]+))?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvisfiles(?:\s+([\s\S]+))?$"))
    async def jarvis_files(event):
        if not await owner_only(event):
            return
        reply = await event.get_reply_message()
        media_message = reply if reply and reply.media else (event if event.media else None)
        if not media_message:
            await event.reply("Kisi PDF/TXT/DOCX/code file par reply karke `.jarvisfiles is file ka summary do` bhejo.")
            return
        name = getattr(getattr(media_message, "file", None), "name", None) or "document.bin"
        size = getattr(getattr(media_message, "file", None), "size", 0) or 0
        if size and size > MAX_FILE_MB * 1024 * 1024:
            await event.reply(f"❌ File {MAX_FILE_MB} MB limit se badi hai.")
            return
        status = await event.reply("📂 **JARVIS: File read kar raha hai...**")
        path = None
        try:
            with tempfile.TemporaryDirectory(prefix="jarvis_") as tmp:
                path = await client.download_media(media_message, file=tmp)
                if not path:
                    raise RuntimeError("Telegram file download nahi ho paya.")
                if os.path.getsize(path) > MAX_FILE_MB * 1024 * 1024:
                    raise RuntimeError(f"File {MAX_FILE_MB} MB limit se badi hai.")
                extracted = _extract_text(path, name)
                if not extracted:
                    raise RuntimeError("File se readable text nahi mila. Scanned PDF/image ke liye OCR/vision integration alag se chahiye.")
                instruction = (event.pattern_match.group(1) or "Is file ka detailed summary do, important points aur action items nikalo.").strip()
                await answer(event, instruction, f"FILE: {name}\nEXTRACTED CONTENT:\n{extracted}")
                try:
                    await status.delete()
                except Exception:
                    pass
        except Exception as exc:
            await status.edit("❌ **File Reader Error**\n" + str(exc)[:900])

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvisvoice(?:\s+(.+))?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvisvoice(?:\s+(.+))?$"))
    async def jarvis_voice(event):
        if not await owner_only(event):
            return
        reply = await event.get_reply_message()
        if not reply or not (getattr(reply, "voice", False) or getattr(reply, "audio", False)):
            await event.reply("Kisi voice note/audio par reply karke `.jarvisvoice` bhejo.")
            return
        status = await event.reply("🎧 Voice note transcribe kar raha hoon...")
        try:
            with tempfile.TemporaryDirectory(prefix="jarvis_voice_") as tmp:
                path = await client.download_media(reply, file=tmp)
                if not path:
                    raise RuntimeError("Audio download nahi hua.")
                transcript = await _transcribe(path)
                if not transcript:
                    raise RuntimeError("Voice se text detect nahi hua.")
                await status.edit("📝 **Transcript:**\n" + transcript[:3000])
                followup = (event.pattern_match.group(1) or "Is voice message ka jawab do.").strip()
                await answer(event, followup, "VOICE TRANSCRIPT:\n" + transcript)
        except Exception as exc:
            await status.edit("❌ Voice error: " + str(exc)[:800])

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarmemory(?:\s+(clear|show))?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarmemory(?:\s+(clear|show))?$"))
    async def jarvis_memory(event):
        if not await owner_only(event):
            return
        action = (event.pattern_match.group(1) or "show").lower()
        if action == "clear":
            with _db() as conn:
                conn.execute("DELETE FROM memories WHERE owner_id=? AND chat_id=?", (owner_id, event.chat_id))
            await event.reply("🧠 Is chat ki Jarvis memory clear kar di.")
        else:
            rows = _get_memory(owner_id, event.chat_id)
            if not rows:
                await event.reply("Is chat ki memory abhi empty hai.")
            else:
                preview = "\n".join(f"• **{r}**: {c[:180]}" for r, c in rows[-8:])
                await event.reply("🧠 **Recent Jarvis Memory**\n\n" + preview[:3500])

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvisstatus$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvisstatus$"))
    async def jarvis_status(event):
        if await owner_only(event):
            key_ok = bool(os.getenv("GROQ_API_KEY", "").strip())
            await event.reply(
                "🤖 **SHAHNAWAZ JARVIS STATUS**\n"
                f"• AI: {'Configured' if key_ok else 'GROQ_API_KEY missing'}\n"
                f"• Model: `{DEFAULT_MODEL}`\n"
                f"• Memory: SQLite (`{DB_PATH.name}`)\n"
                f"• File limit: {MAX_FILE_MB} MB\n"
                "• File reader: PDF/TXT/DOCX/code (text-based)\n"
                "• Voice: Groq Whisper transcription\n"
                "• Access: Owner only"
            )

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvishelp$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvishelp$"))
    async def jarvis_help(event):
        if await owner_only(event):
            await event.reply(
                "🤖 **SHAHNAWAZ JARVIS COMMANDS**\n\n"
                "`.jarvis <question>` — AI conversation\n"
                "`.jarvisfiles <instruction>` — replied file read + analysis\n"
                "`.jarvisvoice` — replied voice note transcription + answer\n"
                "`.jarmemory show` — recent memory\n"
                "`.jarmemory clear` — clear this chat memory\n"
                "`.jarvisstatus` — module status\n"
                "`.jarvisresearch <topic>` — web search + summary\n"
                "`.jarvisquiz <topic>` — NEET/JEE practice quiz\n"
                "`.jarvisTasks` / `.jarcancel ID` — scheduled tasks\n"
                "`.jarvisgroup allow/remove/list` — group permissions\n"
                "`.jarvispanel` — dashboard\n"
                "Natural schedule: `Jarvis, @username ko 2 min baad DM karna: Hello`\n"
                "Reply to a person: `Jarvis, is bande ko 2 min baad msg karna: Hello`\n"
                "Auto-reply: message ki shuruaat `Jarvis` se karo."
            )

    if auto_reply:
        @client.on(events.NewMessage(incoming=True))
        async def jarvis_mention_reply(event):
            if not event.raw_text:
                return
            text = event.raw_text.strip()
            if event.is_group:
                normalized = " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split())
                if int(event.sender_id or 0) == owner_id and normalized in (
                    "jarvis yahan baat karo", "jarvis yahan baat kro",
                    "jarvis yahan pe baat karo", "jarvis yahan pe baat kro",
                    "jarvis yahan active ho jao"
                ):
                    chat = await event.get_chat()
                    title = getattr(chat, "title", "Telegram group")
                    with _db() as conn:
                        conn.execute("INSERT OR REPLACE INTO authorized_groups(owner_id,chat_id,title) VALUES(?,?,?)",
                                     (owner_id, int(event.chat_id), title))
                    await event.reply("✅ Is group mein JARVIS active hai. Members apna message `Jarvis` se start karein.")
                    raise events.StopPropagation
                if int(event.sender_id or 0) == owner_id and normalized in (
                    "jarvis yahan status", "jarvis yahan ka status"
                ):
                    with _db() as conn:
                        enabled_now = conn.execute(
                            "SELECT 1 FROM authorized_groups WHERE owner_id=? AND chat_id=?",
                            (owner_id, int(event.chat_id))
                        ).fetchone()
                    await event.reply("✅ JARVIS is group mein ACTIVE hai." if enabled_now else "⏸️ JARVIS is group mein OFF hai.")
                    raise events.StopPropagation
                if int(event.sender_id or 0) == owner_id and normalized in (
                    "jarvis yahan chup ho jao", "jarvis yahan chup ho ja", "jarvis chup ho jao",
                    "jarvis yahan band ho jao", "jarvis yahan off ho jao"
                ):
                    with _db() as conn:
                        conn.execute("DELETE FROM authorized_groups WHERE owner_id=? AND chat_id=?",
                                     (owner_id, int(event.chat_id)))
                    await event.reply("⏸️ Is group mein JARVIS band kar diya.")
                    raise events.StopPropagation
                with _db() as conn:
                    enabled = conn.execute("SELECT 1 FROM authorized_groups WHERE owner_id=? AND chat_id=?",
                                           (owner_id, int(event.chat_id))).fetchone()
                if not enabled:
                    return
            elif int(event.sender_id or 0) != owner_id:
                return
            match = re.match(r"(?i)^jarvis[,:\s-]*(.*)$", text, re.S)
            if not match or not match.group(1).strip():
                return
            natural_text = match.group(1).strip()
            if await _handle_natural_schedule(event, natural_text):
                raise events.StopPropagation
            await answer(event, natural_text)



    # ---------- Persistent scheduler, DM/group targeting and confirmations ----------
    async def _resolve_target(event, raw_target=""):
        raw_target = (raw_target or "").strip()
        if raw_target.lower() in ("is bande", "is bande ko", "this person", "this user", ""):
            replied = await event.get_reply_message()
            if replied:
                sender = await replied.get_sender()
                if sender and not getattr(sender, "bot", False):
                    return int(sender.id), (getattr(sender, "first_name", None) or str(sender.id))
            # In a private chat, the other participant is the target.
            if not event.is_group and not event.is_channel:
                chat = await event.get_chat()
                if chat and int(getattr(chat, "id", 0)) != owner_id:
                    return int(chat.id), (getattr(chat, "first_name", None) or str(chat.id))
            return None, None
        if raw_target.startswith("@"):
            entity = await client.get_entity(raw_target)
            return int(entity.id), (getattr(entity, "first_name", None) or raw_target)
        if raw_target.isdigit():
            entity = await client.get_entity(int(raw_target))
            return int(entity.id), (getattr(entity, "first_name", None) or raw_target)
        return None, None

    def _parse_delay(text):
        # Relative delays in seconds/minutes/hours/days.
        m = re.search(r"(?i)(\d+)\s*(seconds?|secs?|sec|minutes?|mins?|min|hours?|hrs?|hr|days?|d)\s*(?:baad|later)", text)
        if m:
            n = int(m.group(1)); unit = m.group(2).lower()
            factor = 1 if unit.startswith(("s", "sec")) else 60 if unit.startswith(("m", "min")) else 3600 if unit.startswith(("h", "hr")) else 86400
            return max(1, n * factor), m.span()
        # Exact IST clock: 7:11, 7:11:00, 7:11 PM, 19:11:00.
        m = re.search(r"(?i)(?:\b(?:at|pe|par)\s*)?(\d{1,2}:\d{2}(?::\d{2})?)\s*(AM|PM)?", text)
        if not m:
            return None
        clock, meridiem = m.group(1), (m.group(2) or "").upper()
        fmt = ("%I:%M:%S %p" if clock.count(":") == 2 else "%I:%M %p") if meridiem else ("%H:%M:%S" if clock.count(":") == 2 else "%H:%M")
        try:
            parsed = datetime.strptime(clock + ((" " + meridiem) if meridiem else ""), fmt).time()
        except ValueError:
            return None
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        due = now.replace(hour=parsed.hour, minute=parsed.minute, second=parsed.second, microsecond=0)
        if due <= now:
            due += timedelta(days=1)
        return max(1, int((due - now).total_seconds())), m.span()


    async def _create_scheduled(event, target_id, target_label, message, delay_seconds):
        if not message.strip():
            await event.reply("Message text bhi do. Example: `Jarvis, @username ko 2 min baad DM karna: Hello!`")
            return True
        # Owner reminders are delivered to Saved Messages through the existing client.
        # For group delivery, require explicit owner authorization of that group.
        is_group_target = target_id < 0
        if is_group_target:
            with _db() as conn:
                allowed = conn.execute("SELECT 1 FROM authorized_groups WHERE owner_id=? AND chat_id=?", (owner_id, target_id)).fetchone()
            if not allowed:
                await event.reply("Ye group authorized nahi hai. Group mein `.jarvisgroup allow` chalao, phir schedule karo.")
                return True
        if not getattr(client, "_shahnawaz_jarvis_scheduler_started", False):
            try:
                client._shahnawaz_jarvis_scheduler_task = asyncio.get_running_loop().create_task(_scheduler_loop())
                client._shahnawaz_jarvis_scheduler_started = True
            except RuntimeError:
                pass
        import uuid
        task_id = uuid.uuid4().hex[:8]
        due = int(time.time()) + int(delay_seconds)
        with _db() as conn:
            conn.execute("INSERT INTO scheduled_jobs VALUES(?,?,?,?,?,?,?,?,?)",
                         (task_id, owner_id, int(event.chat_id), int(target_id), str(target_label)[:100], message[:3500], due, "pending", int(time.time())))
        mins = delay_seconds // 60
        delay_label = f"{delay_seconds} sec" if delay_seconds < 60 else (f"{mins} min" if delay_seconds < 3600 else (f"{delay_seconds//3600} hour(s)" if delay_seconds < 86400 else f"{delay_seconds//86400} day(s)"))
        await event.reply(
            f"⏰ **Scheduled message ready**\nTask ID: `{task_id}`\nTo: **{html.escape(str(target_label))}** (`{target_id}`)\nAfter: **{delay_label}**\nMessage: {message[:500]}\n\nSend karne ke liye confirm karo:",
            buttons=[[Button.inline("✅ Confirm schedule", data=f"jv:ok:{task_id}"), Button.inline("✖ Cancel", data=f"jv:no:{task_id}")]])
        return True

    async def _scheduler_loop():
        while True:
            try:
                with _db() as conn:
                    due_rows = conn.execute("SELECT task_id,target_id,target_label,message FROM scheduled_jobs WHERE owner_id=? AND status='confirmed' AND due_at<=? ORDER BY due_at LIMIT 10", (owner_id, int(time.time()))).fetchall()
                    for task_id, target_id, label, message in due_rows:
                        conn.execute("UPDATE scheduled_jobs SET status='sending' WHERE task_id=? AND status='confirmed'", (task_id,))
                for task_id, target_id, label, message in due_rows:
                    try:
                        await client.send_message("me" if int(target_id) == owner_id else int(target_id), message)
                        with _db() as conn:
                            conn.execute("UPDATE scheduled_jobs SET status='sent' WHERE task_id=?", (task_id,))
                        try:
                            await client.send_message(owner_id, f"✅ Jarvis ne scheduled message **{label}** ko bhej diya. Task `{task_id}`")
                        except Exception:
                            pass
                    except Exception as exc:
                        with _db() as conn:
                            conn.execute("UPDATE scheduled_jobs SET status='failed' WHERE task_id=?", (task_id,))
                        try:
                            await client.send_message(owner_id, f"❌ Task `{task_id}` send nahi hua: {str(exc)[:250]}")
                        except Exception:
                            pass
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Jarvis scheduler loop error")
            await asyncio.sleep(2)

    # Recover jobs interrupted by a process restart.
    with _db() as conn:
        conn.execute("UPDATE scheduled_jobs SET status='confirmed' WHERE owner_id=? AND status='sending'", (owner_id,))

    # Keep one worker per client registration.
    if not getattr(client, "_shahnawaz_jarvis_scheduler_started", False):
        try:
            client._shahnawaz_jarvis_scheduler_task = asyncio.get_running_loop().create_task(_scheduler_loop())
            client._shahnawaz_jarvis_scheduler_started = True
        except RuntimeError:
            log.warning("Jarvis scheduler starts when the Telethon event loop is active")

    @client.on(events.CallbackQuery(pattern=rb"^jv:(ok|no):([a-f0-9]{8})$"))
    async def jarvis_schedule_confirm(event):
        if int(event.sender_id or 0) != owner_id:
            await event.answer("Owner only", alert=True); return
        action, task_id = event.pattern_match.group(1).decode(), event.pattern_match.group(2).decode()
        with _db() as conn:
            row = conn.execute("SELECT status FROM scheduled_jobs WHERE task_id=? AND owner_id=?", (task_id, owner_id)).fetchone()
            if not row or row[0] != "pending":
                await event.answer("Task nahi mila ya pehle hi process ho chuka hai.", alert=True); return
            new_status = "confirmed" if action == "ok" else "cancelled"
            conn.execute("UPDATE scheduled_jobs SET status=? WHERE task_id=?", (new_status, task_id))
        await event.answer("Schedule confirmed" if action == "ok" else "Schedule cancelled", alert=True)
        try:
            await event.edit("✅ **Schedule confirmed.** Jarvis due time par message bhejega." if action == "ok" else "✖ **Schedule cancelled.**")
        except Exception:
            pass

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvisgroup(?:\s+(allow|remove|list))?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvisgroup(?:\s+(allow|remove|list))?$"))
    async def jarvis_group_access(event):
        if not await owner_only(event): return
        action = (event.pattern_match.group(1) or "list").lower()
        if action == "list":
            with _db() as conn:
                rows = conn.execute("SELECT chat_id,title FROM authorized_groups WHERE owner_id=? ORDER BY title", (owner_id,)).fetchall()
            await event.reply("**Authorized groups**\n" + ("\n".join(f"• {t or 'Group'} (`{cid}`)" for cid,t in rows) if rows else "No groups authorized.")); return
        if not event.is_group:
            await event.reply("Allow/remove command us group ke andar chalao."); return
        chat = await event.get_chat(); title = getattr(chat, "title", "Telegram group")
        with _db() as conn:
            if action == "allow":
                conn.execute("INSERT OR REPLACE INTO authorized_groups VALUES(?,?,?)", (owner_id, int(event.chat_id), title))
            else:
                conn.execute("DELETE FROM authorized_groups WHERE owner_id=? AND chat_id=?", (owner_id, int(event.chat_id)))
        await event.reply(f"✅ {title}: {'authorized' if action == 'allow' else 'removed'}.")

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvisTasks$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvisTasks$"))
    async def jarvis_tasks(event):
        if not await owner_only(event): return
        with _db() as conn:
            rows = conn.execute("SELECT task_id,target_label,message,due_at,status FROM scheduled_jobs WHERE owner_id=? AND status IN ('pending','confirmed','failed') ORDER BY due_at LIMIT 20", (owner_id,)).fetchall()
        if not rows:
            await event.reply("No pending Jarvis tasks."); return
        lines = [f"• `{tid}` → {label} | {datetime.fromtimestamp(due).strftime('%d-%m %H:%M:%S')} | **{st}**\n  {msg[:100]}" for tid,label,msg,due,st in rows]
        await event.reply("⏰ **Jarvis scheduled tasks**\n" + "\n".join(lines))

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarcancel(?:\s+([a-f0-9]{8}))?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarcancel(?:\s+([a-f0-9]{8}))?$"))
    async def jarvis_cancel_task(event):
        if not await owner_only(event): return
        task_id = event.pattern_match.group(1)
        if not task_id:
            await event.reply("Use `.jarcancel TASK_ID`"); return
        with _db() as conn:
            cur = conn.execute("UPDATE scheduled_jobs SET status='cancelled' WHERE task_id=? AND owner_id=? AND status IN ('pending','confirmed')", (task_id, owner_id))
        await event.reply("✅ Task cancelled." if cur.rowcount else "Task nahi mila ya already complete hai.")

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvisresearch\s+([\s\S]+)$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvisresearch\s+([\s\S]+)$"))
    async def jarvis_research(event):
        if not await owner_only(event): return
        query = event.pattern_match.group(1).strip()
        status = await event.reply("🌐 Web par research kar raha hoon...")
        try:
            url = "https://html.duckduckgo.com/html/?q=" + quote_plus(query)
            timeout = aiohttp.ClientTimeout(total=25)
            headers = {"User-Agent": "Mozilla/5.0 (compatible; JarvisResearch/1.0)"}
            async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
                async with session.get(url) as resp:
                    page = await resp.text()
                    if resp.status != 200: raise RuntimeError(f"Search HTTP {resp.status}")
            links = re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page, re.I|re.S)
            snippets = re.findall(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', page, re.I|re.S)
            results=[]
            for i,(href,title) in enumerate(links[:7]):
                clean=lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
                results.append(f"{i+1}. {clean(title)}\n{html.unescape(href)}\n{clean(snippets[i]) if i<len(snippets) else ''}")
            if not results: raise RuntimeError("Search results nahi mile; provider ne request block ki ho sakti hai.")
            summary = await _groq_chat("In web search snippets ko use karke Hinglish mein concise research summary banao. Facts aur uncertainty alag rakho. Sources ke URLs include karo.\n\n" + "\n\n".join(results))
            await status.edit("🌐 **JARVIS RESEARCH**\n\n" + summary[:3800])
        except Exception as exc:
            await status.edit("❌ Research error: " + str(exc)[:700])

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvisquiz\s+([\s\S]+)$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvisquiz\s+([\s\S]+)$"))
    async def jarvis_quiz(event):
        if not await owner_only(event): return
        topic = event.pattern_match.group(1).strip()
        status = await event.reply("📚 NEET/JEE quiz prepare kar raha hoon...")
        try:
            prompt = ("Create 5 accurate NEET/JEE-level MCQs in English about: " + topic + ". "
                      "Give four options A-D, mark the correct answer, and explain briefly. "
                      "Do not invent facts. Format clearly question by question.")
            result = await _groq_chat(prompt)
            await status.edit("📚 **STUDY QUIZ — " + topic[:100] + "**\n\n" + result[:3800])
        except Exception as exc:
            await status.edit("❌ Quiz error: " + str(exc)[:700])

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvissettings(?:\s+(show|language\s+(hinglish|auto|english)))?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvissettings(?:\s+(show|language\s+(hinglish|auto|english)))?$"))
    async def jarvis_settings(event):
        if not await owner_only(event): return
        command = (event.pattern_match.group(1) or "show").lower()
        language = event.pattern_match.group(2)
        if command.startswith("language") and language:
            with _db() as conn:
                conn.execute("INSERT OR REPLACE INTO jarvis_settings VALUES(?,?,?)", (owner_id, "language", language))
            await event.reply(f"✅ Jarvis language preference set: **{language}**")
            return
        with _db() as conn:
            row = conn.execute("SELECT value FROM jarvis_settings WHERE owner_id=? AND setting='language'", (owner_id,)).fetchone()
        await event.reply("⚙️ **JARVIS SETTINGS**\nLanguage: **" + (row[0] if row else "auto") + "**\nUse `.jarvissettings language hinglish|auto|english`")

    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvispanel$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvispanel$"))
    async def jarvis_dashboard(event):
        if not await owner_only(event): return
        with _db() as conn:
            pending = conn.execute("SELECT COUNT(*) FROM scheduled_jobs WHERE owner_id=? AND status IN ('pending','confirmed')", (owner_id,)).fetchone()[0]
            groups = conn.execute("SELECT COUNT(*) FROM authorized_groups WHERE owner_id=?", (owner_id,)).fetchone()[0]
        await event.reply("⚡ **SHAHNAWAZ JARVIS PANEL**\n"
            f"AI: {'Ready' if os.getenv('GROQ_API_KEY') else 'API key missing'} | Model: `{DEFAULT_MODEL}`\n"
            f"Pending schedules: **{pending}** | Authorized groups: **{groups}**\n\n"
            "`.jarvis <question>` AI chat\n`.jarvisfiles <instruction>` read replied file\n`.jarvisresearch <topic>` web research\n"
            "`.jarvisquiz <topic>` NEET/JEE quiz\n`.jarvisgroup allow/remove/list` group access\n"
            "`.jarvisTasks` list schedules | `.jarcancel ID` cancel\n`.jarvissettings` language settings | `.jarvisstatus` status\n`.jarvishelp` help\n"
            "Natural schedule: `Jarvis, @username ko 2 min baad DM karna: Hello`\n"
            "Reply to a person's message and say: `Jarvis, is bande ko 2 min baad msg karna: Hello`")

    # Natural-language scheduler intercepts before normal Jarvis auto-reply.
    async def _handle_natural_schedule(event, text_value):
        delay_data = _parse_delay(text_value)
        if not delay_data or not re.search(r"(?i)(msg|message|dm|bhej|send|yaad|remind)", text_value):
            return False
        delay, span = delay_data
        before = text_value[:span[0]].strip(" ,:-")
        after = text_value[span[1]:]
        target_match = re.search(r"(?i)(?:@([A-Za-z0-9_]{5,32})|\b(\d{5,15})\b)\s*(?:ko)?", before)
        target_id = target_label = None
        if re.search(r"(?i)\b(mujhe|mujhko|remind me|myself)\b", before):
            target_id, target_label = owner_id, "Saved Messages"
        elif target_match:
            raw = "@" + target_match.group(1) if target_match.group(1) else target_match.group(2)
            target_id, target_label = await _resolve_target(event, raw)
        elif re.search(r"(?i)is bande|this person", before):
            target_id, target_label = await _resolve_target(event, "is bande ko")
        elif event.is_group:
            # In a group, a reply to a member identifies the DM recipient.
            target_id, target_label = await _resolve_target(event, "is bande ko")
        else:
            target_id, target_label = await _resolve_target(event, "is bande ko")
        if re.search(r"(?i)\b(group|group mein|is group)\b", before):
            target_id = int(event.chat_id)
            chat_obj = await event.get_chat()
            target_label = getattr(chat_obj, "title", "Authorized group")
        if not target_id:
            await event.reply("Recipient identify nahi hua. Kisi bande ke message par reply karo ya `@username` do.")
            return True
        message_match = re.search(r"(?i)(?:msg|message|dm|bhej|send|yaad dilana|remind me)\s*(?:karna|bhejna|send)?\s*[:=-]\s*(.+)$", after.strip())
        message = message_match.group(1).strip() if message_match else after.strip(" ,:-")
        message = re.sub(r"(?i)^\s*(?:pe|par|at|ko)\s+", "", message).strip()
        message = re.sub(r"(?i)\s+(?:msg|message|dm)\s*(?:karna|bhejna|send)?\s*$", "", message).strip()
        if not message:
            # Alternative syntax: '2 min baad: Hello'
            message = re.sub(r"(?i)^\s*(?:mein|me|par|to)?\s*[:=-]\s*", "", after).strip()
        return await _create_scheduled(event, target_id, target_label, message, delay)

    # Optional Home Assistant bridge. Device changes require an owner button confirmation.
    @client.on(events.NewMessage(incoming=True, pattern=r"^\.jarvishome\s+(status|turn_on|turn_off)\s*([\w.-]+)?$"))
    @client.on(events.NewMessage(outgoing=True, pattern=r"^\.jarvishome\s+(status|turn_on|turn_off)\s*([\w.-]+)?$"))
    async def jarvis_home(event):
        if not await owner_only(event): return
        base = os.getenv("JARVIS_HA_URL", "").strip().rstrip("/")
        token = os.getenv("JARVIS_HA_TOKEN", "").strip()
        action = event.pattern_match.group(1); entity = event.pattern_match.group(2)
        if not base or not token:
            await event.reply("Smart Home configure karne ke liye Home Assistant ka JARVIS_HA_URL aur JARVIS_HA_TOKEN environment variables set karo."); return
        if action == "status":
            timeout = aiohttp.ClientTimeout(total=12)
            async with aiohttp.ClientSession(timeout=timeout, headers={"Authorization": f"Bearer {token}"}) as session:
                async with session.get(base + "/api/",) as resp:
                    await event.reply("🏠 Home Assistant: connected" if resp.status == 200 else f"Home Assistant returned HTTP {resp.status}")
            return
        if not entity or "." not in entity:
            await event.reply("Entity ID do, example: `.jarvishome turn_on light.living_room`"); return
        domain = entity.split(".", 1)[0]
        if not re.fullmatch(r"[a-z_]+", domain):
            await event.reply("Invalid entity domain."); return
        await event.reply(f"🏠 Confirm device action: **{action}** on `{entity}`?", buttons=[[Button.inline("✅ Confirm", data=f"ha:{action}:{entity}"), Button.inline("Cancel", data=b"ha:cancel")]])

    @client.on(events.CallbackQuery(pattern=rb"^ha:(turn_on|turn_off):([a-z0-9_]+\.[a-z0-9_]+)$"))
    async def jarvis_home_confirm(event):
        if int(event.sender_id or 0) != owner_id:
            await event.answer("Owner only", alert=True); return
        base = os.getenv("JARVIS_HA_URL", "").strip().rstrip("/")
        token = os.getenv("JARVIS_HA_TOKEN", "").strip()
        if not base or not token:
            await event.answer("Home Assistant configuration missing", alert=True); return
        action = event.pattern_match.group(1).decode(); entity = event.pattern_match.group(2).decode()
        domain = entity.split(".", 1)[0]
        timeout = aiohttp.ClientTimeout(total=20)
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}) as session:
                async with session.post(f"{base}/api/services/{domain}/{action}", json={"entity_id": entity}) as resp:
                    body = await resp.text()
                    if resp.status not in (200, 201): raise RuntimeError(f"Home Assistant HTTP {resp.status}: {body[:200]}")
            await event.edit(f"✅ Home Assistant action completed: `{action} {entity}`")
            await event.answer("Device action completed")
        except Exception as exc:
            await event.answer("Home Assistant action failed", alert=True)
            try: await event.edit("❌ " + str(exc)[:500])
            except Exception: pass

    @client.on(events.CallbackQuery(pattern=rb"^ha:cancel$"))
    async def jarvis_home_cancel(event):
        if int(event.sender_id or 0) != owner_id:
            await event.answer("Owner only", alert=True); return
        await event.answer("Cancelled")
        try: await event.edit("✖ Smart-home action cancelled.")
        except Exception: pass

    log.info("SHAHNAWAZ JARVIS registered on existing Telegram client (owner=%s)", owner_id)
    return True
