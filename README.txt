SHAHNAWAZ JARVIS - UPDATED COMMAND PACK

Files:
- bot.py: existing Telegram bot/userbot project with Jarvis and advanced-text registration.
- Jarvis.py: Jarvis AI, NEET practice, book text extraction, progress and utility commands.
- advance.py: advanced text effects and greeting animations.
- requirements.txt: required Python packages.

Render:
Start command: python3 bot.py
Required environment variables: API_ID, API_HASH, BOT_TOKEN, OWNER_ID, SESSION_STRING (if your existing userbot login uses it), GROQ_API_KEY.
Optional: GROQ_MODEL (default openai/gpt-oss-120b), DATA_DIR.

Commands:
/Panel /Shahnawaz /Help /Jarstatus /Jarsettings /Jarmemory /Jarsecurity
/Jarbook /Jarfullbook (reply to PDF/TXT/DOCX; 20 MB cap)
/Jarquiz 20 Biology Cell
/Jarphysics [topic] /Jarchemistry [topic] /Jarbiology [topic] /Jarpyq [topic]
/Jarwrong <question or topic>
/Jarprogress <topic> <status>   (without arguments: show progress)
/Jarbackup /Jaranalytics /Jarvault /Jarvision
/Jaredit <new text> (reply to a message sent by this account)
/Jardelete (reply to a message sent by this account)
/Advance /Advhelp /Advstatus
.bigtext .smalltext .boldtext .italictext .undertext .striketext .fancy .boxtext .reverse .big .animate .wave .hi .gm

Notes:
- Quiz questions are AI-generated NEET-style practice, not verified verbatim PYQs.
- Quiz delivery is in the chat where the command is run, one question per minute.
- Book extraction saves text in local SQLite, but automatic full-book question extraction and image OCR are not implemented.
- /Jarvision currently detects a replied photo but does not perform visual analysis.
- Verify all commands in a private test chat before deploying to groups.
- Keep API keys and Telegram session strings private; never paste them into chat.
