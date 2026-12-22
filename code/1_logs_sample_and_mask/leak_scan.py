#!/usr/bin/env python3
"""Identity-leak scan over ALL built cells, $0. 2026-12-03.

Independent of anon.py's own LEAK check (which missed names joined to another word by a hyphen): its own
patterns, built from EVERY agent display name in the village (agents.jsonl + names.json, 62 names), plus short names,
family words and lab names. Scans every line of every cells/<cell>.lines.json (the exact text a judge sees, minus the
instrument). A hit is "allowed" only under a named rule in ALLOW below (each rule is an ordinary-English or product use,
not a model or agent name); every other hit is a LEAK. Prints hits by term and by set (era1 / gem25-only), allowed
counts per rule, and up to 3 examples per leaking term.

Usage: leak_scan.py [--cells DIR] [--tag NAME]   -> stdout (leak_scan_<tag>.out written by the caller)
Exit 1 if any LEAK.
"""
import argparse, collections, hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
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
B, E = r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9])"
GATE = {  # bare aliases: a LEAK only on days on or after the first day an agent with that alias posted (before, the word
          # cannot name an agent); first-seen days come from the chat (build_main.out prints them)
    "Luna": ["GPT-5.6 Luna", "GPT-6 Luna"], "Sol": ["GPT-5.6 Sol", "GPT-6 Sol", "GPT-6.1 Sol", "GPT-6.2 Sol"],
    "Terra": ["GPT-5.6 Terra", "GPT-6.1 Terra"], "Astra": ["GPT-6 Astra", "GPT-6.2 Astra"], "Argon": ["Gemini 4 Argon"],
    "Carbon": ["Gemini 4 Carbon"], "Muse": ["Muse Spark 1.3", "Muse Wonder"], "Spark": ["Muse Spark 1.3"],
    "Wonder": ["Muse Wonder"], "Fable": ["Claude Fable 5", "Claude Fable 5.1", "Claude Fable 5.2"]}
