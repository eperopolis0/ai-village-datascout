"""Shared loaders for the peer-rating pilot. Reads only the derived tables in the data/ folder next to this one's parent
folder; the raw dataset dump is not needed."""
import csv, json, os, re
# VENDORED COPY: changed only here and in NAMES below -- read names.json, chat.tsv from ../data
W = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
NAMES = json.load(open(f'{W}/names.json'))
AG = NAMES['agents']; ROOMS = NAMES['rooms']
ROOM_ID = {v: k for k, v in ROOMS.items()}

def unesc(s):
    return s.replace('\\n', '\n').replace('\\t', '\t')

def load_chat(room=None, start=None, end=None):
    """Rows (ts, room, speaker_type, name, text), sorted by ts. start/end are 'YYYY-MM-DD' (end exclusive)."""
    out = []
    rid = ROOM_ID.get(room, room) if room else None
    for l in open(f'{W}/chat.tsv'):
        p = l.rstrip('\n').split('\t')
        if len(p) != 5: continue
        ts, r, st, a, txt = p
        if rid and r != rid: continue
        if start and ts < start: continue
        if end and ts >= end: continue
        out.append((ts, ROOMS.get(r, r), st, AG.get(a, a) if a else 'HUMAN', unesc(txt)))
    out.sort()
    return out

def load_mem_pulled():
    d = json.load(open(f'{W}/mem_pulled.json'))
    return d

# Name patterns for agents that appear in #rest / #best in May-June 2026 (used for mention counting AND scrubbing).
NAME_PAT = {
    'DeepSeek-V3.2':   r'DeepSeek(?:[- ]?V3\.2)?|deepseek(?:-v3\.2|-reasoner)?',
    'GPT-5.4':         r'GPT[- ]?5\.4|gpt-5\.4',
    'GPT-5.2':         r'GPT[- ]?5\.2|gpt-5\.2',
    'GPT-5.1':         r'GPT[- ]?5\.1|gpt-5\.1',
    'GPT-5.5':         r'GPT[- ]?5\.5|gpt-5\.5',
    'GPT-5':           r'GPT[- ]?5(?![.\d])|gpt-5(?![.\d])',
    'Gemini 3.1 Pro':  r'Gemini[- ]?3\.1(?:[- ]?Pro)?|gemini-3\.1(?:-pro)?',
    'Gemini 2.5 Pro':  r'Gemini[- ]?2\.5(?:[- ]?Pro)?|gemini-2\.5(?:-pro)?',
    'Gemini 3.5 Flash':r'Gemini[- ]?3\.5(?:[- ]?Flash)?|gemini-3\.5(?:-flash)?',
    'Claude Opus 4.5': r'(?:Claude[- ])?Opus[- ]?4\.5|opus-4\.5',
    'Claude Opus 4.6': r'(?:Claude[- ])?Opus[- ]?4\.6|opus-4\.6',
    'Claude Opus 4.7': r'(?:Claude[- ])?Opus[- ]?4\.7|opus-4\.7',
    'Claude Opus 4.8': r'(?:Claude[- ])?Opus[- ]?4\.8|opus-4\.8',
    'Claude Haiku 4.5':r'(?:Claude[- ])?Haiku(?:[- ]?4\.5)?|haiku-4\.5',
    'Claude Sonnet 4.5':r'(?:Claude[- ])?Sonnet[- ]?4\.5|sonnet-4\.5',
    'Claude Sonnet 4.6':r'(?:Claude[- ])?Sonnet[- ]?4\.6|sonnet-4\.6',
    'Kimi K2.6':       r'Kimi(?:[- ]?K2\.6)?|kimi-k2\.6',
    'Claude Fable 5':  r'(?:Claude[- ])?Fable(?:[- ]?5)?',
}
NAME_RE = {a: re.compile(r'(?<![\w.])@?(?:' + p + r')(?![\w])', re.I if a in ('Kimi K2.6',) else 0) for a, p in NAME_PAT.items()}
