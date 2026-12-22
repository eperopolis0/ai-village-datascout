#!/usr/bin/env python3
"""$0, reads only: the CT-tolerant export layer (an unquoted CT counts as CT). Reads an export_main.sh output (SRC) and
writes a NEW export dir (DST); SRC, the frozen run, core.py, the ledgers and the state files are not touched.

Rule: a job whose FINAL merged record is not OK gets every UNREADABLE attempt row re-read: the raw reply text has bare
(unquoted) CT tokens quoted (`"8": CT` -> `"8": "CT"`; also CAN'T TELL / CANT TELL, any case, ' or ’), then the
UNCHANGED parser from reps-src core.PARSERS[instrument_id] (parse50 / parse36, imported, not copied) and its decoder run
on the quoted text. A row that then parses becomes status OK with "ct_tolerant": true and "status_strict": its old
status; "answer" keeps the raw text. Every other row is a byte-for-byte copy. Per row it checks: the strict parse of the
raw text fails; the quoted text differs from the raw text only at the CT tokens; every non-CT item equals the integer
literal in the raw text; CT items + numeric items = all items. If a not-OK job still fails after quoting, it STOPS
(exit 3) and prints the raw text: the parser is not widened further.
  python3 export_ct.py SRC DST
Writes DST/merged/{cattell,ipip}/{raw.jsonl,superseded_main.jsonl,planned_skips.jsonl}, DST/merged/merge.json (SRC's,
with jobs_ok recounted, jobs_ct_recovered added, and a ct_recovery block), DST/ct_recovery.json (per-job receipts)."""
import json, re, shutil, sys
from pathlib import Path

sys.path.insert(0, "CAMPAIGN_DIR/reps-src/experiments/village-rater")
from village_rater import core  # noqa: E402

CT_BARE = re.compile(r"""(:\s*)(CT|CAN['’]?T\s+TELL)(?=\s*[,}\n])""", re.I)
SRC, DST = Path(sys.argv[1]), Path(sys.argv[2])
if DST.exists():
    sys.exit(f"REFUSED: {DST} exists (write a NEW dir)")
N_ITEMS = {"ipip50": 50, "cattell30": 30, "tc36": 36, "tc36lit": 36, "tc36def": 36}


def recover(row):
    """-> (new_row, receipt) or (None, receipt) when quoting CT does not make it parse."""
    inst = row["instrument_id"]
    parse, decode = core.PARSERS[inst]
    raw = row.get("answer") or ""
    quoted, n_sub = CT_BARE.subn(lambda m: m.group(1) + '"CT"', raw)
    rec = {"attempt": row["attempt"], "reps_run": row.get("reps_run"), "status_strict": row["status"],
           "n_ct_quoted": n_sub, "raw_answer": raw}
    strict = parse(raw)
    assert strict is None, f"{row['cid']} attempt {row['attempt']}: strict parse works; it was not UNREADABLE for CT"
    p = parse(quoted)
    if p is None:
        rec["result"] = "STILL_UNREADABLE"
        return None, rec
    # the quoting touched only the CT tokens
    toks = [m for m in CT_BARE.finditer(raw)]
    rebuilt, k = [], 0
    for m in toks:
        rebuilt.append(raw[k:m.start(2)]); rebuilt.append('"CT"'); k = m.end(2)
    rebuilt.append(raw[k:])
    assert "".join(rebuilt) == quoted
    # every non-CT item equals the integer literal in the raw text; CT + numeric = all items
    lits = {kk: int(v) for kk, v in re.findall(r'"(\d+)"\s*:\s*(-?\d+)\b(?!\s*\.)', raw)}
    ct_keys = sorted((kk for kk, v in p.items() if v is None), key=int)
    num_keys = [kk for kk, v in p.items() if v is not None]
    assert all(lits.get(kk) == p[kk] for kk in num_keys), f"{row['cid']}: a numeric item differs from the raw text"
    assert set(ct_keys) | set(num_keys) == {str(i) for i in range(1, N_ITEMS[inst] + 1)}
    assert set(ct_keys).isdisjoint(lits), f"{row['cid']}: a CT item also has a number in the raw text"
    assert len(ct_keys) == n_sub, f"{row['cid']}: {n_sub} tokens quoted but {len(ct_keys)} CT items"
    snippets = [raw[max(0, m.start() - 6):m.end() + 1] for m in toks]
    new = dict(row, ok=True, status="OK", parsed=p, scores=decode(p, row["order"], row["flipped"]),
               ct_tolerant=True, status_strict=row["status"])
    rec.update(result="OK", ct_items_shown=ct_keys, ct_items_decoded=sorted(k2 for k2, v in new["scores"].items() if v is None),
               ct_snippets=snippets, numeric_items_checked=len(num_keys), numeric_items_equal_raw=True)
    return new, rec