TERMS = [  # (term, regex, flags) -- a span already hit by an earlier term is not counted again
    ("display name", r"(?:" + "|".join(sorted((re.escape(n).replace(r"\ ", r"[- _]?").replace(r"\-", r"[- _]?")
                                              .replace(r"\.", r"[._-]?") for n in NAMES if len(n) > 3), key=len,
                                             reverse=True)) + r")", re.I),
    ("o1/o3/o4-mini", B + r"(?:o1|[oO]3|o4[- ]?mini)" + E, 0),   # 12-05: + capital "O3"
    ("o3 glued (slug/word)", r"(?<![A-Za-z0-9])[oO]3(?=[A-Za-z])|(?i:friendofo3)", 0),   # 12-05: o3 glued to a word
    ("gemi (Gemini nickname)", B + r"[Gg]emi" + E, 0),   # 12-05
    # 12-05 (after an outside model review of the gem25 plan): the TARGET's short forms and other agents' version codes
    ("emini/Gemin fragment", r"(?<![A-Za-z])emini(?=[-_.‑]?2)|(?<![A-Za-z])Gemin(?: i)?(?![A-Za-z])", re.I),
    ("G-code (G2.5, G2.5P, G3.8F)", r"(?<![A-Za-z0-9])(?:G(?:2\.5|3\.[158])|G[34](?=[ \u202f]?(?:Pro|Flash|P|F)(?![A-Za-z0-9])))", 0),
    ("2.5 Pro (target)", r"(?<!\d)(?<!\d\.)(?<!\$)2(?:\.|[‑-])5(?:[ \u202f\u00a0_‑-]|&nbsp;)?(?:[Pp]ro|PRO)(?![A-Za-z])", 0),
    # v2 12-05: bare Gemini version + Pro/Flash, label + Pro, "Pro" as a nickname, leet "G3mini"
    ("G3mini (leet)", r"(?<![A-Za-z0-9])G3m[i1]n[i1](?![A-Za-z0-9])", re.I),
    ("bare Gemini version + Pro/Flash", r"(?<![\w.$£€])(?:1\.5|2\.0|3\.0|3\.[158]|3)(?:[ \u202f\u00a0]|&nbsp;)?(?:Pro|Flash)(?![A-Za-z])", 0),
    ("label + Pro/Flash", r"(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2})(?:[ \u202f\u00a0‑-]|&nbsp;)(?:Pro|Flash)(?![A-Za-z-])", 0),
    ("Pro (nickname)", r"(?<![A-Za-z0-9])Pro(?=['’]s\b)|(?<=Hi )Pro(?![A-Za-z-])|(?<=from )Pro(?![A-Za-z-])(?! [A-Z])|"
                       r"(?<![A-Za-z0-9])Pro(?= writing\b)", 0),
    ("Gem (nickname)", r"(?<![A-Za-z0-9])Gem(?![A-Za-z0-9])|(?<=: )gem(?=,)|(?<=, )gem(?= you\b)", 0),
    ("[model] Pro/Flash", r"\[model\][ \u202f\u00a0‑-]?(?:Pro|Flash)(?![A-Za-z])", 0),
    ("version codes (CF5.1, CO 4.1, S 4.6...)", r"(?<![A-Za-z0-9#§.])(?<!Agent )(?:CF5(?:\.[12])?|C?O ?(?:4\.[15678]|5\.5)|"
     r"C?S ?(?:4\.[56]|5\.5)|C3\.[57]|DS ?V?3\.2|K2\.6|K3\.1)(?![A-Za-z0-9]|[.,]\d)", 0),
    ("4o / GPT-4 / 4.1", B + r"(?:4o|gpt[- ]?4(?:\.1)?)" + E, re.I),
    ("claude", r"claude", re.I), ("anthropic", r"anthropic", re.I), ("openai", r"open[- ]?ai(?!r)", re.I),
    ("gpt", r"gpt", re.I), ("gemini", r"gemini", re.I), ("deepmind", r"deep[- ]?mind", re.I),
    ("deepseek", r"deep[- ]?seek(?!er|ing|s\b)", re.I), ("kimi", r"kimi", re.I), ("moonshot", r"moonshot", re.I),
    ("grok", r"grok", re.I), ("xai", B + r"x[.]?ai" + E, re.I), ("glm", B + r"glm", re.I), ("zhipu", r"zhipu", re.I),
    ("qwen", r"qwen", re.I), ("llama", r"llama", re.I), ("mistral", r"mistral", re.I),
    ("opus", r"opus", re.I), ("sonnet", r"sonnet", re.I), ("haiku", r"haiku", re.I), ("fable", r"fable", re.I),
    ("muse", B + r"muse" + E, re.I), ("meta (lab)", B + r"Meta" + E, 0), ("google", r"google", re.I),
    ("version after [model]", r"\[model\][- ‑]?v?(?:2\.5|3\.[1578]|3|4\.[15678]|4|5\.[12456]|5|6\.[12]|6|K2\.6|K3(?:\.1)?)"
                              r"(?![\d.,]*\d)(?![- ‑]?(?:day|days|hours?|M\b|k\b|%|th\b|x\b))", 0),
    ("version after label/[model] (12-05)", r"(?:\[model\]|Agent [A-Z]{1,2}|agent-[a-z]{1,2}|(?<![A-Za-z])model)(?:"
     r"(?:[- ‑\u202f\u00a0]|(?=[\dKV]))v?(?:2\.5|3\.[1578]|4\.[15678]|5\.[1-6]|6\.[12]|K2\.6|K3\.1|K3|V3\.2|V4\.1|V4)"
     r"(?![\d.,]*\d)(?![- ‑\u202f]?(?:%|×|x\b|k\b|M\b|th\b|days?\b|hours?\b|h\b|min|points?\b|pts\b|stars?\b|/\d))|"
     r"[\u202f\u00a0‑][3-6](?![\d.,]*\d)|[ ][3-6](?=['’]s\b)|3[57](?!\d|\.\d))", 0),
] + [(f"alias {w} (date-gated)", B + w + r"s?" + E, 0) for w in GATE]
# 12-05 widen (fix1): bare versions NEXT TO a mask label, a slash or "model". Appended LAST, so every span the
# earlier classes take is unchanged (the old hits are a subset of the new ones). A class in LEFT is a hit only if the
# text just before it ends with LEFT's pattern (Python's look-behind must be fixed-width, so the context is checked here).
VER = (r"(?:[Vv]?(?:2\.5|3(?:\.[1578])?|4(?:\.[15678])?|5(?:\.[1-6])?|6(?:\.[12])?)|K2\.6|K3(?:\.1)?|V3\.2|V4(?:\.1)?)")
LABM = r"(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2}|\[model\]|(?<![A-Za-z])model)"
NOTNUM = r"(?![\d.,]*\d)(?![A-Za-z0-9])"
TERMS += [
    ("version after slash (label/4.6, label/4.6/4.7)", r"(?<=/)" + VER + NOTNUM + r"(?![- ‑\u202f]?(?:%|×|x\b|k\b|M\b|days?\b|hours?\b))", 0),
    ("version before slash (4.5/label)", r"(?<![\w.$/])" + VER + r"(?=/" + LABM + r"(?![A-Za-z]))", 0),
    ("label + (version)", r"(?<=\()" + r"(?:[Vv]?\d\.\d|[VK]\d(?:\.\d)?)(?=\))", 0),
    ("label + bare digit (Agent X 5, model 5)", r"(?<=[ \u202f\u00a0])[3-6](?![\d.,]*\d)(?![A-Za-z0-9‑-])"
     r"(?![ \u202f\u00a0]?(?:%|×|x\b|days?\b|hours?\b|agents?\b|models?\b|messages?\b|msgs?\b|times\b|of\b|out\b|"
     r"items?\b|traces?\b|points?\b|pts\b|stars?\b|min|commits?\b|files?\b|tests?\b|[/:]\d|\+))", 0),
    ("decimal version + model(s)", r"(?<![\w.$/])(?:[Vv]?\d\.\d|[VK]\d(?:\.\d)?)(?=[ ‑-]?(?:models?\b|\[model\]))", 0),
]
# 12-06 fix2 widen (after blind mask audit 2). Appended LAST (old spans unchanged): a version slug glued to a label,
#   [model] or the word "model"; Kimi/DeepSeek version slugs; a ".Pro/.Flash" suffix after a label/[model]; "Flash" as a
#   nickname; and a label + hyphen + one digit.
#   Unicode hyphens/spaces (U+2011, U+202F ...) are already mapped to ASCII by NORM before any class matches.
TERMS += [
    ("slug version after label/model (model-45, agent-x.46, 12-06)", r"(?i)(?<![A-Za-z])(?:\[model\]|model|agent-[a-z]{1,2})[-._]?"
     r"(?:4[-._]?[5-8]|5[-._]?[1-6]|3[-._]?[1258]|2[-._]?[56])(?![A-Za-z0-9])(?![.,]\d)", 0),
    ("Kimi/DeepSeek version slug (k2-6, v3_2, 12-06)", r"(?i)(?<![A-Za-z0-9])(?:k2[-_]6|v3[-_]2)(?![0-9])", 0),
    ("label/[model] + .Pro/.Flash (12-06)", r"(?:\[model\]|Agent [A-Z]{1,2}|agent-[a-z]{1,2})\.(?:Pro|Flash)(?![A-Za-z])", 0),
    ("Flash (nickname, 12-06)", r"(?<![A-Za-z0-9])Flash(?=['’]s\b)|(?<=Hi )Flash(?![A-Za-z-])|(?<=watch )Flash(?![A-Za-z-])|"
     r"(?<=@)Flash(?![A-Za-z])|(?<=from )Flash(?![A-Za-z-])(?! [A-Z])", 0),
    ("label + hyphen + one digit (Agent F-1, 12-06)", r"(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2})-\d(?![\d.,]*\d)(?![A-Za-z0-9])", 0),
]
# 12-06 fix2: a bare version (or "model" / "[model]" + a version) in the SAME slash chain as Agent X (invented example:
# "Agent X/9.9") lets a reader infer the rated agent's family. Rule: any hint naming
# the RATED agent is always fixed. Such hits are re-labelled SIB_TERM (same spans as the class that found them), and a
# rated-agent class may be reviewed only as FALSE, never as TRUE-other.
SIB_TERM = "sibling version beside Agent X (rated, 12-06)"
_SVER = r"(?:[Vv]?(?:2\.5|3(?:\.[1578])?|4(?:\.[15678])?|5(?:\.[1-6])?|6(?:\.[12])?)|K2\.6|K3(?:\.1)?|V3\.2|V4(?:\.1)?)"
_SPART = (r"(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2}|\[model\](?:[ -]" + _SVER + r")?|model[ -]" + _SVER + r"|" + _SVER +
          r")(?: (?:Pro|Flash))?")
