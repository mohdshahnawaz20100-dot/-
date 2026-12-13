SHAHNAWAZ JARVIS ADD-ON — EXISTING TELETHON BOT

FILES
- bot3.py: add-on module. Keep it in the same folder as bot.py.
- requirements_jarvis_addon.txt: add python-docx to your existing requirements.txt if missing.

INTEGRATION
Your latest bot.py copy already contains:
    from bot3 import register_jarvis
    register_jarvis(bot, OWNER_ID, auto_reply=True)
and registers it on userbot clients too. Do not add duplicate registrations.

ENVIRONMENT
Required for AI:
    GROQ_API_KEY=your_groq_api_key
Optional:
    GROQ_MODEL=llama-3.3-70b-versatile
    GROQ_STT_MODEL=whisper-large-v3-turbo
    JARVIS_DATA_DIR=./clonex_data
    JARVIS_MAX_FILE_MB=20

Optional Smart Home (Home Assistant):
    JARVIS_HA_URL=https://your-home-assistant-host
    JARVIS_HA_TOKEN=your_long_lived_access_token
Keep tokens private; never paste them into chats or commit them to GitHub.

COMMANDS
.jarvis <question>                 AI chat
.jarvisfiles <instruction>         Reply to PDF/TXT/MD/DOCX/code file and analyze it
.jarvisvoice                       Reply to voice/audio and transcribe + answer
.jarvisresearch <topic>            Web search and AI summary (DuckDuckGo HTML results)
.jarvisquiz <topic>                Five NEET/JEE practice MCQs
.jarvispanel                       Dashboard
.jarvisstatus                      Status
.jarvissettings                    Show settings
.jarvissettings language hinglish|auto|english
.jarvishelp                        Help
.jarmemory show|clear              Memory for current chat
.jarvisgroup allow|remove|list     Owner-controlled group allowlist
.jarvisTasks                       List pending/failed scheduled tasks
.jarcancel TASK_ID                 Cancel pending/confirmed task
.jarvishome status                 Check Home Assistant connection
.jarvishome turn_on light.entity   Ask for confirmation, then control device
.jarvishome turn_off light.entity  Ask for confirmation, then control device

NATURAL SCHEDULING
In a group, reply to a person's message:
    Jarvis, is bande ko 2 min baad msg karna: Hello!
For a username:
    Jarvis, @username ko 30 seconds baad DM karna: Hi!
For your own reminder / Saved Messages:
    Jarvis, mujhe 3 hours baad yaad dilana: Study time
For a group message, after authorizing that group with .jarvisgroup allow:
    Jarvis, is group mein 2 hours baad message bhejna: Reminder
Supported relative units: seconds, minutes, hours, days (also common short forms).
Every scheduled send requires pressing Confirm schedule. Messages are sent by the existing Telethon client; Telegram may reject DMs where the account cannot message the recipient.

IMPORTANT LIMITATIONS
- The module is syntax-checked, not live-tested against your Telegram account or Render deployment.
- Existing bot.py imports other modules; keep all your current companion modules in the repo.
- Web research uses DuckDuckGo HTML search and may fail if the provider blocks automated requests. It returns search links/snippets, not guaranteed full-page fact checking.
- Quiz questions are AI-generated practice material; verify answers against trusted NEET/JEE books/NCERT.
- PDF support extracts selectable text; scanned/image-only PDFs need OCR and are not supported here.
- Smart Home requires a working Home Assistant URL/token and compatible entity IDs.
- Recurring schedules (e.g. every day/week) and arbitrary unattended automation are not included; scheduled messages are one-time and confirmation-gated.
- No mass messaging, scraping private chats, or unauthorized group actions are implemented.
