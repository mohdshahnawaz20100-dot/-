# -*- coding: utf-8 -*-
"""Unified five-button command center for the SHAHNAWAZ Telegram bot/userbot."""
import re
from telethon import events, Button

PAGES = {
"ai":[
"🤖 **AI CENTER — CHAT & WRITING**\n`.ai <question>` — AI se sawaal\n`.coding <problem>` — coding help\n`.translate <text>` — translation\n`.explain <topic>` — explanation\n`.summary <text>` / `.summarize <text>` — summary\n`.grammar <text>` — grammar\n`.write <request>` — writing\n`.quiz <topic>` — mini quiz\n`.math <question>` — maths\n`.shayari <topic>` — shayari\n`/ask <question>` — AI answer\n`/solve <problem>` — step-by-step solve\n`/research <topic>` — research",
"🧠 **AI CENTER — SETTINGS & UTILITIES**\n`.aistatus` — provider status\n`.aiset auto` — automatic provider mode\n`.aiset manual groq` — Groq select\n`.aihelp` — AI help\n`.selfcheck` — module self-check\n`.uptime` — uptime\n`.resource` — host resource snapshot\n`.mission <task>` — save mission\n`.missions` — pending missions\n`.missiondone <ID>` — complete mission\n`.dailyreport` — mission report\n`.autobackup` — module backup"],
"jarvis":[
"⚙️ **JARVIS — CHAT, FILES & MEMORY**\n`.jarvis <message>` — JARVIS chat\n`.jarvisfiles <instruction>` — replied file analysis\n`.jarvisvoice` — voice transcription\n`.jarvisresearch <topic>` — research\n`.jarvisquiz <topic>` — NEET/JEE practice\n`.jarmemory show` — recent memory\n`.jarmemory clear` — clear chat memory\n`.jarvisstatus` — JARVIS status\n`.jarvishelp` — JARVIS help\n`.jarvispanel` — dashboard",
"🎙 **JARVIS — VOICE & SCHEDULER**\n`.jarvisvoice` — replied voice note transcription\n`Jarvis, <question>` — direct chat\n`Jarvis @username ko 2 min baad DM karna: Hello`\n`Jarvis @username ko 7:11:00 PM pe Hello msg karna`\n`.jarvisTasks` — scheduled tasks\n`.jarcancel <ID>` — cancel task\nScheduled messages require confirmation."],
"group":[
"👥 **GROUP CONTROL — JARVIS & GC**\n`Jarvis yahan baat karo` — enable current group (owner)\n`Jarvis yahan chup ho jao` — disable current group (owner)\n`Jarvis yahan status` — group status\nEnabled group members start messages with `Jarvis`.\n`.jarvisgroup allow` — authorize group\n`.jarvisgroup remove` — remove group\n`.jarvisgroup list` — authorized groups\n`/gcreport` — activity report\n`/gcsummary` — group summary\n`/gcmentions` — owner mentions",
"💬 **DM, AUTO-REPLY & SCHEDULE**\n`.aireply on|off` — AI auto-reply\n`.aireply approve|remove|list|status` — allow-list\n`.autoreply on|off` — auto-reply switch\n`.autoreply set <text>` — custom reply\n`.autoreply reset|approve|remove|list`\n`.autoreact on|off` — DM reactions\n`.autoreactg on|off` — group reactions\n`.pmguard on|off|status` — PM guard\n`.schedule` / `.schedulech` — schedule message\n`.schedules` — list schedules\n`.cancelschedule` — cancel schedule",
"🛡 **GROUP MODERATION & ACCESS**\n`.admins` — group admins\n`.addadmin` / `.deladmin` — admin controls\n`.mute` / `.unmute` / `.gmute` / `.gunmute`\n`.lock` / `.unlock` — group lock\n`.ban` / `.unban` — moderation\n`.purge` — replied-message cleanup\n`.approve` / `.disapprove` / `.approvelist`\n`.blacklist` / `.removeblacklist`\nOwner-only controls require owner permission."],
"quiz":[
"🎯 **QUIZ CENTER — GROUP QUIZ**\n`/quizstart neet` — NEET practice\n`/quizstart jee` — JEE practice\n`/quizstart both` — mixed practice\n`/jarvlive 20 30s` — timer example\n`/quizstop` — stop quiz\n`/quizstatus` — quiz status\n`/quizscore` — leaderboard\n`/pyq` — paper archive\nA/B/C/D answer buttons se response do.",
"📚 **QUIZ CENTER — JARVIS STUDY**\n`.jarvisquiz <topic>` — JARVIS practice quiz\nPDF/TXT/DOCX par reply karke `.jarvisfiles` se analyse karao.\nActual PYQ aur generated practice questions alag hain."],
"security":[
"🛡 **BOT ACCESS & OWNER CONTROLS**\n`/start` — start bot\n`/login` — userbot login\n`/logout` — logout\n`/status` — login status\n`/pending` — approval requests\n`/approve <ID>` — approve user\n`/unapprove <ID>` — revoke access\n`/users` — user list\n`/live` — live sessions\n`/remove <ID>` — remove user\n`/broadcast <message>` — broadcast\n`/delbroadcast` — delete broadcast",
"📊 **BOT ACCESS — REPORTS & SECURITY**\n`/stats` — bot stats\n`/block <ID>` / `/unblock <ID>`\n`/blocked` — blocked list\n`/cmdstats` — command stats\n`/userstats <ID>` — user stats\n`/cmdusage <cmd>` — usage\n`/blockcmd <ID> <cmd>` / `/unblockcmd <ID> <cmd>`\n`/blockedcmds <ID>`\n`/cmdcleanup` / `/clearsessions`\n`/resetusers` / `/resetall`",
"🧰 **USERBOT, MEDIA & OTHER MODULES**\n`.help` / `.alive` — help & online\n`.profile` / `.id` / `.info` — profile\n`.clone` / `.reclone` / `.ghost` — profile tools\n`.save` / `.savemsg` / `.saveaudio` — save tools\n`.play` / `.sticker` / `.toimg` / `.blur`\n`.img2pdf` / `.t2i` — media tools\n`.weather` / `.forecast` / `.aqi` / `.news`\n`.azan` — prayer time\n`.animate` / `.spinner` / `.banner` / `.text`\n**ISLAMIC:** `.islamic`, `.quran`, `.hadith`, `.dua`, `.iqbal`, `.video`, `.voice`\n**GIVEAWAY (userbot):** `.gw`, `.gwall`, `.gwallow`, `.gwban`, `.gwcancel`, `.gwcomment`, `.gwlogs`, `.gwschedule`, `.gwschedules`, `.gwstatus`, `.gwusers`\n**JARVIS ULTRA:** `/ultra`, `/watch`, `/ask`, `/solve`, `/research`, `/ytsearch`, `/ytinfo`, `/yttranscript`, `/ytsummary`, `/ytnotes`, `/ytquiz`, `/short`, `/expand`, `/linkinfo`, `/botinfo`, `/pdf`, `/pdfnotes`"],
}
HOME = "⚡ **SHAHNAWAZ BOT — MAIN CONTROL PANEL**\n\nNeeche exactly 5 categories mein se ek select karo. Har category ke commands pages mein hain."
def home_buttons():
    return [
        [Button.inline("🤖 AI CENTER", b"sp:ai:0"), Button.inline("⚙️ JARVIS", b"sp:jarvis:0")],
        [Button.inline("👥 GROUP & DM", b"sp:group:0"), Button.inline("🎯 QUIZ CENTER", b"sp:quiz:0")],
        [Button.inline("🛡 BOT & SECURITY", b"sp:security:0")]
    ]