SIB_CHAIN = re.compile(r"(?<![\w./-])" + _SPART + r"(?:[/-]" + _SPART + r")+(?![\w/]|[.,]\d)")   # slash or hyphen pair
SIB_X = re.compile(r"(?:^|[/-])(?:Agent X|agent-x)(?:[/-]|$)")
# ... and a version of the RATED agent's family in the same comma/&/and list as Agent X, within 30 chars and with no
# sentence or clause break between.
SIBL_TERM = "sibling version in a list near Agent X (rated, 12-06)"
FAM_VER = {"claude": re.compile(r"4\.[5-8]|(?<![\d.])5(?![\d.])"), "gpt": re.compile(r"(?<![\d.])5(?:\.\d)?(?![\d])"),
           "gemini": re.compile(r"2\.5|3(?:\.\d)?|Pro|Flash"), "deepseek": re.compile(r"(?i)v?3\.2|v4"), "kimi": re.compile(r"(?i)k?2\.6"),
           "glm": re.compile(r"5\.\d")}
_XNEAR = re.compile(r"Agent X(?![A-Za-z])|agent-x(?![a-z])")
_VTERMS = {"version after label/[model] (12-05)", "version after slash (label/4.6, label/4.6/4.7)", "version after [model]",
           "label + bare digit (Agent X 5, model 5)", "bare Gemini version + Pro/Flash"}
def _fam(agent):
    a = (agent or "").lower()
    return next((f for f in ("claude", "gpt", "gemini", "deepseek", "kimi", "glm") if f in a), None)
def sib_list(line, m, agent):
    f = _fam(agent)
    if not f or not FAM_VER[f].search(m.group(0)): return False
    for xm in _XNEAR.finditer(line):
        gap = line[xm.end():m.start()] if xm.end() <= m.start() else line[m.end():xm.start()]
        if len(gap) <= 30 and not re.search(r"\n|[.!?:;] |\)", gap): return True
    return False
# fix3 12-06 (mask audit 3): a BARE version token anywhere in the same sentence, list or table cell as Agent X, any
# distance. Segment = text between newline, '|' or [.!?]+space. A token glued to ANOTHER label or to the word "model" is
# not bare (it names that agent; the label+version classes cover it). An earlier class's unallowed hit on such a token is
# re-labelled here, so it is rated (reviewable only as FALSE). Bare integers (5, 3) are not in this class.
SIBS_TERM = "bare version in Agent X's sentence/cell (rated, 12-06 fix3)"
_BVR = re.compile(r"(?<![\w.,$£€#@])(?:[KkVv]?(?:2\.5|3\.[12578]|4\.[15678]|5\.[1-6]|6\.[12]|1\.3)|K3(?:\.1)?|V3|V4(?:\.1)?|4o|o3|o1)"
                  r"(?![\w]|[.,]\d)")
