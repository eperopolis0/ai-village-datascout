#!/usr/bin/env python3
"""Rebuild the two rating tables in ratings/ from transcripts/, and compare them with the tables in this repo.

  python3 transcripts/rebuild_export.py [OUT_DIR]

For each reply with "ok": true it
  1. reads the judge's answer text again with the parser of the rating run (code/2_rating/village_rater/core.py) and
     checks that the result equals the stored "scores";
  2. builds the reply's row and compares the table with ratings/<form>-ratings.csv, row by row, in order.
A few IPIP answers hold an unquoted CT ("can't tell"). As in code/2_rating/campaign/export_ct.py, it is quoted first.
With OUT_DIR, the rebuilt tables are written there. Exit code 1 if anything differs. Standard library only.

It rebuilds the rating tables, not the full input of code/3_factor_analysis. That step also needs the agent, day and
room of each log, and the key that gives them is not in this repo."""
import collections
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code" / "2_rating"))
sys.dont_write_bytecode = True
from village_rater import core  # noqa: E402

CT_BARE = re.compile(r"""(:\s*)(CT|CAN['’]?T\s+TELL)(?=\s*[,}\n])""", re.I)
NOT_REPLIES = ("superseded_main.jsonl", "planned_skips.jsonl")
FORMS = {"cattell": [f"p{n:02d}" for n in range(1, 37)], "ipip": [f"i{n:02d}" for n in range(1, 51)]}
out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
bad = 0
for form, items in FORMS.items():
    head = ["masked_log", "judge", "phase", "attempt", "redraw"] + items
    rows, status, reread, differ = [], collections.Counter(), 0, 0
    for path in sorted((ROOT / "transcripts" / form).glob("*.jsonl")):
        if path.name in NOT_REPLIES:
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                status[r["status"]] += 1
                if not r["ok"]:
                    continue
                parse, decode = core.PARSERS[r["instrument_id"]]
                text = CT_BARE.sub(r'\1"CT"', r["answer"]) if r.get("ct_tolerant") else r["answer"]
                parsed = parse(text)
                reread += 1
                differ += parsed is None or decode(parsed, r["order"], r["flipped"]) != r["scores"]
                rows.append([r["cell_id"], r["seat"], r["phase"], str(r["attempt"]), str(int(bool(r.get("redraw"))))]
                            + ["" if r["scores"][i] is None else str(r["scores"][i]) for i in items])
    with open(ROOT / "ratings" / f"{form}-ratings.csv", encoding="utf-8", newline="") as fh:
        table = list(csv.reader(fh))
    same = sum(a == b for a, b in zip(rows, table[1:]))
    cells = sum(x == y for a, b in zip(rows, table[1:]) for x, y in zip(a[5:], b[5:]))
    ok = table[0] == head and rows == table[1:] and not differ
    bad += not ok
    print(f"{form}: {sum(status.values())} records {dict(status)}")
    print(f"  answers read again: {reread}, different from stored scores: {differ}")
    print(f"  rows rebuilt: {len(rows)}, rows in ratings/: {len(table) - 1}, identical rows: {same}, "
          f"identical item cells: {cells} of {len(rows) * len(items)} -> {'MATCH' if ok else 'DIFFERENT'}")
    if out:
        out.mkdir(parents=True, exist_ok=True)
        with open(out / f"{form}-ratings.csv", "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            w.writerows(rows)
sys.exit(1 if bad else 0)
