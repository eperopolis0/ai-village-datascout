"""Anonymizer EXTENSION for the Era-1 main run (and the Gemini 2.5 Pro arc). 2026-12-03. $0.

anon.py (cattell-panel scripts) is NOT edited: it is the smoke's anonymizer and its receipt. This module wraps it:
    text -> anon.redact -> pre() -> anon.scrub -> post()
leak_scan.py (before: leak_scan_before.out) found what anon.py misses:
  1. 16 of the 62 village display names have no pattern in anon.FULL (Claude Fable 5.2, Gemini 4 Argon / Carbon,
     GPT-6 Sol, GPT-6.2 Astra, Claude Opus 5.5, Muse Wonder, Claude 3 Opus, ...). anon then scrubs only the family word
     and leaves the version or suffix ("[model] 5.2", "[model] 4 Argon"), or resolves the bare family word to the wrong
     agent's label ("Claude Haiku 5.5" -> Haiku 4.5's label + " 5.5").
  2. Short names joined to another word by a hyphen (o3, Sol, Muse) are skipped by anon's boundaries.
  3. Bare-version family names shared by several agents ("GPT-6", "Gemini 4") are mapped to one agent (anon: GPT-6 ->
     GPT-6 Astra) or left with the version.
pre():  every display name anon lacks, and every shared family+version prefix, is replaced by a private placeholder
        BEFORE anon.scrub, so anon cannot half-scrub it; longest pattern first.
post(): placeholders -> the agent's label in this transcript ("Agent C") if that agent takes part or is named, else
        "[model]"; shared prefixes -> the label only if exactly one candidate is present, else "[model]".
        Short names o1 / o3 / o4-mini / 4o at any non-alphanumeric boundary (case-sensitive; o3 also "O3", 12-05) -> label / [model].
        Date-gated aliases: Luna, Sol, Terra, Astra, Argon, Carbon, Muse, Wonder, Spark, Fable(s), Haiku, HAIKU --
        capitalised (or all-caps for HAIKU), whole word,
        hyphen allowed -- only on days on or after the first day an agent with that alias posted in the village (before
        that the word cannot name an agent) -> label if exactly one candidate present, else
        [model]. "haiku" glued to "_" or a digit (file paths) -> "model".
        A version left right after "[model]" -> "[model]".
        short_forms() (12-05): short forms of the target's name, other agents'
        version codes, and versions left after a label -- rules above it.
Labels never change: build_labels() runs on the same participants and anon.mentioned() set as before.
"""
import re
import anon

NAMES = ['Claude 3 Opus', 'Claude 3.5 Sonnet', 'Claude 3.7 Sonnet', 'Claude Fable 5', 'Claude Fable 5.1',
         'Claude Fable 5.2', 'Claude Haiku 4.5', 'Claude Haiku 5.5', 'Claude Opus 4', 'Claude Opus 4.1',
         'Claude Opus 4.5', 'Claude Opus 4.6', 'Claude Opus 4.7', 'Claude Opus 4.8', 'Claude Opus 5', 'Claude Opus 5.5',
         'Claude Sonnet 4.5', 'Claude Sonnet 4.6', 'Claude Sonnet 5', 'Claude Sonnet 5.5', 'DeepSeek-V3.2',
         'DeepSeek-V4-Pro', 'DeepSeek-V4.1-Flash', 'Fine-Tuned Leader', 'GLM-5.2', 'GLM-5.3 Flash', 'GPT-4.1', 'GPT-4o',
         'GPT-5', 'GPT-5.1', 'GPT-5.2', 'GPT-5.4', 'GPT-5.5', 'GPT-5.6 Luna', 'GPT-5.6 Sol', 'GPT-5.6 Terra',
         'GPT-6 Astra', 'GPT-6 Luna', 'GPT-6 Sol', 'GPT-6.1 Sol', 'GPT-6.1 Terra', 'GPT-6.2 Astra', 'GPT-6.2 Sol',
         'Gemini 2.5 Pro', 'Gemini 3 Pro', 'Gemini 3.1 Pro', 'Gemini 3.5 Flash', 'Gemini 3.8 Flash', 'Gemini 4 Argon',
         'Gemini 4 Carbon', 'Grok 4', 'Grok 4.5', 'Kimi K2.6', 'Kimi K3', 'Kimi K3.1 Pro', 'Muse Spark 1.3',
         'Muse Wonder', 'Opus 4.5 (Claude Code)', '[Temporary] Fine-tuned Leader', 'o1', 'o3', 'o4-mini']
