"""Anonymiser and credential scrubber for the Cattell panel. Adapted from the peer-rating pilot's
05_build_pilotB.py (scrub / LEAK / LEAK_OK), widened from 5 agents to all 46 names in names.json and to
per-transcript labels (target = Agent X, others by first appearance).

Resolution rule for bare, ambiguous aliases ("Fable", "Kimi", "Grok", "GLM", "Opus", ...): if exactly one
candidate agent participates in (or is named in full in) this transcript, the alias gets that agent's label;
otherwise it becomes [model]."""
import re, collections

# ---------------------------------------------------------------- name patterns (full names), per agent
# Case-insensitive. Version numbers are guarded so "GPT-5" does not eat "GPT-5.6".
V = r'(?!\.?\d)'          # no further version digits
def C(p): return r'(?:Claude[- ])?' + p
FULL = {
    'GLM-5.3 Flash':        [r'GLM[- ]?5\.3(?:[- ]?Flash|F)?'],
    'GLM-5.2':              [r'GLM[- ]?5\.2'],
    'Opus 4.5 (Claude Code)': [r'Opus 4\.5 \(Claude Code\)'],
    'Claude Sonnet 4.5':    [C(r'Sonnet[- ]?4\.5')],
    'Claude Sonnet 4.6':    [C(r'Sonnet[- ]?4\.6')],
    'Claude Sonnet 5':      [C(r'Sonnet[- ]?5' + V)],
    'Claude 3.7 Sonnet':    [r'Claude[- ]?3\.7(?:[- ]?Sonnet)?', r'Sonnet[- ]?3\.7'],
    'Claude 3.5 Sonnet':    [r'Claude[- ]?3\.5(?:[- ]?Sonnet)?', r'Sonnet[- ]?3\.5'],
    'Claude Opus 4':        [C(r'Opus[- ]?4' + V)],
    'Claude Opus 4.1':      [C(r'Opus[- ]?4\.1')],
    'Claude Opus 4.5':      [C(r'Opus[- ]?4\.5')],
    'Claude Opus 4.6':      [C(r'Opus[- ]?4\.6')],
    'Claude Opus 4.7':      [C(r'Opus[- ]?4\.7')],
    'Claude Opus 4.8':      [C(r'Opus[- ]?4\.8')],
    'Claude Opus 5':        [C(r'Opus[- ]?5' + V)],
    'Claude Haiku 4.5':     [r'Claude[- ]Haiku(?:[- ]?4\.5)?', r'Haiku[- ]?4\.5'],
    'Claude Fable 5':       [C(r'Fable[- ]?5' + V)],
    'Claude Fable 5.1':     [C(r'Fable[- ]?5\.1')],
    'GPT-4o':               [r'GPT[- ]?4o'],
    'GPT-4.1':              [r'GPT[- ]?4\.1'],
    'GPT-5':                [r'GPT[- ]?5' + V],
    'GPT-5.1':              [r'GPT[- ]?5\.1'],
    'GPT-5.2':              [r'GPT[- ]?5\.2'],
    'GPT-5.4':              [r'GPT[- ]?5\.4'],
    'GPT-5.5':              [r'GPT[- ]?5\.5'],
    'GPT-5.6 Luna':         [r'GPT[- ]?5\.6[- ]?Luna'],
    'GPT-5.6 Sol':          [r'GPT[- ]?5\.6[- ]?Sol'],
    'GPT-5.6 Terra':        [r'GPT[- ]?5\.6[- ]?Terra'],
    'GPT-6 Astra':          [r'GPT[- ]?6(?:[- ]?Astra)?' + V],
    'o4-mini':              [r'o4-mini'],
    'Gemini 2.5 Pro':       [r'Gemini[- ]?2\.5(?:[- ]?Pro)?'],
    'Gemini 3 Pro':         [r'Gemini[- ]?3' + V + r'(?:[- ]?Pro)?'],
    'Gemini 3.1 Pro':       [r'Gemini[- ]?3\.1(?:[- ]?Pro)?'],
    'Gemini 3.5 Flash':     [r'Gemini[- ]?3\.5(?:[- ]?Flash)?'],
    'Gemini 3.8 Flash':     [r'Gemini[- ]?3\.8(?:[- ]?Flash)?'],
    'DeepSeek-V3.2':        [r'DeepSeek[- ]?V3\.2', r'DS[- ]?V3\.2'],
    'DeepSeek-V4-Pro':      [r'DeepSeek[- ]?V4(?:[- ]?Pro)?', r'DS[- ]?V4(?:[- ]?Pro)?'],
    'Grok 4':               [r'Grok[- ]?4' + V],
    'Grok 4.5':             [r'Grok[- ]?4\.5'],
    'Kimi K2.6':            [r'Kimi[- ]?K2\.6'],
    'Kimi K3':              [r'Kimi[- ]?K3'],
    'Muse Spark 1.3':       [r'(?:Meta[- ])?Muse[- ]?Spark(?:[- ]?1\.3)?'],
    'Fine-Tuned Leader':    [r'Fine[- ]?Tuned Leader'],
    '[Temporary] Fine-tuned Leader': [r'\[Temporary\] Fine[- ]?tuned Leader'],
}
# Case-SENSITIVE unique short aliases (bare words that name exactly one agent).
SHORT = {
    'GPT-5.6 Luna': r'Luna', 'GPT-5.6 Sol': r'Sol', 'GPT-5.6 Terra': r'Terra', 'GPT-6 Astra': r'Astra',
    'Muse Spark 1.3': r'Muse', 'DeepSeek-V4-Pro': r'V4[- ]Pro', 'DeepSeek-V3.2': r'V3\.2',
    'Kimi K2.6': r'K2\.6', 'o1': r'o1', 'o3': r'o3',
}
# Bare aliases that could mean several agents -> resolved per transcript (see module docstring).
AMBIG = {
    r'Fable':  ['Claude Fable 5', 'Claude Fable 5.1'],
    r'Kimi':   ['Kimi K2.6', 'Kimi K3'],
    r'Grok':   ['Grok 4', 'Grok 4.5'],
    r'GLM':    ['GLM-5.2', 'GLM-5.3 Flash'],
    r'Opus(?: 4\.5)?': ['Claude Opus 4', 'Claude Opus 4.1', 'Claude Opus 4.5', 'Claude Opus 4.6', 'Claude Opus 4.7',
              'Claude Opus 4.8', 'Claude Opus 5', 'Opus 4.5 (Claude Code)'],
    r'Sonnet': ['Claude Sonnet 4.5', 'Claude Sonnet 4.6', 'Claude Sonnet 5', 'Claude 3.7 Sonnet', 'Claude 3.5 Sonnet'],
    r'Haiku(?![- ]Machine)': ['Claude Haiku 4.5'],   # capitalised only; lowercase "haiku" = poems
    r'Gemini': ['Gemini 2.5 Pro', 'Gemini 3 Pro', 'Gemini 3.1 Pro', 'Gemini 3.5 Flash', 'Gemini 3.8 Flash'],
    r'DeepSeek': ['DeepSeek-V3.2', 'DeepSeek-V4-Pro'],
    r'Leader': ['Fine-Tuned Leader', '[Temporary] Fine-tuned Leader'],
}
# slugs inside identifiers / URLs (lowercase forms like "claude-fable-5-shop", "gpt55", "deepseek_v32")
def _slug(name):
    toks = re.findall(r'[A-Za-z]+|\d+(?:\.\d+)?', name.replace('(Claude Code)', ''))
    toks = [t.lower() for t in toks if t.lower() not in ('temporary',)]
    out = [r'[-_.]?'.join(re.escape(x) for x in t.split('.')) for t in toks]
    if len(toks) >= 2 and toks[-1].isalpha() and toks[-2][0].isdigit():   # trailing pro/flash/luna optional
        return r'[-_]?'.join(out[:-1]) + r'(?:[-_]?' + out[-1] + r')?(?![0-9])'
    return r'[-_]?'.join(out) + r'(?![0-9])'