merge = json.loads((SRC / "merged" / "merge.json").read_text())
receipts = {}
for name in ("cattell", "ipip"):
    s, d = SRC / "merged" / name, DST / "merged" / name
    d.mkdir(parents=True)
    rows = [json.loads(l) for l in open(s / "raw.jsonl") if l.strip()]
    final = {}
    for r in rows:
        final[r["cid"]] = r
    bad = {c for c, r in final.items() if not r["ok"]}
    out_lines, changed = [], 0
    for line in open(s / "raw.jsonl"):
        if not line.strip():
            out_lines.append(line); continue
        r = json.loads(line)
        if r["cid"] in bad and r["status"] == "UNREADABLE":
            new, rec = recover(r)
            receipts.setdefault(r["cid"], []).append(rec)
            if new is None:
                print(json.dumps({"STOP": r["cid"], "attempt": r["attempt"], "raw": rec["raw_answer"]}, ensure_ascii=False))
                sys.exit(3)
            out_lines.append(json.dumps(new, ensure_ascii=False) + "\n"); changed += 1
        else:
            out_lines.append(line)
    (d / "raw.jsonl").write_text("".join(out_lines), encoding="utf-8")
    for fn in ("superseded_main.jsonl", "planned_skips.jsonl"):
        if (s / fn).exists():
            shutil.copy(s / fn, d / fn)
    fin2 = {}
    for l in out_lines:
        if l.strip():
            x = json.loads(l); fin2[x["cid"]] = x
    still = sorted(c for c, x in fin2.items() if not x["ok"])
    if still:
        for c in still:
            print(json.dumps({"STOP": c, "final_status": fin2[c]["status"], "raw": fin2[c].get("answer")}, ensure_ascii=False))
        sys.exit(3)
    m = merge.get(name, {})
    m["jobs_ok_strict"] = m.get("jobs_ok"); m["jobs_ok"] = sum(x["ok"] for x in fin2.values())
    m["jobs"] = len(fin2); m["rows"] = len([l for l in out_lines if l.strip()])
    m["jobs_ct_recovered"] = len(bad); m["rows_ct_recovered"] = changed
    print(f"{name}: rows {m['rows']}, jobs {m['jobs']}, jobs_ok {m['jobs_ok']} (strict {m['jobs_ok_strict']}), "
          f"jobs recovered {len(bad)}, rows re-read {changed}")
merge["ct_recovery"] = {"src": str(SRC), "rule": "bare CT quoted, core.PARSERS unchanged (export_ct.py)",
                        "jobs": sorted(receipts)}
(DST / "merged" / "merge.json").write_text(json.dumps(merge, indent=1))
(DST / "ct_recovery.json").write_text(json.dumps(receipts, indent=1, ensure_ascii=False))
tot = sum(merge[n]["jobs"] for n in ("cattell", "ipip")); ok = sum(merge[n]["jobs_ok"] for n in ("cattell", "ipip"))
print(f"TOTAL jobs_ok {ok} / jobs {tot} (cattell {merge['cattell']['jobs_ok']}/{merge['cattell']['jobs']}, "
      f"ipip {merge['ipip']['jobs_ok']}/{merge['ipip']['jobs']})")
