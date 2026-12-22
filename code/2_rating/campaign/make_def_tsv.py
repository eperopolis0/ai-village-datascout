#!/usr/bin/env python3
"""Build vendor/tc36_pairs_def.tsv (36 rows, p01..p36, our pair ids and orientation) from the source table
cattell-35-adjectives.tsv (labels + definitions per pole,
oriented to T&C left=1/right=7), joined on the T&C variable number (tc1958_appA_no == our tc_var). Prints the
source sha256; refuses a missing row, a missing field, or a row whose T&C name does not match ours."""
import csv, hashlib, sys
SRC = "WORKDIR/village-1961-wordings-1207/sources/cattell-35-adjectives.tsv"
RS = "CAMPAIGN_DIR/reps-src/experiments/village-rater/village_rater/vendor"
raw = open(SRC, "rb").read(); print("source", SRC, "sha256", hashlib.sha256(raw).hexdigest())
src = list(csv.DictReader(raw.decode().splitlines(), delimiter="\t"))
by_var = {}
for r in src:
    by_var.setdefault(r["tc1958_appA_no"].strip(), r)
ours = [l.split("\t") for l in open(f"{RS}/tc36_pairs_built.tsv").read().splitlines()]
hdr = ours[0]; out = ["\t".join(hdr + ["left_label", "left_definition", "right_label", "right_definition", "def_source"])]
norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())
bad = []
for row in ours[1:]:
    pid, var, name = row[0], row[1], row[2]
    s = by_var.get(var)
    if s is None: bad.append((pid, var, "no source row")); continue
    if norm(s["tc1961_trait"].replace("(Fiske)", "")) != norm(name): bad.append((pid, var, f"name {s['tc1961_trait']!r} != {name!r}"))
    f = [s["left_pole_label"].strip(), s["left_pole_definition"].strip(), s["right_pole_label"].strip(), s["right_pole_definition"].strip()]
    if not all(f): bad.append((pid, var, "empty field")); continue
    if any("\t" in x or "\n" in x for x in f): bad.append((pid, var, "tab/newline in a field")); continue
    out.append("\t".join(row + f + [f"{s['source'].strip()} p{s['page'].strip()}"]))
for b in bad: print("PROBLEM", *b)
if bad: sys.exit(2)
data = ("\n".join(out) + "\n").encode()
open(f"{RS}/tc36_pairs_def.tsv", "wb").write(data)
print("wrote tc36_pairs_def.tsv sha256", hashlib.sha256(data).hexdigest(), "rows", len(out) - 1)
