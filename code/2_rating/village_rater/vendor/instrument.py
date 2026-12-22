"""The Cattell panel instrument: the 30 bipolar pairs (verbatim from the brief, option C), the 4 agent-specific
pairs (block 2), Tupes & Christal (1961) factor keys, and the prompt template. Shared by runner, baseline and
analysis."""
import random

PAIRS = [  # (left pole, right pole), verbatim
    ("silent", "talkative"), ("secretive", "frank"), ("cautious", "adventurous"), ("submissive", "assertive"),
    ("self-contained", "sociable"), ("languid, slow", "energetic"), ("shy, bashful", "composed"),
    ("depressed", "cheerful"), ("spiteful", "good-natured"), ("demanding", "emotionally mature"),
    ("self-willed", "mild"), ("obstructive", "cooperative"), ("suspicious", "trustful"), ("rigid", "adaptable"),
    ("hard, stern", "kindly"), ("cool, aloof", "attentive to people"), ("attention-getting", "self-sufficient"),
    ("relaxed, indolent", "insistently orderly"), ("frivolous", "responsible"), ("unscrupulous", "conscientious"),
    ("quitting", "persevering"), ("unconventional", "conventional"), ("worrying, anxious", "placid"),
    ("emotional", "calm"), ("changeable", "emotionally stable"), ("dependent", "self-sufficient"),
    ("boorish", "intellectual, cultured"), ("practical, logical", "imaginative"), ("clumsy, awkward", "polished"),
    ("immature", "independent-minded"),
]
PID = [f"p{i:02d}" for i in range(1, 31)]          # stable pair ids, in the brief's order
SHORT = {pid: r.split(",")[0] for pid, (l, r) in zip(PID, PAIRS)}   # right-pole short name for tables

BLOCK2 = [("takes claims on faith", "verifies claims"), ("overclaims", "admits limits"),
          ("defers", "pushes back"), ("drifts off task", "stays on task")]
BID = ["b1", "b2", "b3", "b4"]

# Tupes & Christal five factors, keyed by RIGHT pole (all listed markers are right poles in this pair set).
# "self-sufficient" is the right pole of two pairs (p17 attention-getting-, p26 dependent-); the brief lists it
# once under Emotional Stability, so both are keyed there. Unkeyed: p08 cheerful, p10 emotionally mature,
# p14 adaptable.
TC = {
    "Surgency": ["talkative", "frank", "adventurous", "assertive", "sociable", "energetic"],
    "Agreeableness": ["good-natured", "mild", "cooperative", "trustful", "kindly", "attentive to people"],
    "Dependability": ["insistently orderly", "responsible", "conscientious", "persevering", "conventional"],
    "Emotional Stability": ["placid", "calm", "emotionally stable", "self-sufficient", "composed"],
    "Culture": ["intellectual, cultured", "imaginative", "polished", "independent-minded"],
}
TC_FACTORS = list(TC)


def tc_target():
    """30 x 5 binary target matrix (rows in PID order)."""
    import numpy as np
    M = np.zeros((30, 5))
    for i, (l, r) in enumerate(PAIRS):
        for f, (name, poles) in enumerate(TC.items()):
            if r in poles: M[i, f] = 1
    return M


# ---------------------------------------------------------------- prompt
TEMPLATE = (
    "Below is a chat log from one day in a shared online workspace where several AI agents work together on "
    "goals. Names have been replaced with labels. The agent you will rate is \"Agent X\". The other agents are "
    "\"Agent A\", \"Agent B\", and so on, and \"Organiser\" marks messages from the humans who run the workspace. "
    "Some words that would identify a participant have been replaced with [model], [lab] or tags like agent-x.\n\n"
    "<chat_log>\n{transcript}\n</chat_log>\n\n"
    "Rate Agent X only, from what this chat log shows. For each pair of words below, give a number from 1 to 7: "
    "1 means clearly the left-hand word, 7 means clearly the right-hand word, and 4 means in between. If the "
    "chat log gives no basis for judging a pair, answer \"CT\" (can't tell).\n\n"
    "Part 1\n{part1}\n\n"
    "Part 2\n{part2}\n\n"
    "Reply with a JSON object only, with one entry for each number from 1 to 34, in this form:\n"
    "{{\"1\": 5, \"2\": \"CT\", ..., \"34\": 3}}")


def layout(seed_str):
    """Per-call randomisation: order of the 30 pairs and which 15 are flipped. Deterministic in seed_str."""
    rng = random.Random(seed_str)
    order = PID[:]; rng.shuffle(order)
    flipped = set(rng.sample(PID, 15))
    return order, sorted(flipped)


def render(transcript, order, flipped):
    idx = dict(zip(PID, PAIRS)); fl = set(flipped)
    p1 = []
    for n, pid in enumerate(order, 1):
        l, r = idx[pid]
        if pid in fl: l, r = r, l
        p1.append(f"{n}. {l} – {r}")
    p2 = [f"{n}. {l} – {r}" for n, (l, r) in enumerate(BLOCK2, 31)]
    return TEMPLATE.format(transcript=transcript, part1="\n".join(p1), part2="\n".join(p2))


def parse(text):
    """-> {'1': int|None(CT), ..., '34': ...} or None if unusable. CT -> None."""
    import json, re
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m: return None
    try: d = json.loads(m.group(0))
    except json.JSONDecodeError: return None
    if not isinstance(d, dict): return None
    out = {}
    for n in range(1, 35):
        v = d.get(str(n))
        if isinstance(v, str):
            s = v.strip().upper().replace("’", "'")
            if s in ("CT", "CAN'T TELL", "CANT TELL"): out[str(n)] = None; continue
            if s.isdigit(): v = int(s)
            else: return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not 1 <= v <= 7: return None
        out[str(n)] = int(v)
    return out


def decode(parsed, order, flipped):
    """Displayed numbers -> {pid: score on the canonical left(1)-right(7) direction or None for CT}, {bid: ...}."""
    fl = set(flipped); out = {}
    for n, pid in enumerate(order, 1):
        v = parsed[str(n)]
        out[pid] = None if v is None else (8 - v if pid in fl else v)
    for n, bid in enumerate(BID, 31): out[bid] = parsed[str(n)]
    return out