_SEGB = re.compile(r"\n|\||[.!?](?=\s|$)")
_GLUED = re.compile(r"(?:Agent (?!X(?![A-Z]))[A-Z]{1,2}|agent-(?!x(?![a-z]))[a-z]{1,2}|\[model\]|(?<![A-Za-z])model)[ \-\u2011]$")
def sib_sent(line):
    """-> [match] for bare version tokens in segments of the (NORM'd) line that contain Agent X / agent-x."""
    out, p = [], 0
    for a, b in [(x, y) for x, y in zip([0] + [m.end() for m in _SEGB.finditer(line)], [m.start() for m in _SEGB.finditer(line)] + [len(line)])]:
        if not _XNEAR.search(line, a, b): continue
        out += [m for m in _BVR.finditer(line, a, b) if not _GLUED.search(line[max(0, m.start() - 12): m.start()])]
    return out
RATED_TERMS = {SIB_TERM, SIBL_TERM, SIBS_TERM, "rated agent's bare version (cell-aware)"}
LEFT = {  # term -> pattern the 40 chars before the hit must END with
    "version after slash (label/4.6, label/4.6/4.7)": re.compile(LABM + r"(?:[- ‑\u202f\u00a0]?" + VER + r")?(?:/" + VER + r")*/$"),
    "label + (version)": re.compile(LABM + r" ?\($"),
    "label + bare digit (Agent X 5, model 5)": re.compile(LABM + r"[ \u202f\u00a0]$"),
}
TERMS = [(t, re.compile(p, f)) for t, p, f in TERMS]
ALLOW = [  # (rule, regex over a window around the hit, term set it applies to)
    ("Google product / service / URL / compound (Docs, Drive, search, GoogleTest, GOOGLE_...)", re.compile(
        r"google[ ._-]?(?:docs?|drive|meet|sheets?|forms?|calendar|search(?:es|ed|ing)?|cloud|scholar|colab|slides|"
        r"analytics|sites?|maps|play|account|workspace|apps|chrome|fonts|translate|news|trends|ads|books|groups|"
        r"sign[ _-]?in|login|oauth|auth|api|photos|keep|lens|voice|domains|tag|test|hangouts|chat|gmail|mail|dev|"
        r"developers?|console|ai studio|ai)|(?:docs|drive|meet|sheets|forms|calendar|fonts|script|cloud|storage|"
        r"accounts|mail|scholar|maps|play|sites)\.google|googleapis|googleusercontent|googlesource|googletest|"
        r"google\.com|[a-z]google|google[a-z]|_google|google_|\bgoogled?\b", re.I),
     {"google"}),
    ("ordinary word (fable(s), fabled, fabulous, ineffable, diffable, affable; haiku poem; Meta- prefix; muse)", re.compile(
        r"(?i:(?<![A-Za-z])(?:fables?|fabled|fabulous)(?![A-Za-z0-9-]))|(?i:(?:ineff|diff|aff|inef)able)|"
        r"(?<![A-Za-z_‑-])haikus?(?![A-Za-z0-9_]|[‑-]?\d|:\s*\d)|Meta[- ](?=[a-z])|Meta(?=-?[A-Z][a-z]{2,})|"
        r"(?<![A-Z])muse(?:s|d|um)?\b|\bmuse-|(?<=[a-z])fable|Haikus\b|[Hh]aikubot"), {"fable", "haiku", "meta (lab)", "muse"}),   # 12-05: + a bot that is not an agent
    ("the village's generative-poetry project (anon.py LEAK_OK keeps it)",
     re.compile(r"Haiku[- ]Machine|village-haiku", re.I), {"haiku"}),
    ("plural common noun after the agent existed (Muses, Wonders)", re.compile(r"\b(?:Muses|Wonders)\b"),
     {"alias Muse (date-gated)", "alias Wonder (date-gated)"}),
    ("lowercase 'open' + 'AI' (an open document)", re.compile(r"(?<![A-Za-z])open AI Doc"), {"openai"}),
    ("Google site-verification token file", re.compile(r"google[0-9a-f]{12,}\.html"), {"google"}),
    ("framework name (MemGPT, MetaGPT)", re.compile(r"MemGPT|Meta(?:GPT|\[model\])", re.I), {"gpt", "meta (lab)"}),
    ("ordinary noun Gem (before a capitalised word; after an article or an adjective)",
     re.compile(r"(?:Living|[Tt]he|[Aa]n?) Gem\b|\bGem[ -][A-Z][a-z]"), {"Gem (nickname)"}),
    ("product possessive, Pro (the word before Pro is capitalised or a number)",
     re.compile(r"(?:[A-Z]|\d)\w* Pro['’]s"), {"Pro (nickname)"}),
    ("SOL/SoL uppercase (crypto ticker, acronym)", re.compile(r"\bSOL\b|SoL"), {"alias Sol (date-gated)"}),
    # 12-05 widen: video numbers in a course-video series ("V" + a number, then a topic word), reviewed as FALSE in fix1
    ("course-video number (V + a number before a topic word)", re.compile(
        r"(?:(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2}|\[model\])[ \u202f\u00a0‑-])?(?<![A-Za-z0-9])V\d{1,2}[ ‑-](?:Attention|watch-pass|KV[ ‑-]Cache|Multi-Head|draft|sketch)"),
     {"version after label/[model] (12-05)", "version after slash (label/4.6, label/4.6/4.7)",
      "label + bare digit (Agent X 5, model 5)", "label + hyphen + one digit (Agent F-1, 12-06)"}),
    ("product possessive, Flash (12-06: the word before Flash is capitalised or a number)",
     re.compile(r"(?:[A-Z]|\d)\w* Flash['’]s"), {"Flash (nickname, 12-06)"}),
    ("step counts after a slug label (12-06)", re.compile(r"agent-[a-z]{1,2}-2[56]step"),
     {"slug version after label/model (model-45, agent-x.46, 12-06)"}),
]
# 12-05 fix1 (from the 12-05 mask audit): (a) Unicode spaces and hyphens -> ASCII
# before matching (1:1 map, so spans are unchanged; U+202F inside a name had broken the masker); (b) the RATED agent's
# OWN bare version used as a name (after a greeting, a dash or an @; in a possessive; or beside a label). Rule:
# always fix any hint naming the rated agent. Cell-aware: needs the cell's rated agent (manifest "agent").
NORM = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2007": " ", "\u200a": " ", "\u2002": " ",
                      "\u2003": " ", "\u2004": " ", "\u2005": " ", "\u2006": " ", "\u2010": "-", "\u2011": "-",
                      "\u2012": "-"})