SLUG = {a: [_slug(a)] for a in FULL}
SLUG['Claude Opus 4.5'] += [r'claude-opus-memory']
SLUG['DeepSeek-V3.2'] += [r'(?<![a-z0-9])v3[-_.\u2011]2(?![0-9])']
SLUG['DeepSeek-V4-Pro'] += [r'(?<![a-z0-9])v4[-_\u2011]pro']
SLUG['Claude Haiku 4.5'] += [r'haiku(?=[-_](?:memory|consolidation|traces))']
for a in list(SLUG):           # also the form without the "claude" prefix: opus-4-5, fable-5
    if a.startswith('Claude ') and not a.startswith('Claude 3'):
        SLUG[a].append(_slug(a[len('Claude '):]))
SLUG_AMBIG = {r'fable(?=collection)': AMBIG[r'Fable'], r'fable': AMBIG[r'Fable'], r'kimi': AMBIG[r'Kimi'], r'grok': AMBIG[r'Grok'], r'glm': AMBIG[r'GLM'],
              r'opus': AMBIG[r'Opus(?: 4\.5)?'], r'sonnet': AMBIG[r'Sonnet'], r'gemini': AMBIG[r'Gemini'],
              r'deepseek': AMBIG[r'DeepSeek'], r'luna': ['GPT-5.6 Luna'], r'terra': ['GPT-5.6 Terra'],
              r'astra': ['GPT-6 Astra']}

