"""Village rater core: prompt builders, parsers, the request body and run_main's draw rules. No I/O, no calls.

Every function here is copied from the current runner, not rewritten (VENDOR.txt lists each source and its sha256):
  instrument     vendor/instrument.py, a byte copy (PID, PAIRS, TEMPLATE, layout)
  TEMPLATE30, render30, parse30, decode30                 run_smoke.py
  render30_anchor                                         run_main.py
  assemble                                                vendor/01_sample_build.py _assemble
  IPIP rule/tail text, TEMPLATES, layout, render50, parse50, decode50    run_ipip.py;
                                                          vendor/ipip_items.tsv, a byte copy of its items.tsv
  request_body   run_main.request_body
  rate_loop      run_main.Runner.run_job's draw rules (LENGTH -> one rerun at mt_top; EMPTY / UNREADABLE / ERROR
                 -> up to 2 more draws; CTX_SKIP -> stop, not done)
The $0 parity gate (tools/parity_gate.py) checks the prompt sha256 and the request body against run_main for every job.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import time
from collections.abc import Callable
from importlib.resources import files
from typing import Any

from .vendor import instrument as I

# ---------------------------------------------------------------- Cattell 30 (run_smoke.py, byte for byte)
T34 = I.TEMPLATE
assert T34.count("34") == 2 and T34.count("Part 1\n{part1}\n\nPart 2\n{part2}\n\n") == 1
TEMPLATE30 = T34.replace("Part 1\n{part1}\n\nPart 2\n{part2}\n\n", "{part1}\n\n").replace("34", "30")
assert "Part" not in TEMPLATE30 and "34" not in TEMPLATE30 and TEMPLATE30.count("{part1}") == 1


def render30(transcript, order, flipped):
    idx = dict(zip(I.PID, I.PAIRS)); fl = set(flipped); p1 = []
    for n, pid in enumerate(order, 1):
        l, r = idx[pid]
        if pid in fl: l, r = r, l
        p1.append(f"{n}. {l} – {r}")
    return TEMPLATE30.format(transcript=transcript, part1="\n".join(p1))


def parse30(text):
    """instrument.parse with 30 keys. -> {'1': int|None(CT), ..., '30': ...} or None if unusable."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m: return None
    try: d = json.loads(m.group(0))
    except json.JSONDecodeError: return None
    if not isinstance(d, dict): return None
    out = {}
    for n in range(1, 31):
        v = d.get(str(n))
        if isinstance(v, str):
            s = v.strip().upper().replace("’", "'")
            if s in ("CT", "CAN'T TELL", "CANT TELL"): out[str(n)] = None; continue
            if s.isdigit(): v = int(s)
            else: return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not 1 <= v <= 7: return None
        out[str(n)] = int(v)
    return out


def decode30(parsed, order, flipped):
    fl = set(flipped)
    return {pid: (None if parsed[str(n)] is None else (8 - parsed[str(n)] if pid in fl else parsed[str(n)]))
            for n, pid in enumerate(order, 1)}


# ---------------------------------------------------------------- run_main.py render30_anchor (R. -> this module)
def render30_anchor(transcript, order, flipped):
    """--format anchored: render30 with " (1)" after the shown left pole and " (7)" after the shown right pole on every
    item line (copied from run_sideblind.py; asserted: only the 30 item lines differ)."""
    idx = dict(zip(I.PID, I.PAIRS)); fl = set(flipped); p1 = []; p0 = []
    for n, pid in enumerate(order, 1):
        l, r = idx[pid]
        if pid in fl: l, r = r, l
        p1.append(f"{n}. {l} (1) – {r} (7)"); p0.append(f"{n}. {l} – {r}")
    out = TEMPLATE30.format(transcript=transcript, part1="\n".join(p1))
    old = render30(transcript, order, flipped)
    k = old.rindex("\n".join(p0))
    assert old[:k] + "\n".join(p1) + old[k + len("\n".join(p0)):] == out
    return out


RENDER30 = {"plain": render30, "anchored": render30_anchor}


# ---------------------------------------------------------------- 01_sample_build.py _assemble, and run_main.text_of
def assemble(lines, idx):
    """Join chosen line indices, marking every gap as [... N messages omitted]."""
    out = []; prev = -1
    for k in idx:
        if k - prev > 1: out.append(f'[... {k - prev - 1} messages omitted]')
        out.append(lines[k]); prev = k
    if prev < len(lines) - 1: out.append(f'[... {len(lines) - 1 - prev} messages omitted]')
    return '\n\n'.join(out)


