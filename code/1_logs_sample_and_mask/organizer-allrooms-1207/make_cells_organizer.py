#!/usr/bin/env python3
"""American spelling of the human speaker label ("Organizer") + the one log added by the rule "rate every qualifying
room". $0, no calls. 2026-12-07.

Writes a NEW cells dir; cells/ is never opened for writing (past runs pin its bytes):
  ../cells-organizer-1207/   = every cell of ../cells/ (935) with the human speaker label "Organiser: " -> "Organizer: "
                               at the start of a line (the label build_main.build writes; same length, so every offset
                               in a line is unchanged), + the added cell deepseek-v3-2_2026-06-29_general (stage-base/,
                               built by allrooms_build.py) with the same relabel. Nothing else changes.
  manifest-organizer-1207.json       = ../manifest.json with sha256 recomputed for relabelled cells + the new cell
  leak_reviewed_organizer_1207.tsv   = fix8 reviewed list re-keyed to the new cell sha256 (offsets unchanged)
Checks (printed): per cell, parsed lines differ from the source ONLY at line starts "[HH:MM] Organiser: " (now
"Organizer: "); is_target unchanged; no "Organiser" left anywhere in the new dir; .txt == "\\n\\n".join(lines).
"""
import collections, hashlib, json, os, re, shutil, sys
P = "WORKDIR/village-era1-main-1203"
W = os.path.join(P, "organizer-allrooms-1207")
SRC = os.path.join(P, "cells"); DST = os.path.join(P, "cells-organizer-1207")
MAN = os.path.join(P, "manifest.json")
REV = os.path.join(P, "fix8_1206", "leak_reviewed_fix8_1206.tsv")
NEW = "deepseek-v3-2_2026-06-29_general"
LABEL = re.compile(r"^(\[\d\d:\d\d\] )Organiser: ")
OLD_LABEL_SRC = 'spk = "Organiser" if who == "HUMAN" else lab[who]'
assert open(os.path.join(P, "build_main.py")).read().count(OLD_LABEL_SRC) == 2, "build_main label line changed"
if os.path.exists(DST):
    sys.exit(f"REFUSED: {DST} exists (write-once)")
sha = lambda b: hashlib.sha256(b).hexdigest()
man = json.load(open(MAN)); C = man["cells"]
cells = sorted(f[:-len(".lines.json")] for f in os.listdir(SRC) if f.endswith(".lines.json"))
assert sorted(C) == cells and len(cells) == 935 and NEW not in C, (len(cells), len(C))
tmp = DST + ".tmp"; os.makedirs(tmp)
newsha = {}; st = collections.Counter()


def relabel(lines):
    out = [LABEL.sub(r"\1Organizer: ", l) for l in lines]
    for a, b in zip(lines, out):
        if a != b:
            assert LABEL.match(a) and b == a[:8] + "Organizer: " + a[len(a[:8] + "Organiser: "):], a[:40]
    return out


def write(cell, src_dir):
    raw = open(os.path.join(src_dir, cell + ".lines.json"), "rb").read()
    d = json.loads(raw); L = d["lines"]
    txt = open(os.path.join(src_dir, cell + ".txt"), encoding="utf-8").read()
    assert txt == "\n\n".join(L), f"{cell}: .txt != joined lines in source"
    L2 = relabel(L); n = sum(a != b for a, b in zip(L, L2))
    # bytes: same JSON layout as the source file (build_main: json.dump default separators, ensure_ascii)
    re_raw = json.dumps(d).encode()
    if re_raw == raw:
        out = json.dumps({**d, "lines": L2}).encode()
    else:   # keep the source's own serialisation: replace only the label bytes at the start of a JSON string element
        out = re.sub(rb'(?<!\\)"(\[\d\d:\d\d\] )Organiser: ', rb'"\1Organizer: ', raw)
        st["byte-level"] += 1
    d2 = json.loads(out)
    assert d2["lines"] == L2 and d2["is_target"] == d["is_target"] and set(d2) == set(d), cell
    body = "\n\n".join(L2)
    open(os.path.join(tmp, cell + ".lines.json"), "wb").write(out)
    open(os.path.join(tmp, cell + ".txt"), "w", encoding="utf-8").write(body)
    st["cells"] += 1; st["relabelled cells"] += n > 0; st["relabelled lines"] += n
    return sha(body.encode()), len(body), n


for c in cells:
    old_body_sha = sha("\n\n".join(json.load(open(os.path.join(SRC, c + ".lines.json")))["lines"]).encode())
    assert old_body_sha == C[c]["sha256"], f"{c}: manifest sha256 != cells/ body"
    newsha[c] = (old_body_sha,) + write(c, SRC)
    C[c]["sha256"] = newsha[c][1]; assert C[c]["chars"] == newsha[c][2]
ab = json.load(open(os.path.join(W, "allrooms_build.json")))
rec = dict(ab["added"][0]); assert rec["cell"] == NEW and len(ab["added"]) == 1
s, n_chars, n = write(NEW, os.path.join(W, "stage-base"))
rec.pop("cell"); rec.pop("sha256_base"); rec.pop("agent_rooms_that_day"); rec.pop("busiest_room_cell"); rec.pop("room_day_is_new")
rec["sha256"] = s; rec["chars"] = n_chars
rec["added_by"] = "Q26 all-rooms rule 2026-12-07 (organizer-allrooms-1207/allrooms_build.py)"
C[NEW] = rec
man["organizer_allrooms_1207"] = {"source_manifest": MAN, "source_manifest_sha256": sha(open(MAN, "rb").read()),
                                   "relabel": "line-start 'Organiser: ' -> 'Organizer: '", "added_cell": NEW,
                                   "cells_dir": DST}
# no 'Organiser' anywhere in the new dir
left = [f for f in os.listdir(tmp) if b"Organiser" in open(os.path.join(tmp, f), "rb").read()]
assert not left, left[:5]
os.rename(tmp, DST)
json.dump(man, open(os.path.join(W, "manifest-organizer-1207.json"), "w"), indent=1)
# re-key the fix8 reviewed list (offsets unchanged: same-length relabel)
by_old = {v[0]: (c, v[1]) for c, v in newsha.items()}
rows = open(REV).read().splitlines(); h = rows[0].split("\t"); out = [rows[0]]; rk = collections.Counter()
for l in rows[1:]:
    r = dict(zip(h, l.split("\t")))
    c, s_new = by_old.get(r["cell_sha256"], (None, None))
    if c is None or c != r["cell_id"]:
        rk["stale key kept as is"] += 1; out.append(l); continue
    r["cell_sha256"] = s_new; r["method"] += "; 1207 re-keyed (Organizer relabel, same length)"
    rk["re-keyed"] += 1; out.append("\t".join(r[k] for k in h))
open(os.path.join(W, "leak_reviewed_organizer_1207.tsv"), "w").write("\n".join(out) + "\n")
print(json.dumps({"stats": st, "reviewed": rk, "dst": DST, "n_cells_dst": len(os.listdir(DST)) // 2,
                  "manifest_sha256": sha(open(os.path.join(W, "manifest-organizer-1207.json"), "rb").read()),
                  "reviewed_sha256": sha(open(os.path.join(W, "leak_reviewed_organizer_1207.tsv"), "rb").read()),
                  "new_cell": {"cell": NEW, "relabelled_lines": n, "lines_json_sha256": sha(open(os.path.join(DST, NEW + ".lines.json"), "rb").read())}},
                 indent=1))