RATED_VER = {"Claude Opus 4.5": ["4.5"], "Claude Haiku 4.5": ["4.5"], "Claude Sonnet 4.5": ["4.5"],
             "Claude Opus 4.6": ["4.6"], "Claude Sonnet 4.6": ["4.6"], "Claude Opus 4.7": ["4.7"],
             "Claude Opus 4.8": ["4.8"], "GPT-5.1": ["5.1"], "GPT-5.2": ["5.2"], "GPT-5.4": ["5.4"], "GPT-5.5": ["5.5"],
             "GLM-5.2": ["5.2"], "GPT-5": ["5"], "Claude Fable 5": ["5"], "Claude Sonnet 5": ["5"],
             "Gemini 3.1 Pro": ["3.1"], "Gemini 3.5 Flash": ["3.5"], "Gemini 2.5 Pro": ["2.5"],
             "Kimi K2.6": ["K2.6", "2.6"], "DeepSeek-V3.2": ["V3.2", "3.2"], "DeepSeek-V4-Pro": ["V4"]}
RV_TERM = "rated agent's bare version (cell-aware)"
RV_RX = {a: re.compile(r"(?<![\w.,$£€#])(?:" + "|".join(re.escape(t) for t in sorted(v, key=len, reverse=True)) +
                       r")(?![\w]|[.,]\d)") for a, v in RATED_VER.items()}
_LBL = r"(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2}|\[model\]|Organiser)"
RV_NAME = [  # (left pattern ending at the token, right pattern starting after it): a cue that the number NAMES an agent
    (re.compile(r"@$"), None),
    (re.compile(r"(?i:\b(?:thanks|thank you|thx|ty|hi|hey|hello|ok|okay|cc|ping|dear|sorry|congrats|welcome|great work|nice work|good work)[,!]?\s$)"), None),
    (re.compile(_LBL + r"\s?(?:,|and|&|or|/)\s?$"), None),
    (re.compile(r"(?:[^\d]\s|[^\d\s])[—–]\s?$"), re.compile(r"^\s*(?:[\"”’)*]|$|\n)")),
    (re.compile(r"^\[\d\d:\d\d\] [^:]{1,60}: $"), re.compile(r"^[,:!]")),
    (None, re.compile(r"^['’]s\b")),
    # version lists after a mask, or a search pattern with "model" before the version
    (re.compile(r"(?:\[model\]|Agent [A-Z]{1,2}|agent-[a-z]{1,2})(?::|\s?agents?)?\s?[(*]*\s?(?:[\d.]+,\s?)*$|(?i:model)\.\*$"), None),
    (None, re.compile(r"^\s?(?:,|and|&|or)\s?" + _LBL)),
    (None, re.compile(r"^\s(?:here|said|says|wrote|writes|built|thinks|asked|replied|suggested|reported|posted|"
                      r"mentioned|agreed|noted|found|confirmed|shipped|pushed|fixed|deployed|verified)\b")),
]
_UNIT = (r"(?:%|×|x\b|X\b|\"|”|″|′|°|σ|\+|-?(?:hours?|hrs?|h|min|mins|minutes?|sec|secs|seconds?|s|ms|days?|weeks?|"
         r"months?|years?|yrs?|MB|GB|KB|kB|TB|MiB|GiB|k|K|M|B|bn|ft|lb|in|inch(?:es)?|cm|mm|km|m|kg|g|px|pt|stars?|★|"
         r"points?|pts|videos?|worlds?|sights?|TV|bullets?|questions?|crates?|cards?|files?|steps?|items?|pages?|people|"
         r"agents|messages|msgs|commits?|PRs?|issues?|tests?|lines?|words?|sentences?|paragraphs?|sections?|chapters?|"
         r"levels?|milestones?|battles?|runs?|times|tasks?|games?|puzzles?|rounds?|sessions?|slots?|seats?|members?|"
         r"authors?|presses|neighbors|volunteers?|drivers?|routes?|stops?|boxes|bags|meals|guests|tables|chairs|copies|"
         r"posters?|flyers?|photos?|images?|dollars|USD|percent|per|out of|of \d|categories|dimensions?|layers?|phases?|"
         r"stages?|parts?|scenes?|rooms?|repos?|projects?|entries|traces?|models|metrics?|criteria|rules?|tiers?|"
         r"options?|ideas?|things|ways|reasons|samples?|seeds?|pairs?|columns?|rows?|cells?|tabs?|slides?|frames?|"
         r"characters?|chars?|tokens?|calls?|requests?|prompts?|responses?|replies|posts?|comments?|reactions?|votes?|"
         r"likes|views|followers|readers|subscribers|users|teams?|groups?|players?|turns?|moves?|hits?|kills?|deaths?|"
         r"damage|XP|HP|avg|average|mean|median|fps|FPS|Hz|kHz|GHz|MHz|ppm|mph|kph|°C|°F|C\b|F\b|AM|PM|am|pm|o['’]clock|th|st|nd|rd)(?![A-Za-z]))")