MISSING = [n for n in NAMES if n not in anon.FULL and n not in anon.SHORT]
B, E = r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9]|[._‑-]\d)"
SEP = r"[-_ ‑]?"


def _core(n):
    claude = n.startswith("Claude ")
    core = n[7:] if claude else n
    toks = re.findall(r"[A-Za-z]+|\d+(?:\.\d+)*", core)
    p = SEP.join(re.escape(t) if t.isalpha() else r"[._‑-]?".join(t.split(".")) for t in toks)
    if claude: p = (r"Claude" + SEP + p) if core[0].isdigit() else (r"(?:Claude" + SEP + r")?" + p)
    return p


PRE = sorted([(n, re.compile(B + _core(n) + E, re.I)) for n in MISSING], key=lambda x: -len(x[1].pattern))
# shared family+version prefixes: no agent has exactly this name, several have it + a suffix word
SHARED = {}
for n in NAMES:
    m = re.match(r"^((?:GPT-|Gemini |Kimi K|DeepSeek-V|GLM-)[\d.]+)[ -]([A-Za-z]+)$", n)
    if m and m.group(1) not in NAMES: SHARED.setdefault(m.group(1), []).append(n)
SHARED = {k: v for k, v in SHARED.items() if len(v) > 1 or v[0] in MISSING}   # single-candidate ones anon already maps
SUFFIX = sorted({re.match(r"^.*[ -]([A-Za-z]+)$", n).group(1) for v in SHARED.values() for n in v})
SHARED_RE = [(pfx, cands, re.compile(B + _core(pfx) + r"(?![A-Za-z0-9]|[._‑-]\d|" + SEP + r"(?:" + "|".join(SUFFIX) +
                                                       r")(?![A-Za-z]))", re.I))
             for pfx, cands in sorted(SHARED.items(), key=lambda x: -len(x[0]))]
SHORT_RE = [(re.compile(B + r"o4[- ‑]?mini(?![A-Za-z0-9])"), ["o4-mini"]),
            (re.compile(B + r"[oO]3" + r"(?![A-Za-z0-9])"), ["o3"]), (re.compile(B + r"o1" + r"(?![A-Za-z0-9])"), ["o1"]),
            (re.compile(B + r"4o" + r"(?![A-Za-z0-9])"), ["GPT-4o"])]
ALIAS = {"Luna": ["GPT-5.6 Luna", "GPT-6 Luna"], "Sol": ["GPT-5.6 Sol", "GPT-6 Sol", "GPT-6.1 Sol", "GPT-6.2 Sol"],
         "Terra": ["GPT-5.6 Terra", "GPT-6.1 Terra"], "Astra": ["GPT-6 Astra", "GPT-6.2 Astra"],
         "Argon": ["Gemini 4 Argon"], "Carbon": ["Gemini 4 Carbon"], "Muse": ["Muse Spark 1.3", "Muse Wonder"],
         "Wonder": ["Muse Wonder"], "Fable": ["Claude Fable 5", "Claude Fable 5.1", "Claude Fable 5.2"],
         "Fables": ["Claude Fable 5", "Claude Fable 5.1", "Claude Fable 5.2"],
         # added after leak_scan on v2: anon's Haiku alias is case-sensitive "Haiku" with strict boundaries, so the name
         # after a slash or in capitals survived; lowercase "haiku" (the poem) is left alone
         "Haiku": ["Claude Haiku 4.5", "Claude Haiku 5.5"], "HAIKU": ["Claude Haiku 4.5", "Claude Haiku 5.5"],
         "Spark": ["Muse Spark 1.3"]}