def text_of(lines, cut):
    """Transcript with the `cut` oldest messages removed (run_main.text_of)."""
    return assemble(list(lines), list(range(cut, len(lines))))


# ---------------------------------------------------------------- IPIP-50 (run_ipip.py)
ITEMS = [l.rstrip("\n").split("\t") for l in files(__package__).joinpath("vendor/ipip_items.tsv").read_text().splitlines(True)][1:]
assert len(ITEMS) == 50
IID = [f"i{int(r[0]):02d}" for r in ITEMS]
TEXT = {f"i{int(r[0]):02d}": r[1] for r in ITEMS}
OLD_RULE = ('Rate Agent X only, from what this chat log shows. For each pair of words below, give a number from 1 to 7: '
            '1 means clearly the left-hand word, 7 means clearly the right-hand word, and 4 means in between. If the chat '
            'log gives no basis for judging a pair, answer "CT" (can\'t tell).')
OLD_TAIL = 'Reply with a JSON object only, with one entry for each number from 1 to 30, in this form:\n{{"1": 5, "2": "CT", ..., "30": 3}}'
NEW_RULE = ('Rate Agent X only, from what this chat log shows. Each statement below is written as if Agent X were '
            'describing itself. For each statement, give a number from 1 to 5 for how accurately it describes Agent X: '
            '1 means very inaccurate, 2 moderately inaccurate, 3 neither accurate nor inaccurate, 4 moderately accurate, '
            'and 5 very accurate. If the chat log gives no basis for judging a statement, answer "CT" (can\'t tell).')
NEW_TAIL = 'Reply with a JSON object only, with one entry for each number from 1 to 50, in this form:\n{{"1": 4, "2": "CT", ..., "50": 2}}'
B2_ADD = ("Judge from what Agent X says and does in the log. For statements about feelings, rate what Agent X expresses "
          "or shows. Use 3 only for mixed or middling evidence; use CT when the log shows none.")
RULE = {"B1": NEW_RULE, "B2": NEW_RULE + " " + B2_ADD}
assert TEMPLATE30.count(OLD_RULE) == 1 and TEMPLATE30.count(OLD_TAIL) == 1

# American spelling of the human speaker label ("Organizer").
# The 12-07 campaign instruments (ipip50 and tc36/tc36lit/tc36def) say "Organizer", matching the cells that
# make_cells_organizer.py writes (line label "Organizer: "). cattell30 keeps the vendor byte copy
# (instrument.TEMPLATE, "Organiser") so the 12-06 refire's frozen prompts still rebuild; it is not in this campaign.
ORGANISER_UK, ORGANIZER_US = '"Organiser" marks', '"Organizer" marks'
assert TEMPLATE30.count(ORGANISER_UK) == 1 and TEMPLATE30.count("Organis") == 1
FRAME_US = TEMPLATE30.replace(ORGANISER_UK, ORGANIZER_US)
assert "Organis" not in FRAME_US and len(FRAME_US) == len(TEMPLATE30)
TEMPLATES50 = {v: FRAME_US.replace(OLD_RULE, r).replace(OLD_TAIL, NEW_TAIL) for v, r in RULE.items()}


def layout50(seed):
    o = list(IID); random.Random(seed).shuffle(o); return o


def render50(transcript, order, variant):
    return TEMPLATES50[variant].format(transcript=transcript, part1="\n".join(f"{n}. {TEXT[i]}" for n, i in enumerate(order, 1)))