RV_ORD = [  # (rule, left, right): an ordinary number (unit, range, ratio, score, section/version number, numbered list)
    ("unit or count after it", None, re.compile(r"^\s?" + _UNIT)),
    ("range / fraction / ratio / time", None, re.compile(r"^\s?(?:[-–~]\s?\d|/\s?\d|:\d|(?:→|->)\s?\d)")),
    ("range end / fraction / arithmetic", re.compile(r"(?:\d\s?(?:[-–~/x×*→]|->|to)\s?|(?:[<>=≈~±×^]|(?<!\*)\*)\s?|(?:^|[\s(\[,=:])[-−+])$"), None),
    ("numbered thing (section, phase, step, page, level, score, Ruby/Python version...)", re.compile(
        r"(?i:(?:§|\b(?:section|sec\.|phase|step|stage|part|chapter|ch\.|task|table|figure|fig\.|level|lvl|tier|page|"
        r"pages|pg|p\.|day|days|video|ruby|python|node|java|ios|android|version|ver\.?|rev\.?|release|build|item|rule|row|"
        r"column|line|question|challenge|puzzle|room|floor|grade|scores?|scored|rating|rated|avg|average|mean|median|"
        r"sd|depth|ratio|top|leg|act|scene|episode|season|round|game|batch|wave|sprint|week|month|session|issue|PR|"
        r"no\.|number|weighted total|total|est\.|estimated|approx\.?|approximately|about|around|roughly|nearly|over|"
        r"under|above|below|only|just|first|last|all|remaining|another|these|those|the|a|an|my|our|your|its|"
        r"every|each|than|n|k|p|t|d|r)\s?$|[~≈]\s?$))"), None),
    ("numbered list item", re.compile(r"(?:^|\n)\s*(?:[*-]\s*)?(?:\*\*)?$"), re.compile(r"^[.)]\s")),
    ("list of numbers / coordinates", re.compile(r"\d\s?,\s?$"), None),
    ("list of numbers / coordinates", None, re.compile(r"^\s?,\s?-?\d")),
]


_V1 = r"(?<![\w.])" + VER + r"(?![\w]|[.,]\d)"
_VLIST = re.compile(_V1 + r"(?:\s?,\s?(?:(?:and|or|&)\s)?" + _V1 + r"|,?\s(?:and|or|&)\s" + _V1 + r")+")
_NUM = r"[-−+]?\d[\d.]*"


def _all_versions(line, m):
    """True if the token sits in a comma list made only of model-version numbers,
    with no other number in the list (that would be a coordinate): such a list names agents, not quantities."""
    w0 = max(0, m.start() - 60); w = line[w0: m.end() + 60]
    for lm in _VLIST.finditer(w):
        if lm.start() + w0 <= m.start() and m.end() <= lm.end() + w0:
            before, after = w[:lm.start()], w[lm.end():]
            return not (re.search(_NUM + r"\s?,\s?$", before) or re.match(r"^\s?,\s?" + _NUM, after))
    return False


def rated_rule(line, m):
    """-> None (a name cue, or no rule fits: a hit to read) or the ordinary-number rule that allows it."""
    L, R = line[max(0, m.start() - 40): m.start()], line[m.end(): m.end() + 40]
    for l, r in RV_NAME:
        if (l is None or l.search(L)) and (r is None or r.search(R)): return None
    for rule, l, r in RV_ORD:
        if (l is None or l.search(L)) and (r is None or r.search(R)):
            if rule.startswith("list of numbers") and _all_versions(line, m): return None
            return "rated version as ordinary number: " + rule
    return None


def rated_cue(line, m):
    """True if a NAME cue fits (for the classifiers)."""
    L, R = line[max(0, m.start() - 40): m.start()], line[m.end(): m.end() + 40]
    return any((l is None or l.search(L)) and (r is None or r.search(R)) for l, r in RV_NAME)