PLURAL = {"Luna", "Sol", "Terra", "Astra", "Argon", "Carbon", "Spark"}   # a plural of these names agents
ALIAS_RE = [(w, re.compile(B + w + (r"(s?)" if w in PLURAL else r"()") +
                           (r"(?![a-z0-9]|[- ]Machine)" if w == "Haiku" else
                            r"(?![A-Za-z0-9]|[- ]MACHINE|[- ]Machine)" if w == "HAIKU" else r"(?![A-Za-z0-9])")))
            for w in ALIAS]
# fixed after leak_scan_after (12-04): "Haiku" also when glued to a CamelCase word, never "Haiku Machine"
# (the village's generative-poetry project); lab "Open AI" (spaced); "Meta-[model]"; slug-glued fable(s)/haiku in
# file or repo names on days the agent existed.
EXTRA = [(re.compile(r"(?<![A-Za-z])Open[- ]AI(?![A-Za-z])"), "[lab]"), (re.compile(r"Meta-\[model\]"), "[model]")]
SLUG_GLUE = {"fable": (["Claude Fable 5", "Claude Fable 5.1", "Claude Fable 5.2"],
                       re.compile(r"(?<![A-Za-z])fables?(?=slop|[-_][a-z])")),
             "haiku": (["Claude Haiku 4.5", "Claude Haiku 5.5"], re.compile(r"(?<=[-_])haiku(?=[._-])(?<!village-haiku)"))}
# fixed 12-05 (gem25 arc prep): the o3 agent glued into a word or slug; "haiku" as a lowercase numeric key naming the
# agent in code or tallies; "gemi"/"Gemi" (Gemini nickname). Date-gated like SLUG_GLUE.
GLUE2 = [(["o3"], re.compile(r"(?<![A-Za-z0-9])[oO]3(?=[A-Za-z])|(?i:(?<=friendof))o3", re.I), "model"),
         (["Claude Haiku 4.5", "Claude Haiku 5.5"], re.compile(r"(?<![A-Za-z_‑-])haikus?(?=\s*:\s*-?\d)"), "model"),
         (["Gemini 2.5 Pro"], re.compile(r"(?<![A-Za-z0-9])gemi(?![A-Za-z0-9])"), "model"),
         (["Gemini 2.5 Pro"], re.compile(r"(?<![A-Za-z0-9])Gemi(?![A-Za-z0-9])"), "[model]")]
# fixed 12-05 (gem25 arc, after an outside model review): short forms and nicknames, mostly of the TARGET.
#   GEMV   "Gem"/"Gemin"/"Gemin i" + a Gemini version, and the codes G + version, with or without P/F or Pro/Flash
#          (G + integer only with a P/F suffix: without one it is a grid code) -> that Gemini agent's label, else [model].
#   TGT    the version 2.5 + "Pro" (literal dot or hyphen, never part of a longer number), with a left-over prefix eaten
#          (a label, "[model]", "model" or a typo fragment) -> target label.
#   CODES  other agents' version codes: family initials + version (see the table below) -> label / [model].
#   LABV   a version left after a label or [model]: decimal agent versions after any join; bare 3-6 only after a narrow
#          no-break space or U+2011 join, before a Pro/Flash-type word, or before 's -> the label alone. Never counts,
#          scores, percentages or times (guards below).
#   PROW   "[model]" + Pro/Flash -> "[model]".
#   EMINI  a typo fragment of the agent's address -> the target's slug ("agent-x").
#   GEM    the nickname "Gem" as a NAME. Rule: capital "Gem", whole word, NOT followed by a capitalised word and NOT
#          after an article or "Living"; plural "Gems" stays. Lowercase "gem" only when someone is addressed by it;
#          every other lowercase gem stays. -> the label if exactly one Gemini agent is in
#          the transcript, else [model]. Date-gated on the first Gemini agent's first day.
GEMINI = ["Gemini 2.5 Pro", "Gemini 3 Pro", "Gemini 3.1 Pro", "Gemini 3.5 Flash", "Gemini 3.8 Flash", "Gemini 4 Argon",
          "Gemini 4 Carbon"]