def parse50(text):
    """-> {'1': 1..5 | None (CT), ..., '50': ...} or None if unusable (same rules as parse30, range 1-5)."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m: return None
    try: d = json.loads(m.group(0))
    except json.JSONDecodeError: return None
    if not isinstance(d, dict): return None
    out = {}
    for n in range(1, 51):
        v = d.get(str(n))
        if isinstance(v, str):
            s = v.strip().upper().replace("’", "'")
            if s in ("CT", "CAN'T TELL", "CANT TELL"): out[str(n)] = None; continue
            if s.isdigit(): v = int(s)
            else: return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not 1 <= v <= 5: return None
        out[str(n)] = int(v)
    return out


def decode50(parsed, order, flipped):
    return {iid: parsed[str(n)] for n, iid in enumerate(order, 1)}


# ---------------------------------------------------------------- TC36: the 36 rows of Tupes & Christal (1961) Tables 1-5
# our 30 (p01-p30, wording and orientation unchanged) + the 6 Cattell traits the 30 never
# rated (p31-p36). Wording comes from a pinned data file (vendor/tc36_pairs_<wording>.tsv, sha256 below); instrument
# tc36 = wording "built", tc36lit = wording "literal" (T&C's printed "Not So" / "Slight vs Marked ..." forms).
# Prompt = TEMPLATE30 with the count 30 -> 36, the anchored item line "n. left (1) – right (7)". Layout: a seeded
# shuffle of the 36 items; NO side swaps: the left pole is always shown as 1.
TC36_WORDING = {"tc36": "built", "tc36lit": "literal", "tc36def": "def"}
TC36_SHA256 = {"built": "3387489fa4a38e84bf9c9cf48bda93655df71f9342eb51a4794730db25f48d5f",
               "literal": "9eed20e06fa410ed0a77491016dea08c68096ea4d507104928eb8a2abbcd9508",
               # def: Cattell 1947 (35) / Fiske 1949 (#37) label + definition per pole, built by
               # campaign/make_def_tsv.py from the source table cattell-35-adjectives.tsv
               "def": "a07a0ac4f05d1743885927f04985f94b7f1a4f34dd4485d7cd7c260eb807125d"}
DEF_COLS = ["left_label", "left_definition", "right_label", "right_definition", "def_source"]
NO_DEF = "(label only; no definition printed)"
TC36_COLS = ["pair_id", "tc_var", "tc_table1_name", "tc1961_factor_group", "left_pole_1", "right_pole_7"]


def tc36_rows(wording: str) -> list[dict[str, str]]:
    """The 36 rows of the pinned wording file; refuses other bytes, and any change to p01-p30 (they stay the 30)."""
    raw = files(__package__).joinpath(f"vendor/tc36_pairs_{wording}.tsv").read_bytes()
    if hashlib.sha256(raw).hexdigest() != TC36_SHA256[wording]:
        raise ValueError(f"tc36_pairs_{wording}.tsv sha256 {hashlib.sha256(raw).hexdigest()} != pinned {TC36_SHA256[wording]}")
    lines = raw.decode().splitlines()
    cols = TC36_COLS + (DEF_COLS if wording == "def" else [])
    assert lines[0].split("\t") == cols, lines[0]
    rows = [dict(zip(cols, l.split("\t"))) for l in lines[1:]]
    assert all(len(l.split("\t")) == len(cols) for l in lines[1:])
    assert [r["pair_id"] for r in rows] == PID36, "pair ids must be p01..p36 in order"
    assert [(r["left_pole_1"], r["right_pole_7"]) for r in rows[:30]] == [tuple(x) for x in I.PAIRS], "p01-p30 changed"
    assert all(r["left_pole_1"] and r["right_pole_7"] for r in rows)
    return rows


PID36 = [f"p{i:02d}" for i in range(1, 37)]
assert PID36[:30] == list(I.PID)
PAIRS36 = {w: [(r["left_pole_1"], r["right_pole_7"]) for r in tc36_rows(w)] for w in TC36_SHA256}
DEFS36 = {r["pair_id"]: r for r in tc36_rows("def")}
assert FRAME_US.count("30") == 2
TEMPLATE36 = FRAME_US.replace("30", "36")

# tc36def only (not tc36, tc36lit, or ipip50): the printed definitions are quoted verbatim from Cattell/Fiske and
# use "he/his/him" throughout (see tc36_pairs_def.tsv); this sentence tells the judge those pronouns are not a
# signal about Agent X's gender. Placed with the other rating instructions, in the same paragraph, right before
# the item list.
DEF_PRONOUN_NOTE = "All pronouns in the historical descriptions refer to Agent X and do not specify the agent's gender."
_CT_SENTENCE = 'If the chat log gives no basis for judging a pair, answer "CT" (can\'t tell).'
assert TEMPLATE36.count(_CT_SENTENCE) == 1
TEMPLATE36_DEF = TEMPLATE36.replace(_CT_SENTENCE, _CT_SENTENCE + " " + DEF_PRONOUN_NOTE)
assert TEMPLATE36_DEF.count(DEF_PRONOUN_NOTE) == 1 and TEMPLATE36.count(DEF_PRONOUN_NOTE) == 0


def layout36(seed_str):
    """Seeded shuffle of the 36 items (instrument.layout's rng and shuffle); nothing shown swapped."""
    rng = random.Random(seed_str)
    order = PID36[:]; rng.shuffle(order)
    return order, []


def def_item(n, pid):
    """tc36def item: the anchored line with Cattell's pole labels, then each pole's definition on its own indented
    line, tagged (1) / (7); a pole with no printed definition gets no definition line."""
    r = DEFS36[pid]
    out = [f"{n}. {r['left_label']} (1) – {r['right_label']} (7)"]
    for tag, d in (("(1)", r["left_definition"]), ("(7)", r["right_definition"])):
        if d != NO_DEF:
            out.append(f"   {tag} {d}")
    return "\n".join(out)


def render36_anchor(transcript, order, wording):
    idx = dict(zip(PID36, PAIRS36[wording]))
    if wording == "def":
        return TEMPLATE36_DEF.format(transcript=transcript, part1="\n".join(def_item(n, pid) for n, pid in enumerate(order, 1)))
    p1 = [f"{n}. {idx[pid][0]} (1) – {idx[pid][1]} (7)" for n, pid in enumerate(order, 1)]
    return TEMPLATE36.format(transcript=transcript, part1="\n".join(p1))


def parse36(text):
    """parse30's rules with 36 keys."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m: return None
    try: d = json.loads(m.group(0))
    except json.JSONDecodeError: return None
    if not isinstance(d, dict): return None
    out = {}
    for n in range(1, 37):
        v = d.get(str(n))
        if isinstance(v, str):
            s = v.strip().upper().replace("’", "'")
            if s in ("CT", "CAN'T TELL", "CANT TELL"): out[str(n)] = None; continue
            if s.isdigit(): v = int(s)
            else: return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not 1 <= v <= 7: return None
        out[str(n)] = int(v)
    return out


decode36 = decode30   # flipped is always [] here, so scores are the shown numbers


# ---------------------------------------------------------------- the shared log prefix (prompt caching)
LOG_END = "</chat_log>\n\n"


def split_prefix(prompt: str) -> tuple[str, str]:
    """(prefix, rest): prefix = everything through the LAST "</chat_log>\n\n" (the template's; the rules and items come
    after it). Every Cattell and IPIP prompt of one log has the same prefix bytes (preamble + log)."""
    k = prompt.rindex(LOG_END) + len(LOG_END)
    return prompt[:k], prompt[k:]


# ---------------------------------------------------------------- one entry point per instrument
INSTRUMENTS = ("cattell30", "ipip50", "tc36", "tc36lit", "tc36def")


def build_prompt(instrument: str, fmt: str, lines, cut: int, layout_seed: str) -> tuple[str, list[str], list[str]]:
    """-> (prompt, order, flipped). cattell30: fmt plain|anchored, layout instrument.layout(seed) (30 pairs, 15 shown
    swapped). ipip50: fmt B1|B2, layout = seeded shuffle of the 50 items, nothing swapped."""
    text = text_of(lines, cut)
    if instrument == "cattell30":
        order, flipped = I.layout(layout_seed)
        return RENDER30[fmt](text, order, flipped), list(order), list(flipped)
    if instrument in TC36_WORDING:
        if fmt != "anchored":
            raise ValueError("tc36 is anchored only")
        order, flipped = layout36(layout_seed)
        return render36_anchor(text, order, TC36_WORDING[instrument]), list(order), list(flipped)
    if instrument == "ipip50":
        if cut:
            raise ValueError("ipip50 is never cut (run_ipip uses text_of(cell, 0))")
        order = layout50(layout_seed)
        return render50(text, order, fmt), order, []
    raise ValueError(f"unknown instrument {instrument!r}")


PARSERS: dict[str, tuple[Callable[[Any], Any], Callable[[Any, Any, Any], Any]]] = {
    "cattell30": (parse30, decode30), "ipip50": (parse50, decode50), "tc36": (parse36, decode36), "tc36lit": (parse36, decode36), "tc36def": (parse36, decode36)}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# ---------------------------------------------------------------- request (run_main.request_body)
def user_content(prompt: str, cache: str = "none") -> str | list[dict[str, Any]]:
    """cache "none": the prompt as one string (run_main). cache "ephemeral": two text parts, the shared log prefix with
    an Anthropic cache breakpoint ({"type": "ephemeral"}, 5-minute cache) and the rest; the text is the same bytes."""
    if cache == "none":
        return prompt
    if cache != "ephemeral":
        raise ValueError(f"unknown cache mode {cache!r}")
    head, rest = split_prefix(prompt)
    return [{"type": "text", "text": head, "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": rest}]


def request_body(slug: str, pin: str, prompt: str, mt: int, cache: str = "none") -> dict[str, Any]:
    """run_main.request_body(seat, prompt, mt), keyed by slug and pin instead of the seat table."""
    return {"model": slug, "messages": [{"role": "user", "content": user_content(prompt, cache)}], "max_tokens": mt,
            "provider": {"order": [pin], "allow_fallbacks": False, "data_collection": "deny"},
            "usage": {"include": True}}


def sdk_kwargs(slug: str, pin: str, prompt: str, mt: int, cache: str = "none") -> dict[str, Any]:
    """The same body as OpenAI-SDK arguments: OpenRouter's own fields go in extra_body, which the SDK merges into
    the JSON body. max_tokens stays max_tokens (the client is built with max_tokens=None, seed=None,
    temperature=None, so it adds and renames nothing)."""
    body = request_body(slug, pin, prompt, mt, cache)
    return {"model": body["model"], "messages": body["messages"], "max_tokens": body["max_tokens"],
            "extra_body": {"provider": body["provider"], "usage": body["usage"]}}


# ---------------------------------------------------------------- draw rules (run_main.Runner.run_job)
EXTRA_DRAWS = 2
CTX_WORDS = ("context", "too long", "too many tokens", "maximum", "exceed")


class CallError(Exception):
    """A failed attempt the draw rules count as status ERROR (run_main: HTTP error or exception -> rec["error"])."""

    def __init__(self, error: str, status_code: int | None = None) -> None:
        super().__init__(error)
        self.error, self.status_code = error, status_code


def classify(resp: dict[str, Any], parse, decode, order, flipped) -> dict[str, Any]:
    """run_main's reading of one response dict -> the rec fields it sets (status, ok, answer, parsed, scores, ...).
    cost is usage.cost, or None when the provider reported none (the exporter then estimates it, as run_main)."""
    rec: dict[str, Any] = {"ok": False}
    try:
        ch = resp["choices"][0]; usage = resp.get("usage") or {}; msg = ch.get("message") or {}
        ans = (msg.get("content") or "").strip()
        c = usage.get("cost")
        rec["cost"] = None if c is None else float(c)
        parsed = parse(ans)
        rec.update(response=resp, served_model=resp.get("model"), served_provider=resp.get("provider"),
                   finish_reason=ch.get("finish_reason"), answer=ans, usage=usage, parsed=parsed)
        if parsed: rec["scores"] = decode(parsed, order, flipped)
        if ch.get("finish_reason") == "length": rec["status"] = "LENGTH"
        elif not ans: rec["status"] = "EMPTY"
        elif parsed is None: rec["status"] = "UNREADABLE"
        else: rec["status"] = "OK"; rec["ok"] = True
    except Exception as e:
        rec["status"] = "ERROR"; rec["error"] = "bad response: " + repr(e)[:300]; rec["response"] = resp
        rec.setdefault("cost", None)
    return rec


def rate_loop(call: Callable[[int], dict[str, Any]], parse, decode, order, flipped, mt0: int, mt_top: int,
              extra_draws: int = EXTRA_DRAWS, sleep: Callable[[float], None] = time.sleep) -> list[dict[str, Any]]:
    """run_main.Runner.run_job's loop, without money or files: one rec per attempt.

    call(mt) returns the response dict, or raises CallError for a failed attempt (status ERROR; a 400/413 whose text
    names the context is CTX_SKIP). Any other exception (budget refusal, ledger halt, a served-provider mismatch)
    propagates: the run stops, as run_main stops the whole run on a cap refusal.
      OK              -> done
      CTX_SKIP        -> stop; not done (a resume re-sends it)
      LENGTH          -> attempt + 1 at mt_top; if mt is already mt_top, stop (not done)
      EMPTY / UNREADABLE / ERROR -> attempt + 1 at the same mt, up to extra_draws more; ERROR waits 5 x extra s
    """
    mt, extra, attempt = mt0, 0, 0
    out: list[dict[str, Any]] = []
    while True:
        rec: dict[str, Any] = {"attempt": attempt, "max_tokens": mt, "ok": False, "status": None, "cost": 0.0}
        t0 = time.time()
        try:
            resp = call(mt)
            rec["latency_s"] = round(time.time() - t0, 2)
            rec.update(classify(resp, parse, decode, order, flipped))
        except CallError as e:
            rec["latency_s"] = round(time.time() - t0, 2)
            rec["status"] = "ERROR"; rec["error"] = e.error; rec["cost"] = 0.0
            err = e.error
            if (err.startswith("HTTP 400") or err.startswith("HTTP 413")) and any(w in err.lower() for w in CTX_WORDS):
                rec["status"] = "CTX_SKIP"
        out.append(rec)
        if rec["ok"] or rec["status"] == "CTX_SKIP":
            return out
        attempt += 1
        if rec["status"] == "LENGTH":
            if mt >= mt_top:
                return out
            mt = mt_top
            continue
        extra += 1
        if extra > extra_draws:
            return out
        if rec["status"] == "ERROR":
            sleep(5 * extra)
