#!/usr/bin/env python3
"""$0, reads only: export the MAIN and the REDRAW (re-send) runs and merge them, per job, into one raw.jsonl.

village-rater-export reads ONE state file (the last run per job under ONE fingerprint), so it is run twice:
  OUT/main/{cattell,ipip}/   main-state.jsonl          (the main sweep, seed 1)
  OUT/redraw/{cattell,ipip}/ main-redraw-state.jsonl   (fire_redraw.sh, seed 2), same frozen job list and sha256
Merge rule (this file, the only place it happens): a job's rows come from the redraw ONLY when its main run was not OK
(main state, last entry) and the redraw has rows for it; else from the main. Redraw rows get "redraw": true (their
sweep_fingerprint is the redraw's). The main rows they replace go to OUT/merged/<i>/superseded_main.jsonl (their
spend is real; count it). Redraw rows of a job that was OK in the main are dropped and counted (there should be 0).
OUT/merged/<i>/raw.jsonl is what analysis reads. Usage (app env python):
  python merge_redraw.py EXPORT_BIN JOBS JSHA MAIN_STATE REDRAW_STATE OUT LEDGER_CATTELL LEDGER_IPIP LIB_COMMIT CAMPAIGN"""
import collections, json, os, shutil, subprocess, sys
from pathlib import Path
EXPORT, JOBS, JSHA, MS, RS, OUT, LC, LI, REV, CAMP = sys.argv[1:11]
OUT = Path(OUT)
def fp_of(state): return json.loads(open(state).readline())["fingerprint"]
def export(state, sub):
    r = subprocess.run([EXPORT, "--jobs", JOBS, "--jobs-sha256", JSHA, "--scope", "everything", "--state", state,
                        "--fingerprint", fp_of(state), "--out", str(OUT / sub), "--run-cattell", f"{CAMP}-cattell",
                        "--run-ipip", f"{CAMP}-ipip", "--campaign", CAMP, "--ledger-cattell", LC, "--ledger-ipip", LI,
                        "--lib-commit", REV], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"export {sub} failed: {r.stderr[-1500:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])
def last_ok(state):
    last = {}
    for l in open(state):
        e = json.loads(l)
        if e.get("type") == "run":
            last[e["job_id"]] = bool(e.get("ok"))
    return last
rep = {"main_export": export(MS, "main")}
have_redraw = os.path.exists(RS) and os.path.getsize(RS) > 0
if have_redraw:
    rep["redraw_export"] = export(RS, "redraw")
main_ok = last_ok(MS)
for name in ("cattell", "ipip"):
    rows_m = [json.loads(l) for l in open(OUT / "main" / name / "raw.jsonl")]
    rows_r = [json.loads(l) for l in open(OUT / "redraw" / name / "raw.jsonl")] if have_redraw else []
    r_by = collections.defaultdict(list)
    for x in rows_r:
        r_by[x["cid"]].append(x)
    use_r = {c for c in r_by if not main_ok.get(c)}
    merged, superseded = [], []
    for x in rows_m:
        (superseded if x["cid"] in use_r else merged).append(x)
    for c in sorted(use_r):
        merged.extend(dict(x, redraw=True) for x in r_by[c])
    d = OUT / "merged" / name; d.mkdir(parents=True, exist_ok=True)
    for fn, rows in (("raw.jsonl", merged), ("superseded_main.jsonl", superseded)):
        with open(d / fn, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    if (OUT / "main" / name / "planned_skips.jsonl").exists():
        shutil.copy(OUT / "main" / name / "planned_skips.jsonl", d / "planned_skips.jsonl")
    final = {}
    for x in merged:
        final[x["cid"]] = x["ok"]   # rows are in attempt order per job
    rep[name] = {"rows": len(merged), "jobs": len(final), "jobs_ok": sum(final.values()),
                 "jobs_from_redraw": len(use_r), "jobs_from_redraw_ok": sum(final[c] for c in use_r),
                 "superseded_main_rows": len(superseded),
                 "redraw_rows_dropped_main_ok": sum(len(v) for c, v in r_by.items() if c not in use_r),
                 "spend_usd_merged_rows": round(sum(x["cost"] for x in merged), 6),
                 "spend_usd_superseded_rows": round(sum(x["cost"] for x in superseded), 6)}
(OUT / "merged" / "merge.json").write_text(json.dumps(rep, indent=1))
print(json.dumps(rep, indent=1))