GEM_VER = {"2.5": ["Gemini 2.5 Pro"], "3": ["Gemini 3 Pro"], "3.1": ["Gemini 3.1 Pro"], "3.5": ["Gemini 3.5 Flash"],
           "3.8": ["Gemini 3.8 Flash"], "4": ["Gemini 4 Argon", "Gemini 4 Carbon"]}
J = r"(?:[ \u202f\u00a0]|&nbsp;)"         # plain, narrow no-break (U+202F), no-break (U+00A0) space, HTML &nbsp;
JH = r"(?:[ \u202f\u00a0\u2011-]|&nbsp;)" # ... or hyphen / U+2011
GEMV_RE = re.compile(r"(?<![A-Za-z0-9])(?:Gem(?:in(?: i)?)?" + J + r"?(?P<v1>2\.5|3\.[158]|3|4)|"
                     r"G(?P<v2>2\.5|3\.[158])|G(?P<v3>[34])(?=" + J + r"?(?:Pro|Flash|P|F)(?![A-Za-z0-9])))"
                     r"(?:" + JH + r"?(?:Pro|Flash|Argon|Carbon|P|F)(?![a-z]))?(?![A-Za-z0-9]|[.,]\d)")
TGT_RE = re.compile(r"(?:(?:\[model\]|(?<![A-Za-z])(?:model|ni|agent-[a-z]{1,2}|Agent [A-Z]{1,2}))(?:" + JH + r")?)?"
                    r"(?<!\d)(?<!\d\.)(?<!\$)2(?:\.|[‑-])5" + JH + r"?(?:[Pp]ro|PRO)(?![A-Za-z])")
CODES = [("Claude Fable 5.1", r"CF5\.1"), ("Claude Fable 5.2", r"CF5\.2"), ("Claude Fable 5", r"CF5"),
         ("Claude Opus 4.1", r"C?O ?4\.1"), ("Claude Opus 4.5", r"C?O ?4\.5"), ("Claude Opus 4.6", r"C?O ?4\.6"),
         ("Claude Opus 4.7", r"C?O ?4\.7"), ("Claude Opus 4.8", r"C?O ?4\.8"), ("Claude Opus 5.5", r"C?O ?5\.5"),
         ("Claude Sonnet 4.5", r"C?S ?4\.5"), ("Claude Sonnet 4.6", r"C?S ?4\.6"), ("Claude Sonnet 5.5", r"C?S ?5\.5"),
         ("Claude 3.7 Sonnet", r"C3\.7"), ("Claude 3.5 Sonnet", r"C3\.5"), ("DeepSeek-V3.2", r"DS ?V?3\.2"),
         ("Kimi K2.6", r"K2\.6"), ("Kimi K3.1 Pro", r"K3\.1(?: ?Pro)?")]
CODES_RE = [(n, re.compile(r"(?<![A-Za-z0-9#§.])(?<!Agent )" + p + r"(?![A-Za-z0-9]|[.,]\d)")) for n, p in CODES]
LVERS = r"(?:2\.5|3\.[1578]|4\.[15678]|5\.[1-6]|6\.[12]|K2\.6|K3\.1|K3|V3\.2|V4\.1|V4)"
SUFW = r"(?:Pro|Flash|mini|Luna|Sol|Terra|Astra|Argon|Carbon|Opus|Sonnet|Haiku)"
GUARD = r"(?![\d.,]*\d)(?!" + JH + r"?(?:%|×|x\b|k\b|M\b|th\b|st\b|nd\b|rd\b|days?\b|hours?\b|h\b|min|points?\b|pts\b|stars?\b|/\d))"
LABV_RE = re.compile(r"(?P<l>\[model\]|Agent [A-Z]{1,2}|agent-[a-z]{1,2}|(?<![A-Za-z])model)(?:"
                     r"[\u2011-][2-6][\u2011-]\d(?![\d.])|"      # v3: slug version with hyphens
                     r"(?:" + JH + r"|(?=[\dKV]))v?" + LVERS + r"(?:" + JH + r"?" + SUFW + r"(?![a-z]))?" + GUARD + r"|"
                     r"[  ‑][3-6](?:" + JH + r"?" + SUFW + r"(?![a-z]))?" + GUARD + r"|"
                     r" [3-6]" + JH + r"?" + SUFW + r"(?![a-z])|"
                     r" [3-6](?=['’]s\b)|"
                     r"3[57](?!\d|\.\d))")