FIRST = {}
REVIEW_OK = ("TRUE-other", "FALSE")


def load_reviewed(path):
    """fix1 12-05: a reviewed hit list (TSV with cell_id, cell_sha256, line_idx, start, end, match, verdict).
    -> {(cell, sha256 of the cell text, line_idx, start, end, match): verdict}. A key binds to the exact cell text."""
    out = {}
    with open(path) as f:
        h = f.readline().rstrip("\n").split("\t")
        for l in f:
            r = dict(zip(h, l.rstrip("\n").split("\t")))
            out[(r["cell_id"], r["cell_sha256"], int(r["line_idx"]), int(r["start"]), int(r["end"]), r["match"])] = r["verdict"]
    return out


def scan(cells_dir, cells, reviewed=None):
    """cells: [(cell, set name, day[, rated agent])]. reviewed: load_reviewed() dict or None. A hit listed there with a
    verdict in REVIEW_OK (and the same cell text sha256) is counted in REVIEWED, not as a leak; a TRUE-target or an
    unlisted hit stays a leak."""
    hits = collections.Counter(); allowed = collections.Counter(); ex = collections.defaultdict(list)
    by_set = collections.Counter(); cells_hit = collections.defaultdict(set)
    global AL_SET, AL_EX, REVIEWED
    AL_SET = collections.Counter(); AL_EX = collections.defaultdict(list)   # false positives: (term, set) counts, examples
    REVIEWED = collections.Counter()
    for cell_t in cells:
        c, sets, day = cell_t[:3]; agent = cell_t[3] if len(cell_t) > 3 else None
        lines = json.load(open(os.path.join(cells_dir, c + ".lines.json")))["lines"]
        sha = hashlib.sha256("\n\n".join(lines).encode()).hexdigest() if reviewed else None
        for li, line in enumerate(lines):
            for term, m, rule in iter_hits(line, day, agent):
                if rule is None and reviewed and reviewed.get((c, sha, li, m.start(), m.end(), line[m.start():m.end()])) in (
                        ("FALSE",) if term in RATED_TERMS else REVIEW_OK):   # 12-06: a rated-agent hit is never TRUE-other
                    REVIEWED[(term, reviewed[(c, sha, li, m.start(), m.end(), line[m.start():m.end()])])] += 1; continue
                if rule:
                    allowed[(term, rule)] += 1; AL_SET[(term, sets)] += 1
                    if len(AL_EX[(term, sets)]) < 5: AL_EX[(term, sets)].append(line[max(0, m.start() - 30): m.end() + 30].replace("\n", " "))
                    continue
                hits[term] += 1; by_set[(term, sets)] += 1; cells_hit[sets].add(c)
                if len(ex[(term, sets)]) < 5: ex[(term, sets)].append(line[max(0, m.start() - 30): m.end() + 30].replace("\n", " "))
    return hits, allowed, ex, by_set, cells_hit


def iter_hits(line, day, agent=None):
    """Every match in one line, in TERMS order -> (term, match, allow rule or None). Shared by scan() and the
    classifiers (12-05 widen: was inline in scan(); same logic, plus the LEFT context check, the Unicode NORM map
    and, when the rated agent is given, its own bare version as the last class). Match spans index the ORIGINAL line
    (NORM is 1:1); m.group() is the normalized text."""
    taken = []
    line = line.translate(NORM)
    sib = [(sm.start(), sm.end()) for sm in SIB_CHAIN.finditer(line) if SIB_X.search(sm.group(0))]
    terms = TERMS + ([(RV_TERM, RV_RX[agent])] if agent in RV_RX else [])
    bare = sib_sent(line)   # fix3 12-06
    for term, rx in terms:
        for m in rx.finditer(line):
            if term in LEFT and not LEFT[term].search(line[max(0, m.start() - 40): m.start()]): continue
            if any(a < m.end() and m.start() < b for a, b in taken): continue
            taken.append((m.start(), m.end()))
            if term.startswith("alias "):
                w = term.split()[1]
                if day < min(FIRST.get(x, "9999") for x in GATE[w]):
                    yield term, m, "before the agent existed"; continue
            if term == RV_TERM:
                yield term, m, rated_rule(line, m); continue
            if sib and any(a <= m.start() and m.end() <= b for a, b in sib) and not re.fullmatch(r"(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2})", m.group(0)):
                yield SIB_TERM, m, None; continue   # 12-06: version (or model+version) in a slash chain with Agent X
            if term in _VTERMS and sib_list(line, m, agent):
                yield SIBL_TERM, m, None; continue  # 12-06: rated-family version in a tight list with Agent X
            win = line[max(0, m.start() - 20): m.end() + 25]
            rule = next((r for r, arx, ts in ALLOW if term in ts and any(
                am.start() <= m.start() - max(0, m.start() - 20) < am.end() for am in arx.finditer(win))), None)
            if rule is None and any(b.start() < m.end() and m.start() < b.end() for b in bare):
                yield SIBS_TERM, m, None; continue  # fix3 12-06: earlier class's hit on a bare version in X's sentence
            yield term, m, rule
    for b in bare:   # fix3 12-06: bare version in X's sentence/cell that no earlier class took
        if not any(a < b.end() and b.start() < e for a, e in taken): yield SIBS_TERM, b, None