def page_buttons(cat, page):
    nav=[]
    if page: nav.append(Button.inline("⬅️ Previous", f"sp:{cat}:{page-1}".encode()))
    if page < len(PAGES[cat])-1: nav.append(Button.inline("Next ➡️", f"sp:{cat}:{page+1}".encode()))
    rows=[nav] if nav else []
    rows.append([Button.inline("🏠 Main Menu", b"sp:home")])
    return rows
def register_command_panel(client, owner_id=0, is_userbot=False):
    pattern = r"(?i)^[/\.](?:Shahnawaz|Panel|commands|cmds)(?:@\w+)?$" if is_userbot else r"(?i)^/(?:Shahnawaz|Panel|commands|cmds)(?:@\w+)?$"
    @client.on(events.NewMessage(pattern=pattern))
    async def panel_open(event):
        if is_userbot and owner_id and int(event.sender_id or 0) != int(owner_id): return
        await event.reply(HOME, buttons=home_buttons())
    @client.on(events.CallbackQuery(data=re.compile(rb"^sp:(home|ai|jarvis|group|quiz|security)(?::(\d+))?$")))
    async def panel_callback(event):
        parts=event.data.decode().split(":")
        action=parts[1]
        page=int(parts[2]) if len(parts)>2 else 0
        if action=="home":
            await event.edit(HOME, buttons=home_buttons()); return
        page=max(0,min(page,len(PAGES[action])-1))
        body=f"{PAGES[action][page]}\n\nPage {page+1}/{len(PAGES[action])}"
        await event.edit(body, buttons=page_buttons(action,page))
