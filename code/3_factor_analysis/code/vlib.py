"""Shared helpers for the Village-36 regen chain. Reads only. numpy/scipy only.

Item tables are frozen copies (code/instrument/, shas in SOURCES.sha256):
  tc36_pairs_def.tsv   36 T&C rows as rated (sha a07a0ac4 = the job list's wording_file_sha256)
  ipip_items.tsv       IPIP-50 items, factor, key
  tc1961_mean_loadings.tsv  T&C (1961) mean printed loadings, p01-p30 ONLY (p31-p36 never transcribed)
"""
import csv, hashlib, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import fa  # noqa: E402  (frozen copy of the v9 package's code/lib/fa.py)

INST = os.path.join(HERE, "instrument")

# ---------------------------------------------------------------- items
def _tsv(path):
    return [r for r in csv.DictReader((l for l in open(path) if not l.startswith("#")), delimiter="\t")]

TC = _tsv(os.path.join(INST, "tc36_pairs_def.tsv"))
PID = [r["pair_id"] for r in TC]                       # p01..p36
assert PID == [f"p{i:02d}" for i in range(1, 37)]
TC_GROUP = {r["pair_id"]: r["tc1961_factor_group"] for r in TC}
TC_FACTORS = ["Surgency", "Agreeableness", "Dependability", "Emotional Stability", "Culture"]
POLES = {r["pair_id"]: (r["left_pole_1"], r["right_pole_7"]) for r in TC}
FLAGGED_Q38 = ["p32", "p33", "p35"]                    # jealous, neurotic, hypochondriacal (design question Q38)
assert [POLES[p][0] for p in FLAGGED_Q38] == ["jealous", "neurotic", "hypochondriacal"]

IP = _tsv(os.path.join(INST, "ipip_items.tsv"))
IID = [f"i{int(r['n']):02d}" for r in IP]
IP_FACTOR = {f"i{int(r['n']):02d}": r["factor"] for r in IP}
IP_KEY = {f"i{int(r['n']):02d}": (1 if r["key"] == "+" else -1) for r in IP}
IP_TEXT = {f"i{int(r['n']):02d}": r["item"] for r in IP}
BIG5 = ["Extraversion", "Agreeableness", "Conscientiousness", "Emotional Stability", "Intellect/Imagination"]
# pre-registered expected pairs (analysis plan item 2b); IPIP here scores Emotional Stability (= low Neuroticism)
EXPECTED = {"Surgency": "Extraversion", "Agreeableness": "Agreeableness", "Dependability": "Conscientiousness",
            "Emotional Stability": "Emotional Stability", "Culture": "Intellect/Imagination"}


def tc1961_loadings():
    """30 x 5 (rows p01..p30, cols TC_FACTORS). p31-p36 have NO transcribed 1961 loadings."""
    rows = _tsv(os.path.join(INST, "tc1961_mean_loadings.tsv"))
    assert [r["pair_id"] for r in rows] == PID[:30]
    for r in rows:   # same poles, same 1/7 orientation as the 36-item instrument
        assert (r["left_pole_1"], r["right_pole_7"]) == POLES[r["pair_id"]], (r["pair_id"], POLES[r["pair_id"]])
    return np.array([[float(r[f]) for f in TC_FACTORS] for r in rows])


def key_target(items):
    """binary items x 5 key from the 1961 groups (all 36 items have a group)"""
    return np.array([[1.0 if TC_GROUP[p] == f else 0.0 for f in TC_FACTORS] for p in items])


# ---------------------------------------------------------------- judges
# seat -> the Village agent name that is the same model (self-rating = judge model == rated agent's model)
SEAT_AGENT = {"dsv32": "DeepSeek-V3.2", "gem31pro": "Gemini 3.1 Pro", "gem35flash": "Gemini 3.5 Flash",
              "gpt51": "GPT-5.1", "gpt52": "GPT-5.2", "gpt54": "GPT-5.4", "gpt55": "GPT-5.5",
              "haiku45": "Claude Haiku 4.5", "kimi26": "Kimi K2.6", "opus45": "Claude Opus 4.5",
              "opus46": "Claude Opus 4.6", "opus47": "Claude Opus 4.7", "opus48": "Claude Opus 4.8",
              "sonnet46": "Claude Sonnet 4.6"}
SEATS = ["opus48", "opus47", "opus46", "opus45", "sonnet46", "haiku45", "gpt55", "gpt54", "gpt52", "gpt51",
         "gem31pro", "gem35flash", "dsv32", "kimi26"]          # lab groups, newest/biggest first
