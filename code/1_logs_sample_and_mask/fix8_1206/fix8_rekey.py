#!/usr/bin/env python3
"""fix8 12-06: leak_reviewed_fix7_1206.tsv -> fix8_1206/leak_reviewed_fix8_1206.tsv for cells_fix8_staging/.
Pattern of fix7_1206/fix7_rekey.py. Read-only on cells/, the fix7 list and the staging dir.
1. Re-key: an entry in a fix8-changed cell gets the staged cell sha256 and start/end shifted by the chars fix8 removed or
   added earlier on the same line. An entry that overlaps a fix8 edit is kept only when its match text survives word for
   word (fix7 rule 1); else it is dropped (and would block in the preflight). Every re-keyed entry is checked: the match
   text sits at the new offsets in the staged line.
2. Add: scanner hits (leak_scan.iter_hits, no FP rule) that lie inside a word fix8 RESTORED (census class 2: ordinary words
   octopus, sonnets, Geminids, ngrok, ...; product names ChatGPT, GPTQ, GPTBot, ClaudeBot as the source had them; and
   two phrases from withheld rules, see RULES in fix8_build.py) -> FALSE (referent NONMODEL or PRODUCT). Every other
   hit is left to the preflight."""
import collections, csv, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.dirname(HERE)
sys.path.insert(0, SRC); sys.path.insert(0, HERE)
import leak_scan as L  # noqa: E402
import secret_scrub as S  # noqa: E402
ST = f"{HERE}/cells_fix8_staging"
MS = json.load(open(f"{HERE}/manifest_fix8_staging.json"))["cells"]
for l in open(f"{SRC}/first_seen.tsv"): n_, d_ = l.rstrip("\n").split("\t"); L.FIRST[n_] = d_
ed = collections.defaultdict(list)
for r in csv.DictReader(open(f"{HERE}/fix8_edits_1206.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    ed[(r["cell_id"], int(r["line_idx"]))].append(r)
changed = {c for c, _ in ed}
base_cache = {}


def base_line(c, li):
    if c not in base_cache: base_cache[c] = json.load(open(f"{SRC}/cells/{c}.lines.json"))["lines"]
    return base_cache[c][li]


stg_cache = {}


def stg_line(c, li):
    if c not in stg_cache: stg_cache[c] = json.load(open(f"{ST}/{c}.lines.json"))["lines"]
    return stg_cache[c][li]


def edits_of(c, li):
    """[(a, b, before_text, after_text)] with the real before text read from cells/ (the ledger masks credentials)."""
    bl = base_line(c, li)
    return sorted((int(r["start"]), int(r["end"]), bl[int(r["start"]):int(r["end"])], r["after"]) for r in ed[(c, li)])


def remap(s, e, edits):
    sh = 0
    for a, b, bf, af in edits:
        if b <= s: sh += len(bf) - len(af); continue
        if e <= a: break
        return None
    return s - sh, e - sh


inp = open(f"{SRC}/leak_reviewed_fix7_1206.tsv"); h = inp.readline(); H = h.rstrip("\n").split("\t")
out = [h]; n_copy = n_re = n_keep = 0; dropped = []
for l in inp:
    r = dict(zip(H, l.rstrip("\n").split("\t")))
    if r["cell_id"] not in changed: out.append(l); n_copy += 1; continue
    li, s, e = int(r["line_idx"]), int(r["start"]), int(r["end"])
    eds = edits_of(r["cell_id"], li) if (r["cell_id"], li) in ed else []
    new = remap(s, e, eds); how = "; fix8 re-keyed (offset shift)"
    line = stg_line(r["cell_id"], li)
    if new is None:
        # fix7 rule 1: one overlapping edit; the overlapped chars survive as a prefix/suffix of the replacement
        ov = [x for x in eds if x[0] < e and s < x[1]]; cand = None
        if len(ov) == 1:
            a, b, bf, af = ov[0]; an = a - sum(len(x[2]) - len(x[3]) for x in eds if x[1] <= a)
            part = bf[max(s, a) - a:min(e, b) - a]
            if s >= a and e > b and af.endswith(part): cand = an + len(af) - len(part)
            elif s < a and e <= b and af.startswith(part): cand = an - (a - s)
            if cand is not None and line[cand:cand + len(r["match"])] != r["match"]: cand = None
        if cand is None: dropped.append(r); continue
        new = (cand, cand + len(r["match"])); n_keep += 1; how = "; fix8 kept (match text survives at a shifted offset over an edit; rule 1)"
    assert line[new[0]:new[1]] == r["match"], (r["cell_id"], li, r["match"])
    r["start"], r["end"] = map(str, new); r["cell_sha256"] = MS[r["cell_id"]]["sha256"]; r["method"] += how
    out.append("\t".join(r[k] for k in H) + "\n"); n_re += 1
# ---- 2. restored ordinary words
add = []; seen = set()
for (c, li), rows in ed.items():
    rest = [r for r in rows if (r["class"] == "C2" and r["sub"] in ("glued_ordinary", "glued_product")) or r["note"] in ("fable_genre", "haiku_poetry")]
    if not rest: continue
    eds = edits_of(c, li); line = stg_line(c, li); v = MS[c]
    agent = v["agent"] if "era1" in v["sets"] else None
    spans = []
    for r in rest:
        s0 = int(r["start"]); ns = s0 - sum(len(x[2]) - len(x[3]) for x in eds if x[1] <= s0); ne = ns + len(r["after"])
        assert line[ns:ne] == r["after"], (c, li)
        ws = ns; we = ne
        while ws > 0 and line[ws - 1].isalpha(): ws -= 1
        while we < len(line) and line[we].isalpha(): we += 1
        spans.append((ns, ne, ws, we, r))
    for term, m, rule in L.iter_hits(line, v["day"], agent):
        if rule is not None: continue
        for ns, ne, ws, we, r in spans:
            if ws <= m.start() and m.end() <= we and m.start() < ne and ns < m.end():
                k = (c, li, m.start(), m.end())
                if k in seen: break
                seen.add(k); word = line[ws:we]
                kind = {"glued_product": "PRODUCT"}.get(r["sub"], "NONMODEL")
                add.append(dict(zip(H, [c, v["sha256"], str(li), str(m.start()), str(m.end()), line[m.start():m.end()], "FALSE", term,
                                         kind, "fix8 12-06 restored source word (census class 2; undo masker damage)",
                                         S.scrub(f"restored {word[:40]!r} ({'product name as the source had it' if kind == 'PRODUCT' else 'ordinary word'}; masker had cut a name-shaped piece out)")])))
                break
for r in add: out.append("\t".join(r.get(k, "") for k in H) + "\n")
with open(f"{HERE}/leak_reviewed_fix8_1206.tsv", "w") as f: f.writelines(out)
print(f"reviewed list fix8: copied {n_copy}, re-keyed {n_re} (kept over an edit by rule 1: {n_keep}), dropped {len(dropped)} "
      f"{dict(collections.Counter(d['match'] for d in dropped))}; added restored-word FALSE {len(add)} "
      f"{dict(collections.Counter(r['match'].lower() for r in add))}; total {len(out) - 1}")
