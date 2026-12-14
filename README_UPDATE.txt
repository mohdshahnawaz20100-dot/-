SHAHNAWAZ JARVIS UPDATE PATCH
=============================

FILES
-----
1) bot3.py              Replace your existing bot3.py with this file.
2) jarvis_giveaway.py   Add this new file beside bot.py and bot3.py.
3) bot.py               Do NOT replace it for this update.

WHY bot.py is unchanged
-----------------------
The uploaded bot.py already imports and registers bot3.py, and it already
contains this integration inside start_ub():

    from jarvis_giveaway import register_jarvis_giveaway
    register_jarvis_giveaway(ub, OWNER_ID, int(uid))

It also registers Jarvis on the owner userbot. So the new giveaway module
will be discovered by the existing integration without changing bot.py.

NEW COMMANDS
------------

LIVE QUIZ
.jarvisquiz 20 Biology Cell
.jarvisquiz 30 Physics Electric Charge and Field
.jarvisquiz stop
.jarvisquiz start Biology Cell

Use 1-50 for a live quiz. Questions appear one at a time; choose A/B/C/D.
Jarvis gives the answer explanation, keeps the score, and sends a final result.
The existing five-minute repeating quiz remains available with "start".

SCHEDULER
.jarvisTasks
.jarcancel TASK_ID
.jarschedule edit TASK_ID New message text
.jarschedule repeat TASK_ID 30m 5

Natural-language examples:
Jarvis @username ko 2 min 30 sec baad Hello msg karna
Jarvis @username ko 20-12-2026 7:11:00 pe Hello msg karna

Schedule creation and schedule edits/repeats require button confirmation.
Repeat format is interval + total deliveries. Allowed interval: 30 seconds
to 30 days; total deliveries: 2-30.

OWN TELEGRAM GIVEAWAYS
.gwhelp
.gwcreate Prize title
.gwjoin GIVEAWAY_ID
.gwparticipants GIVEAWAY_ID
.gwdraw GIVEAWAY_ID
.gwclose GIVEAWAY_ID

Participants join by sending .gwjoin GIVEAWAY_ID in the same chat.
Duplicate entries by the same Telegram ID are ignored. The owner can draw
one random winner from the recorded unique entries.

OTHER TELEGRAM GIVEAWAYS
.gwtrack https://t.me/channel/123
.gwtracks
.gwuntrack TRACK_ID

Telegram's native giveaway participation/Join action must be completed
manually by the account owner. This helper saves and lists links; it does
not mass-join channels, create fake entries, or auto-spam.

DEPENDENCIES
------------
Keep your existing requirements.txt. Ensure it includes the packages your
project already uses, especially telethon and aiohttp. For Jarvis voice output,
also include:
    gTTS>=2.5.0

If you use PDF/DOCX reading, keep pypdf and python-docx installed too.

DEPLOY
------
1. Replace bot3.py.
2. Add jarvis_giveaway.py in the same folder as bot.py.
3. Keep bot.py and the rest of your project unchanged.
4. Commit/push to GitHub and redeploy Render.
5. Check Render logs after deployment.

TEST LIMITATION
---------------
Python syntax parsing passed for all three source files. This environment
does not have Telethon installed, so the Telegram runtime could not be started
or tested here. Test on Render with your own account and a private test group
first. Do not upload .env, API keys, BOT_TOKEN, or SESSION_STRING.