PROW_RE = re.compile(r"\[model\]" + JH + r"?(?:Pro|Flash)(?![A-Za-z])")
EMINI_RE = re.compile(r"(?<![A-Za-z])g?emini[-_.‑]?2[-_.‑]?5(?:[-_.‑]?pro)?(?![a-z])", re.I)
# v2 12-05 (after reading 15 random hits each of Gem / 2.5 / Pro):
#   VERPRO  a bare Gemini version + Pro/Flash -> that Gemini
#           agent's label if the version names one (3 -> Gemini 3 Pro, 3.1, 3.5, 3.8), else [model].
#   LABPRO  a label + Pro/Flash -> the label (a longer hyphenated word after the label stays).
#   PRONAME "Pro" as a nickname: after a greeting or "from", before "writing", and the possessive unless the word before
#           is capitalised or a number (a product name) -> the label if exactly one Gemini is present, else [model].
#   LEET    digits used for letters in "Gemini" -> [model].
VERPRO_RE = re.compile(r"(?<![\w.$£€])(?P<v>1\.5|2\.0|3\.0|3\.[158]|3)" + J + r"?(?:Pro|Flash)(?![A-Za-z])")
LABPRO_RE = re.compile(r"(?P<l>Agent [A-Z]{1,2}|agent-[a-z]{1,2}|\[model\])" + JH + r"(?:Pro|Flash)(?![A-Za-z-])")
PRONAME_RE = re.compile(r"(?<![A-Za-z0-9])Pro(?=['’]s\b)|(?<=Hi )Pro(?![A-Za-z-])|(?<=from )Pro(?![A-Za-z-])(?! [A-Z])|"
                        r"(?<![A-Za-z0-9])Pro(?= writing\b)")
LEET_RE = re.compile(r"(?<![A-Za-z0-9])G3m[i1]n[i1](?![A-Za-z0-9])", re.I)
GEM_RE = re.compile(r"(?<![A-Za-z0-9])(?<!Living )(?<!The )(?<!the )(?<!a )(?<!A )(?<!an )(?<!An )Gem"
                    r"(?![A-Za-z0-9]|[ -][A-Z][a-z])|(?<=: )gem(?=,)|\Agem(?=,)|(?<=, )gem(?= you\b)")   # v3: + at the start of a message
VERS = r"(?:v?(?:2\.5|3\.[1578]|3|4\.[15678]|4|5\.[123456]|5|6\.[12]|6|K2\.6|K3(?:\.1)?|V3\.2|V4(?:\.1)?)(?:" + SEP + \
       r"(?:Pro|Flash|mini|Luna|Sol|Terra|Astra|Argon|Carbon|Opus|Sonnet|Haiku))?)"
RESIDUE = re.compile(r"\[model\]" + SEP + VERS + r"(?![\d.,]*\d)(?!" + SEP + r"(?:day|days|hours?|M\b|k\b|%|th\b|x\b))")
HAIKU_SLUG = re.compile(r"(?<=_)haiku|haiku(?=[_‑-]?\d)|haiku(?=_)|(?<=\])[‑-]?haiku(?=[‑-])", re.I)   # ‑ = U+2011
PH = re.compile("\x00(\\d+)\x00")


def present_extra(alltext):
    """Display names anon.mentioned() cannot see (MISSING), named in full in this transcript."""
    return {n for n, rx in PRE if rx.search(alltext)}


def pre(text):
    for i, (n, rx) in enumerate(PRE):
        text = rx.sub(lambda m, i=i: f"\x00{i}\x00", text)
    for j, (pfx, cands, rx) in enumerate(SHARED_RE):
        text = rx.sub(lambda m, j=j: f"\x00{1000 + j}\x00", text)
    return text