SEAT_LABEL = {"opus48": "Opus 4.8", "opus47": "Opus 4.7", "opus46": "Opus 4.6", "opus45": "Opus 4.5",
              "sonnet46": "Sonnet 4.6", "haiku45": "Haiku 4.5", "gpt55": "GPT-5.5", "gpt54": "GPT-5.4",
              "gpt52": "GPT-5.2", "gpt51": "GPT-5.1", "gem31pro": "Gemini 3.1 Pro", "gem35flash": "Gemini 3.5 Flash",
              "dsv32": "DeepSeek V3.2", "kimi26": "Kimi K2.6"}
SEAT_LAB = {s: ("anthropic" if s[:4] in ("opus", "sonn", "haik") else "openai" if s.startswith("gpt") else
                "google" if s.startswith("gem") else "deepseek" if s == "dsv32" else "moonshot") for s in SEATS}
HAIKU = "haiku45"                                       # flagged judge (design question Q13): every result with and without
# Judge split for the Dec 5 two-sets-of-judges rule. NOT fixed in the analysis plan (a reviewer asked for a named
# split). This chain's default: alternate down SEATS, so each half gets every lab.
SPLIT_A = SEATS[0::2]
SPLIT_B = SEATS[1::2]

LAB_ORDER = ["anthropic", "openai", "xai", "google", "meta", "deepseek", "moonshot", "zhipu"]
# Optional palette module seat_lab.py: read from $LAB_COLORS_DIR (default: a lab-colors folder next to this file).
_SL = os.environ.get("LAB_COLORS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "lab-colors"))
try:
    sys.path.insert(0, _SL); import seat_lab as _S  # noqa: E402
    LAB_COLOR = dict(_S.LAB_COLOR); LAB_TEXT = dict(LAB_COLOR, **getattr(_S, "LAB_TEXT_ON_WHITE", {}))
except Exception:   # seat_lab not found: fall back to the brand values copied 2026-12-08
    LAB_COLOR = {"anthropic": "#D97757", "openai": "#10A37F", "xai": "#A581D9", "google": "#14599F",
                 "meta": "#0866FF", "deepseek": "#4D6BFE", "moonshot": "#1783FF", "zhipu": "#2D2D2D"}
    LAB_TEXT = dict(LAB_COLOR, deepseek="#4867FE", moonshot="#0071F2")
AGENT_LAB_KEY = {"Anthropic": "anthropic", "OpenAI": "openai", "Google": "google", "DeepSeek": "deepseek",
                 "Moonshot": "moonshot", "Zhipu": "zhipu", "xAI": "xai", "Meta": "meta"}


# ---------------------------------------------------------------- export
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def export_files(ex):
    """Locate {cattell,ipip}/raw.jsonl. export_main.sh layout: EX/merged/<i>/raw.jsonl (analysis reads merged).
    Plain layout (pilot, village-rater-export): EX/<i>/raw.jsonl."""
    for base in (os.path.join(ex, "merged"), ex):
        c, i = os.path.join(base, "cattell", "raw.jsonl"), os.path.join(base, "ipip", "raw.jsonl")
        if os.path.exists(c) and os.path.exists(i):
            return {"cattell": c, "ipip": i, "layout": "merged" if base.endswith("merged") else "plain",
                    "merge_json": os.path.join(ex, "merged", "merge.json")}
    raise SystemExit(f"REFUSED: no cattell/raw.jsonl + ipip/raw.jsonl under {ex} or {ex}/merged")


def load_final(path):
    """Last record per cid decides (rows are in attempt order per job; merge_redraw.py relies on the same rule).
    Returns {cid: record}."""
    last = {}
    for l in open(path):
        if l.strip():
            r = json.loads(l); last[r["cid"]] = r
    return last


def ratings(rec, items):
    """dict item -> float, or None (CT / missing). Uses the record's 'scores' (already decoded to item ids)."""
    sc = rec.get("scores") or {}
    out = {}
    for it in items:
        v = sc.get(it)
        out[it] = float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return out


def write_tsv(path, header, rows):
    with open(path, "w") as fh:
        fh.write("\t".join(header) + "\n")
        for r in rows:
            fh.write("\t".join(fmt(x) for x in r) + "\n")


def fmt(x):
    if isinstance(x, (float, np.floating)):
        return "" if not np.isfinite(x) else f"{x:.4f}"
    return str(x)


class Status:
    """step status file: every step writes OK / THIN / SKIPPED_NO_DATA / FAILED with a reason."""
    def __init__(self, out, step):
        self.path = os.path.join(out, "status", f"{step}.tsv"); os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.rows = []
    def add(self, what, status, note=""):
        self.rows.append((what, status, note)); print(f"   [{status}] {what} {note}")
    def save(self):
        write_tsv(self.path, ["output", "status", "note"], self.rows)
