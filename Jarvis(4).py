"""SHAHNAWAZ JARVIS command pack. Requires Telethon; Groq is optional via GROQ_API_KEY."""
import os, re, json, asyncio, sqlite3, time, shutil, tempfile
from pathlib import Path
from telethon import events
import aiohttp

DATA_DIR = Path(os.getenv('DATA_DIR', './clonex_data'))
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATE_DB = DATA_DIR / 'jarvis_state.sqlite3'


def _db():
    con = sqlite3.connect(STATE_DB)
    con.execute('CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL)')
    return con

def _get(k, default=None):
    with _db() as c:
        row = c.execute('SELECT v FROM kv WHERE k=?', (k,)).fetchone()
    if not row: return default
    try: return json.loads(row[0])
    except Exception: return default

def _set(k, v):
    with _db() as c: c.execute('INSERT OR REPLACE INTO kv(k,v) VALUES(?,?)', (k, json.dumps(v, ensure_ascii=False)))


def register_jarvis(client, owner_id, auto_reply=True, bot_mode=False):
    if getattr(client, '_shahnawaz_jarvis_registered', False): return
    client._shahnawaz_jarvis_registered = True
    owner_id = int(owner_id or 0)
    key = os.getenv('GROQ_API_KEY', '')
    model = os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b')
    enabled = True
    def allowed(e): return e.sender_id == owner_id if bot_mode else bool(e.out)
    async def groq(messages, json_mode=False):
        if not key: raise RuntimeError('GROQ_API_KEY missing in Render Environment')
        payload = {'model': model, 'messages': messages, 'temperature': 0.5}
        if json_mode: payload['response_format'] = {'type':'json_object'}
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=75)) as s:
            async with s.post('https://api.groq.com/openai/v1/chat/completions', headers={'Authorization':'Bearer '+key}, json=payload) as r:
                if r.status != 200: raise RuntimeError('Groq HTTP '+str(r.status)+': '+(await r.text())[:180])
                d = await r.json()
        return d['choices'][0]['message']['content'].strip()
    panel = ('⚡ SHAHNAWAZ BOT — MAIN CONTROL PANEL\n━━━━━━━━━━━━━━━━━━━━\n'
             '🧠 Jarvis <question> | Jarvis chup ho jao\n'
             '📚 /Jarbook (reply to PDF) · /Jarquiz 20 Biology Cell\n'
             '🧪 /Jarphysics · /Jarchemistry · /Jarbiology · /Jarpyq\n'
             '📈 /Jarwrong · /Jarprogress · /Jarfullbook\n'
             '⚙️ /Jarstatus · /Jarsettings · /Jarmemory · /Jarsecurity\n'
             '🗂 /Jarbackup · /Jaranalytics · /Jarvault · /Jarvision\n'
             '✏️ /Jaredit <text> · /Jardelete (reply to your message)\n'
             '🎨 /Advance · /Advhelp · /Advstatus')
    async def run_quiz(e, args, label='NEET practice'):
        m = re.fullmatch(r'(\d+)\s+(.+)', args.strip())
        if not m: return await e.reply('Usage: /Jarquiz 20 Biology Cell')
        count = int(m.group(1)); topic = m.group(2).strip()
        if not 1 <= count <= 30: return await e.reply('Question count 1–30 rakho.')
        try:
            raw = await groq([
                {'role':'system','content':'Create accurate original NEET-level English MCQs. Return JSON only: {"questions":[{"question":"...","options":["...","...","...","..."],"answer":"A","explanation":"..."}]}. Exactly four options; answer A/B/C/D.'},
                {'role':'user','content':f'Create {count} {label} questions on {topic}. Do not claim these are verbatim past-year questions.'}
            ], True)
            qs = json.loads(raw).get('questions', [])[:count]
            if not qs: return await e.reply('AI ne valid questions return nahi kiye. Topic ko thoda specific karo.')
            for i,q in enumerate(qs,1):
                opts=q.get('options',[]); ans=str(q.get('answer','')).upper()
                if len(opts)!=4 or ans not in 'ABCD': continue
                body=f'📚 {label} · Q{i}/{len(qs)}\n{q.get("question","")}\n'+'\n'.join(f'{x}. {v}' for x,v in zip('ABCD',opts))
                await client.send_message(e.chat_id, body[:3900], parse_mode=None)
                await asyncio.sleep(60)
                await client.send_message(e.chat_id, f'✅ Answer: {ans}\n{q.get("explanation","")}'[:3900], parse_mode=None)
        except Exception as ex: await e.reply('Quiz error: '+str(ex)[:220])
    @client.on(events.NewMessage(pattern=r'(?i)^/(?:shahnawaz|panel|help|advance|advhelp|advstatus|jarstatus|jarsettings|jarmemory|jarsecurity|jarbackup|jaranalytics|jarvault|jarprogress|jarwrong|jarphysics|jarchemistry|jarbiology|jarpyq|jarquiz|jarbook|jarfullbook|jarvision|jaredit|jardelete)(?:@\w+)?(?:\s|$)'))
    async def commands(e):
        if not allowed(e): return
        text=(e.raw_text or '').strip(); cmd,_,args=text.partition(' '); cmd=cmd.split('@')[0].lower()
        if cmd in ('/shahnawaz','/panel','/help'): return await e.reply(panel, parse_mode=None)
        if cmd in ('/advance','/advhelp'): return await e.reply('Use .advhelp for text effects: .bigtext, .smalltext, .boldtext, .italictext, .undertext, .striketext, .fancy, .boxtext, .reverse, .animate, .wave.', parse_mode=None)
        if cmd == '/advstatus': return await e.reply('Advanced text commands are registered separately by advance.py.', parse_mode=None)
        if cmd == '/jarstatus': return await e.reply(f'⚡ SHAHNAWAZ JARVIS\nGroq: {"configured" if key else "missing"}\nModel: {model}\nMode: {"BOT 🤖" if bot_mode else "USERBOT"}\nAI enabled: {enabled}', parse_mode=None)
        if cmd == '/jarsettings': return await e.reply('Jarvis settings\nProvider: Groq\nQuiz language: English\nQuiz interval: 60 seconds/question\nQuestion count: 1–30\nStorage: SQLite\nDelivery: current chat (this command session).', parse_mode=None)
        if cmd == '/jarmemory': return await e.reply('Jarvis local memory is enabled for saved progress and wrong-question notes. Use /Jarprogress to view saved progress.', parse_mode=None)
        if cmd == '/jarsecurity': return await e.reply('Security status\nOwner-only controls: enabled\nBot mode: owner ID check\nUserbot mode: outgoing commands only\nAutomatic destructive actions: disabled.', parse_mode=None)
        if cmd == '/jarbackup':
            dest=DATA_DIR/'jarvis_backup.sqlite3'
            try:
                if STATE_DB.exists(): shutil.copy2(STATE_DB,dest)
                else: _db().close(); shutil.copy2(STATE_DB,dest)
                return await client.send_file(e.chat_id,str(dest),caption='SHAHNAWAZ JARVIS local-state backup')
            except Exception as ex: return await e.reply('Backup error: '+str(ex)[:150])
        if cmd == '/jaranalytics': return await e.reply('Jarvis analytics\nSaved progress entries: '+str(len(_get('progress',{})))+'\nWrong-question notes: '+str(len(_get('wrong',[]))), parse_mode=None)
        if cmd == '/jarvault': return await e.reply('Vault status: local SQLite state only. Sensitive passwords/session strings are not stored by this command.', parse_mode=None)
        if cmd in ('/jarprogress','/jarwrong'):
            if cmd == '/jarwrong':
                if not args.strip(): return await e.reply('Usage: /Jarwrong <question or topic>')
                items=_get('wrong',[]); items.append({'note':args.strip()[:500],'time':int(time.time())}); _set('wrong',items[-200:])
                return await e.reply('✅ Wrong-question note saved.')
            p=_get('progress',{})
            if args.strip(): return await e.reply(await _save_progress(args), parse_mode=None)
            return await e.reply('📈 Saved study progress\n'+('\n'.join(f'• {k}: {v}' for k,v in p.items()) if p else 'No progress saved yet. Use /Jarprogress <topic> <status>.'), parse_mode=None)
        if cmd in ('/jarphysics','/jarchemistry','/jarbiology','/jarpyq','/jarquiz'):
            topic=args.strip() or {'/jarphysics':'Physics','/jarchemistry':'Chemistry','/jarbiology':'Biology','/jarpyq':'NEET Physics Chemistry Biology','/jarquiz':'NEET'}[cmd]
            return await run_quiz(e, ('10 '+topic) if not re.match(r'^\d+\s',topic) else topic, 'PYQ-style practice' if cmd=='/jarpyq' else 'NEET practice')
        if cmd in ('/jarbook','/jarfullbook'):
            reply=await e.get_reply_message() if e.is_reply else None
            if not reply or not reply.document: return await e.reply('Book/PDF ko reply karke /Jarbook ya /Jarfullbook likho.')
            if reply.file.size and reply.file.size>20*1024*1024: return await e.reply('File limit: 20 MB.')
            try:
                with tempfile.TemporaryDirectory() as td:
                    path=await reply.download_media(file=str(Path(td)/'book'))
                    ext=(reply.file.ext or '').lower()
                    if ext=='.pdf':
                        from pypdf import PdfReader
                        content='\n'.join(p.extract_text() or '' for p in PdfReader(path).pages)
                    elif ext=='.txt': content=Path(path).read_text(encoding='utf-8',errors='replace')
                    elif ext=='.docx':
                        from docx import Document
                        content='\n'.join(p.text for p in Document(path).paragraphs)
                    else: return await e.reply('Supported files: PDF, TXT, DOCX.')
                if not content.strip(): return await e.reply('Readable text nahi mila; scanned PDF OCR supported nahi hai.')
                _set('last_book',content[:150000])
                return await e.reply('📚 Book text loaded for this running instance. Characters: '+str(len(content))+'\nAb /Jarquiz 20 Biology Cell use karo. Full-book quiz generation abhi automatic nahi hai.',parse_mode=None)
            except Exception as ex: return await e.reply('Book read error: '+type(ex).__name__)
        if cmd == '/jarvision':
            reply=await e.get_reply_message() if e.is_reply else None
            return await e.reply('Image reply detected.' if reply and reply.photo else 'Photo ko reply karke /Jarvision likho. Vision analysis provider abhi configured nahi hai.')
        if cmd == '/jardelete':
            reply=await e.get_reply_message() if e.is_reply else None
            if not reply: return await e.reply('Delete karne ke liye apne message ko reply karke /Jardelete likho.')
            if reply.sender_id != (await client.get_me()).id: return await e.reply('Sirf apne bheje hue message ko delete kar sakta hoon.')
            await reply.delete(); return
        if cmd == '/jaredit':
            reply=await e.get_reply_message() if e.is_reply else None
            if not reply or not args.strip(): return await e.reply('Usage: kisi apne message ko reply karke /Jaredit <new text>')
            if reply.sender_id != (await client.get_me()).id: return await e.reply('Sirf apne bheje hue message ko edit kar sakta hoon.')
            await reply.edit(args[:3900],parse_mode=None); return
    async def _save_progress(args):
        parts=args.strip().split(None,1)
        if len(parts)<2: return 'Usage: /Jarprogress <topic> <status>'
        p=_get('progress',{}); p[parts[0]]=parts[1]; _set('progress',p)
        return '✅ Progress saved: '+parts[0]+' — '+parts[1]
    @client.on(events.NewMessage(pattern=r'(?i)^jarvis(?:\s|$)'))
    async def chat(e):
        nonlocal enabled
        if not allowed(e): return
        prompt=(e.raw_text or '')[6:].strip()
        if prompt.lower() in ('chup ho jao','stop'):
            enabled=False; return await e.reply('🛑 Jarvis paused.')
        if prompt.lower() in ('yahan baat karo','start','resume'):
            enabled=True; return await e.reply('⚡ Jarvis active. “Jarvis <question>” likho.')
        if not enabled or not prompt: return
        try:
            ans=await groq([{'role':'system','content':'You are SHAHNAWAZ JARVIS. Reply naturally in Hinglish unless English is requested. For study questions be clear and accurate.'},{'role':'user','content':prompt}])
            await client.send_message(e.chat_id,ans[:3900],reply_to=e.id,parse_mode=None)
        except Exception as ex: await e.reply('⚠️ AI unavailable: '+str(ex)[:180])