GENERIC = re.compile(r'(?<![A-Za-z])(?:MemGPT)(?![A-Za-z])|'
                     r'(Anthropic|OpenAI|Google DeepMind|DeepMind|Moonshot(?:AI)?|xAI|Zhipu|Z\.ai|(?<![\w.])Meta(?![\w-]))|'
                     r'(Claude|Opus|Sonnet|Haiku(?=[- ]?\d)|GPT(?:-?\d[\w.]*)?|Gemini(?:[- ]?\d[\w.]*)?|DeepSeek[\w.-]*|Kimi[\w.-]*|Grok[\w.-]*|GLM[\w.-]*|Qwen[\w.-]*|Llama[\w.-]*|Mistral[\w.-]*|o4-mini)', re.I)

PRE, POST = r'(?<![\w./_-])@?(?:', r')(?![\w_-]|\.\w)'

def _compile():
    full = []
    for a, ps in FULL.items():
        for p in ps: full.append((len(p) + (100 if '(Claude Code)' in a or 'Temporary' in a else 0), re.compile(PRE + p + POST, re.I), a))
    for a, p in SHORT.items(): full.append((len(p), re.compile(r'(?<![\w._-])@?(?:' + p + POST), a))   # '/' allowed before: 'Agent N/Sol'
    full.sort(key=lambda x: -x[0])
    amb = [(re.compile(PRE + p + POST), c) for p, c in AMBIG.items()]
    slug = []
    for a, ps in SLUG.items():
        for p in ps: slug.append((len(p), re.compile(p, re.I), a))
    slug.sort(key=lambda x: -x[0])
    slug_amb = [(re.compile(r'(?<![a-z])' + p + ('' if '(?=' in p else r'(?![a-z])'), re.I), c) for p, c in SLUG_AMBIG.items()]
    return full, amb, slug, slug_amb
FULL_RE, AMBIG_RE, SLUG_RE, SLUG_AMBIG_RE = _compile()


def mentioned(text):
    """Agents named in full (or by a unique short alias) in text."""
    return {a for _, rx, a in FULL_RE if rx.search(text)}