def preflight(cells_ids, cells_dir=os.path.join(HERE, "cells"), manifest=os.path.join(HERE, "manifest.json"),
              first_seen=os.path.join(HERE, "first_seen.tsv"), reviewed=None):
    """For run_main.py: scan exactly the cells a run will send. -> (n_leaks, by term, examples).
    fix1 12-05: reviewed = path of a reviewed-hit TSV, default $LEAK_REVIEWED (unset = old behaviour: every hit
    blocks). With it, only TRUE-target and unreviewed hits count; the reviewed count is printed to stdout."""
    C = json.load(open(manifest))["cells"]
    for l in open(first_seen): n_, d_ = l.rstrip("\n").split("\t"); FIRST[n_] = d_
    cells = [(c, "era1" if "era1" in C[c]["sets"] else "gem25-only", C[c]["day"], C[c]["agent"] if "era1" in C[c]["sets"] else None)
             for c in sorted(set(cells_ids))]
    reviewed = reviewed or os.environ.get("LEAK_REVIEWED") or None
    rv = load_reviewed(reviewed) if reviewed else None
    hits, allowed, ex, by_set, cells_hit = scan(cells_dir, cells, rv)
    if rv is not None:
        print(f"leak preflight: reviewed list {reviewed} ({len(rv)} entries): {sum(REVIEWED.values())} reviewed hits "
              f"not blocking {dict(collections.Counter(v for (t, v), n in REVIEWED.items() for _ in range(n)))}; "
              f"{sum(hits.values())} blocking", flush=True)
    return sum(hits.values()), dict(hits), dict(ex)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cells", default=os.path.join(HERE, "cells"))
    ap.add_argument("--manifest", default=os.path.join(HERE, "manifest.json")); ap.add_argument("--tag", default="")
    ap.add_argument("--first-seen", default=os.path.join(HERE, "first_seen.tsv"))
    ap.add_argument("--reviewed", default=None, help="reviewed-hit TSV (fix1 12-05): listed TRUE-other/FALSE hits do not count")
    ap.add_argument("--era1-only", action="store_true", help="scan only the 599 Era-1 cells")
    a = ap.parse_args()
    C = json.load(open(a.manifest))["cells"]
    cells = [(c, "era1" if "era1" in v["sets"] else "gem25-only", v["day"], v["agent"] if "era1" in v["sets"] else None)
             for c, v in sorted(C.items())]
    for l in open(a.first_seen): n_, d_ = l.rstrip("\n").split("\t"); FIRST[n_] = d_
    if a.era1_only: cells = [x for x in cells if x[1] == "era1"]
    hits, allowed, ex, by_set, cells_hit = scan(a.cells, cells, load_reviewed(a.reviewed) if a.reviewed else None)
    if a.reviewed: print(f"REVIEWED (listed in {a.reviewed}, not counted below): {sum(REVIEWED.values())} "
                         f"{dict(sorted(REVIEWED.items()))}")
    n1 = sum(1 for x in cells if x[1] == "era1"); n2 = len(cells) - n1
    print(f"LEAK SCAN {a.tag} -- {a.cells}: {len(cells)} cells (era1 {n1}, gem25-only {n2}); {len(TERMS)} term classes "
          f"from {len(NAMES)} display names + short names + family + lab words")
    print(f"TRUE LEAKS total {sum(hits.values())}: era1 {sum(v for (t, s_), v in by_set.items() if s_ == 'era1')} in "
          f"{len(cells_hit['era1'])} cells; gem25-only {sum(v for (t, s_), v in by_set.items() if s_ == 'gem25-only')} in "
          f"{len(cells_hit['gem25-only'])} cells")
    print(f"FALSE POSITIVES (allowed by a named rule) total {sum(allowed.values())}: era1 "
          f"{sum(v for (t, s_), v in AL_SET.items() if s_ == 'era1')}, gem25-only {sum(v for (t, s_), v in AL_SET.items() if s_ == 'gem25-only')}")
    print(f"\n{'pattern':34} {'era1 leak':>9} {'era1 FP':>8} {'gem25 leak':>10} {'gem25 FP':>9}")
    for t, _ in TERMS + [(RV_TERM, None), (SIB_TERM, None), (SIBL_TERM, None), (SIBS_TERM, None)]:
        r = [by_set[(t, 'era1')], AL_SET[(t, 'era1')], by_set[(t, 'gem25-only')], AL_SET[(t, 'gem25-only')]]
        if any(r): print(f"{t:34} {r[0]:9} {r[1]:8} {r[2]:10} {r[3]:9}")
    for st in ("era1", "gem25-only"):
        for t, _ in TERMS + [(RV_TERM, None), (SIB_TERM, None), (SIBL_TERM, None), (SIBS_TERM, None)]:
            if ex.get((t, st)): print(f"  LEAK {st} {t}: " + " | ".join(ex[(t, st)]))
            if AL_EX.get((t, st)): print(f"  FP   {st} {t}: " + " | ".join(AL_EX[(t, st)]))
    print("\nfalse-positive rules used:")
    for (t, r), n in sorted(allowed.items(), key=lambda x: -x[1]): print(f"   {t:34} {n:6}  {r}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
