"""SHAHNAWAZ advanced text commands for Telethon."""
import re
from telethon import events

_SMALL = str.maketrans('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',
                       'ᴀʙᴄᴅᴇғɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')
_FANCY = str.maketrans('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ',
                       '𝓪𝓫𝓬𝓭𝓮𝓯𝓰𝓱𝓲𝓳𝓴𝓵𝓶𝓷𝓸𝓹𝓺𝓻𝓼𝓽𝓾𝓿𝔀𝔁𝔂𝔃𝓐𝓑𝓒𝓓𝓔𝓕𝓖𝓗𝓘𝓙𝓚𝓛𝓜𝓝𝓞𝓟𝓠𝓡𝓢𝓣𝓤𝓥𝓦𝓧𝓨𝓩')

def register_advance(client, owner_id=0, mode='bot'):
    if getattr(client, '_shahnawaz_advance_registered', False):
        return
    client._shahnawaz_advance_registered = True
    owner_id = int(owner_id or 0)
    def allowed(e):
        return (e.sender_id == owner_id) if mode == 'bot' else bool(e.out)
    help_text = ('⚡ ADVANCED TEXT COMMANDS\n'
                 '.bigtext <text> · .smalltext <text> · .boldtext <text>\n'
                 '.italictext <text> · .undertext <text> · .striketext <text>\n'
                 '.fancy <text> · .boxtext <text> · .reverse <text>\n'
                 '.big <text> · .animate <text> · .wave <text>')
    @client.on(events.NewMessage(pattern=r'(?i)^\.(?:advhelp|advance)(?:\s|$)'))
    async def adv_help(e):
        if allowed(e): await e.reply(help_text, parse_mode=None)
    @client.on(events.NewMessage(pattern=r'(?i)^\.advstatus$'))
    async def adv_status(e):
        if allowed(e): await e.reply('✅ Advanced text pack loaded\nMode: '+str(mode), parse_mode=None)
    @client.on(events.NewMessage(pattern=r'(?is)^\.(bigtext|smalltext|boldtext|italictext|undertext|striketext|fancy|boxtext|reverse|big)(?:\s+(.+))$'))
    async def transform(e):
        if not allowed(e): return
        cmd, value = e.pattern_match.group(1).lower(), e.pattern_match.group(2).strip()
        if cmd == 'smalltext': out = value.translate(_SMALL)
        elif cmd in ('fancy',): out = value.translate(_FANCY)
        elif cmd == 'reverse': out = value[::-1]
        elif cmd == 'boxtext': out = '╔' + '═' * min(max(len(value), 4), 50) + '╗\n║ ' + value[:500] + ' ║\n╚' + '═' * min(max(len(value), 4), 50) + '╝'
        elif cmd == 'boldtext': out = '**' + value + '**'
        elif cmd == 'italictext': out = '__' + value + '__'
        elif cmd == 'undertext': out = ''.join(ch + '\u0332' for ch in value)
        elif cmd == 'striketext': out = ''.join(ch + '\u0336' for ch in value)
        elif cmd == 'big': out = '✨ ' + value.upper() + ' ✨'
        else: out = value.upper()
        await e.reply(out[:3900], parse_mode=None)
    @client.on(events.NewMessage(pattern=r'(?is)^\.(animate|wave)(?:\s+(.+))$'))
    async def animated_text(e):
        if not allowed(e): return
        cmd, value = e.pattern_match.group(1).lower(), e.pattern_match.group(2).strip()[:250]
        msg = await e.reply('✨')
        if cmd == 'wave':
            frames = ['~'.join(value), ' '.join(value), '  '.join(value)]
        else:
            frames = ['✦ '+value+' ✦', '⚡ '+value+' ⚡', '✧ '+value+' ✧']
        for frame in frames:
            await msg.edit(frame, parse_mode=None)

    @client.on(events.NewMessage(pattern=r'(?is)^\.(hi|gm)(?:\s+(.+))?$'))
    async def greeting(e):
        if not allowed(e): return
        cmd=e.pattern_match.group(1).lower(); value=e.pattern_match.group(2) or ('Hello' if cmd=='hi' else 'Good Morning')
        msg=await e.reply('✨')
        for frame in ('✦','⚡','✧'):
            await msg.edit(f'{frame} {value[:300]} {frame}',parse_mode=None)