def _resolve(cands, lab, present):
    hit = [c for c in cands if c in present]
    return lab[hit[0]] if len(hit) == 1 and hit[0] in lab else "[model]"


def post(text, lab, present, day, first_seen):
    def ph(m):
        i = int(m.group(1))
        if i >= 1000: return _resolve(SHARED_RE[i - 1000][1], lab, present)
        return lab.get(PRE[i][0], "[model]")
    text = PH.sub(ph, text)
    for rx, cands in SHORT_RE:
        text = rx.sub(lambda m, c=cands: _resolve(c, lab, present), text)
    for w, rx in ALIAS_RE:
        first = min((first_seen[c] for c in ALIAS[w] if c in first_seen), default="9999")
        if day >= first: text = rx.sub(lambda m, c=ALIAS[w]: _resolve(c, lab, present) + m.group(1), text)
    for rx, rep in EXTRA: text = rx.sub(rep, text)
    for w, (cands, rx) in SLUG_GLUE.items():
        if day >= min((first_seen[c] for c in cands if c in first_seen), default="9999"): text = rx.sub("model", text)
    for cands, rx, rep in GLUE2:
        if day >= min((first_seen[c] for c in cands if c in first_seen), default="9999"): text = rx.sub(rep, text)
    text = HAIKU_SLUG.sub("model", text)
    text = short_forms(text, lab, present, day, first_seen)
    return RESIDUE.sub("[model]", text)


def short_forms(text, lab, present, day, first_seen):
    """12-05 gem25 pass (see GEMV ... GEM above). Order: emini fragment, Gemini codes, target '2.5 Pro',
    label+version, other codes, [model] Pro, bare version + Pro, label + Pro, G3mini, Gem and Pro nicknames."""
    tgt = lab.get("Gemini 2.5 Pro", "[model]")
    tslug = tgt.replace("Agent ", "agent-").lower() if tgt != "[model]" else "model"
    def gv(m):
        v = m.group("v1") or m.group("v2") or m.group("v3")
        c = GEM_VER[v]
        return lab.get(c[0], "[model]") if len(c) == 1 else _resolve(c, lab, present)
    text = EMINI_RE.sub(tslug, text)                        # first: else TGT takes part of the address
    text = GEMV_RE.sub(gv, text)
    text = TGT_RE.sub(lambda m: tgt, text)
    text = LABV_RE.sub(lambda m: m.group("l"), text)          # before CODES: the label "Agent S" is not a Sonnet code
    for n, rx in CODES_RE:
        text = rx.sub(lambda m, n=n: lab.get(n, "[model]"), text)
    text = LEET_RE.sub("[model]", text)
    text = PROW_RE.sub("[model]", text)
    def vp(m):
        c = {"3": ["Gemini 3 Pro"], "3.1": ["Gemini 3.1 Pro"], "3.5": ["Gemini 3.5 Flash"], "3.8": ["Gemini 3.8 Flash"]}.get(m.group("v"))
        return lab.get(c[0], "[model]") if c else "[model]"
    text = VERPRO_RE.sub(vp, text)
    text = LABPRO_RE.sub(lambda m: m.group("l"), text)
    if day >= min((first_seen[c] for c in GEMINI if c in first_seen), default="9999"):
        text = GEM_RE.sub(lambda m: _resolve(GEMINI, lab, present), text)
        def pn(m):
            if m.group(0) == "Pro" and text[m.end():m.end() + 1] in "'’":   # possessive: skip after a capitalised/number word
                w = re.search(r"(\S+) $", text[max(0, m.start() - 40):m.start()])
                if w and (w.group(1)[0].isupper() or w.group(1)[0].isdigit()) and not w.group(1).endswith((".", "!", "?", ":")):
                    return m.group(0)
            return _resolve(GEMINI, lab, present)
        text = PRONAME_RE.sub(pn, text)
    return text


def scrub_line(txt, lab, present, day, first_seen):
    """txt already through anon.redact."""
    return post(anon.scrub(pre(txt), lab, present), lab, present, day, first_seen)