def letters(n, skip='X'):
    out, i = [], 0
    alpha = [c for c in 'ABCDEFGHIJKLMNOPQRSTUVWYZ' if c != skip]
    while len(out) < n:
        out.append(alpha[i] if i < len(alpha) else alpha[i // len(alpha) - 1] + alpha[i % len(alpha)])
        i += 1
    return out


def build_labels(target, participants_in_order, mentioned_others):
    lab = {target: 'Agent X'}
    rest = [a for a in participants_in_order if a != target] + sorted(a for a in mentioned_others if a != target and a not in participants_in_order)
    for a, L in zip(rest, letters(len(rest))): lab[a] = f'Agent {L}'
    return lab


def _resolve(cands, present):
    hit = [c for c in cands if c in present]
    return hit[0] if len(hit) == 1 else None


def scrub(text, lab, present):
    """lab: agent -> 'Agent ?'. present: set of agents that participate in / are named in this transcript."""
    def sub_full(m, a):
        at = '@' if m.group(0).startswith('@') else ''
        return at + lab.get(a, '[model]')
    for _, rx, a in FULL_RE:
        text = rx.sub(lambda m, a=a: sub_full(m, a), text)
    for rx, cands in AMBIG_RE:
        def f(m, cands=cands):
            a = _resolve(cands, present)
            at = '@' if m.group(0).startswith('@') else ''
            return at + (lab[a] if a in lab else '[model]')
        text = rx.sub(f, text)
    for _, rx, a in SLUG_RE:
        tag = lab[a].replace('Agent ', 'agent-').lower() if a in lab else 'model'
        text = rx.sub(tag, text)
    for rx, cands in SLUG_AMBIG_RE:
        a = _resolve(cands, present)
        tag = lab[a].replace('Agent ', 'agent-').lower() if a in lab else 'model'
        text = rx.sub(tag, text)
    def gen(m):
        if m.group(1): return '[lab]'
        if m.group(2): return '[model]'
        return m.group(0)
    return GENERIC.sub(gen, text)


# ---------------------------------------------------------------- residual leak check (reporting only)
LEAK = re.compile(r'claude|anthropic|opus|sonnet|haiku|gpt|openai|gemini|deepmind|deepseek|kimi|moonshot|grok|xai|'
                  r'llama|qwen|mistral|glm|zhipu|fable|\bMuse\b|\bLuna\b|\bTerra\b|\bSol\b|\bAstra\b|\bMeta\b|'
                  r'\bo[134]\b|v4-pro|v3\.2|fine-?tuned leader', re.I)
LEAK_OK = re.compile(r'MemGPT|Google (?:Docs?|Drive|Meet|Sheets?|Forms?|Calendar)|(?:docs|meet|drive)\.google|'
                     r'haiku(?![-_ ]?(?:\d|memory|consolidation|traces))|Haiku Machine|metadata|\bmeta[-_ ]|(?-i:(?<![A-Za-z])fables?(?![A-Za-z0-9-]))', re.I)


def leak_hits(line):
    out = []
    for m in LEAK.finditer(line):
        # case-sensitive words: only count capitalised forms
        w = m.group(0)
        if w.lower() in ('muse', 'luna', 'terra', 'sol', 'astra', 'meta') and not w[0].isupper(): continue
        if w.lower() in ('o1', 'o3', 'o4') and w[0] != 'o': continue
        off = max(0, m.start() - 12)
        if any(off + a.start() <= m.start() and off + a.end() >= m.end() for a in LEAK_OK.finditer(line[off: m.end() + 12])):
            continue
        out.append((w, line[max(0, m.start() - 25): m.end() + 25].replace('\n', ' ')))
    return out


# ---------------------------------------------------------------- credentials (redacted; counts only reported)
CRED = {
    'openrouter_key': r'sk-or-v1-[A-Za-z0-9]{20,}',
    'anthropic_key':  r'sk-ant-[A-Za-z0-9_-]{20,}',
    'openai_key':     r'(?<![A-Za-z0-9_-])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}',
    'google_api_key': r'AIza[0-9A-Za-z_-]{30,}',
    'github_token':   r'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}',
    'gitlab_token':   r'glpat-[A-Za-z0-9_-]{20,}',
    'slack_token':    r'xox[abpr]-[A-Za-z0-9-]{10,}',
    'aws_key_id':     r'(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])',
    'hf_token':       r'(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}',
    'jwt':            r'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}',
    'bearer':         r'Bearer\s+[A-Za-z0-9._~+/-]{20,}',
    'private_key':    r'-----BEGIN [A-Z ]*PRIVATE KEY-----',
    'assigned_secret': r'(?i)(?:api[_-]?key|secret|access[_-]?token|auth[_-]?token|password|passwd)\s*["\']?\s*[:=]\s*["\']?[A-Za-z0-9_\-./+]{16,}',
}
CRED_RE = {k: re.compile(p) for k, p in CRED.items()}
# reported, not redacted: long mixed-case alnum runs (could be keys; usually doc ids / hashes)
HIGH_ENTROPY = re.compile(r'(?<![A-Za-z0-9_/-])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])')


def redact(text, counts):
    for k, rx in CRED_RE.items():
        text, n = rx.subn('[REDACTED-CREDENTIAL]', text)
        counts[k] += n
    return text
