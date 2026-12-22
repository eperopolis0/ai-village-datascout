#!/usr/bin/env python3
"""$0, reads only (writes 2 files): the job list for the ONE end-of-campaign re-send.

Reads the main sweep's state file and its <state>.left.tsv (the jobs not OK at the sweep's last exit). The two must
agree. A job that never started means the main sweep did not finish its list: refused (resume the main first).
Writes:
  ONLY_OUT   the not-OK job ids, one per line, in job-list order (the redraw sweep's --only-jobs);
  JOBS_OUT   the frozen job list, byte-for-byte the same jobs except one field: "after" is removed from an IPIP job
             whose leader (its log's Cattell job) is NOT re-sent. Why: the sweep refuses an "after" that names a job
             outside --only-jobs (sweep.py bad_after), and the leader ended OK in the main, so it must not be paid
             again. "after" is only the start order (prompt cache); it is not a job param and never enters a request.
Both files are written ONCE. If they exist (a resume of the redraw), they are checked and kept, so the redraw sweep's
fingerprint stays the same. Usage (app env python):
  python redraw_plan.py JOBS JSHA MAIN_STATE ONLY_OUT JOBS_OUT"""
import collections, hashlib, json, os, sys
from pathlib import Path
JOBS, JSHA, MAIN_STATE, ONLY_OUT, JOBS_OUT = sys.argv[1:6]
raw = Path(JOBS).read_bytes()
if hashlib.sha256(raw).hexdigest() != JSHA:
    sys.exit(f"REFUSED: {JOBS} sha256 != {JSHA}")
doc = json.loads(raw); by = {j["job_id"]: j for j in doc["jobs"]}
lines = [json.loads(l) for l in Path(MAIN_STATE).read_text().splitlines() if l.strip()]
fps = {e.get("fingerprint") for e in lines}
if len(fps) != 1:
    sys.exit(f"REFUSED: {MAIN_STATE} holds {len(fps)} fingerprints")
camp = [e for e in lines if e.get("type") == "campaign"]
if camp[-1]["config"]["jobs_sha256"] != JSHA:
    sys.exit("REFUSED: the main state was written for another job list")
last = {}
for e in lines:
    if e.get("type") == "run":
        last[e["job_id"]] = e
left = [l.split("\t") for l in Path(MAIN_STATE + ".left.tsv").read_text().splitlines() if l and not l.startswith("#")]
left_ids = [r[0] for r in left]
never = [r[0] for r in left if r[4] == "never_started"]
if never:
    sys.exit(f"REFUSED: {len(never)} job(s) never started in the main (e.g. {never[:3]}); resume the main sweep first")
not_ok_state = {j for j, e in last.items() if not e.get("ok")}
if set(left_ids) != not_ok_state:
    sys.exit(f"REFUSED: left.tsv ({len(left_ids)}) and the state file ({len(not_ok_state)} not OK) disagree")
want = set(left_ids)
order = [j["job_id"] for j in doc["jobs"] if j["job_id"] in want]
status = collections.Counter(last[j].get("status") or f"rc{last[j].get('rc')}" for j in order)
strip = sorted(j for j in order if by[j].get("after") and by[j]["after"] not in want)
plan = {"not_ok_jobs": len(order), "by_status": dict(status),
        "by_instrument": dict(collections.Counter(by[j]["instrument"] for j in order)),
        "ipip_after_removed": len(strip), "ipip_after_kept": sum(1 for j in order if by[j].get("after") and j not in strip)}
if not order:
    print(json.dumps({**plan, "note": "nothing to re-send"})); sys.exit(0)
new = json.loads(raw)
for j in new["jobs"]:
    if j["job_id"] in strip:
        del j["after"]
new["meta"]["redraw_of"] = {"jobs_sha256": JSHA, "after_removed": strip}
body = json.dumps(new).encode()
only = "".join(f"{j}\n" for j in order).encode()
if os.path.exists(ONLY_OUT) or os.path.exists(JOBS_OUT):
    # resume: the first plan stands (same fingerprint); a job that went OK since then is skipped by the sweep itself
    old_only = Path(ONLY_OUT).read_bytes()
    old = json.loads(Path(JOBS_OUT).read_bytes())
    oj = {j["job_id"]: j for j in old["jobs"]}
    drift = [j for j in by if {k: v for k, v in by[j].items() if k != "after"} != {k: v for k, v in oj[j].items() if k != "after"}]
    if drift or old["meta"]["redraw_of"]["jobs_sha256"] != JSHA:
        sys.exit(f"REFUSED: {JOBS_OUT} is not the frozen list minus 'after' ({len(drift)} jobs differ)")
    print(json.dumps({**plan, "note": f"resume: kept the first plan ({len(old_only.splitlines())} jobs)",
                      "jobs_sha256": hashlib.sha256(Path(JOBS_OUT).read_bytes()).hexdigest()}))
    sys.exit(0)
Path(JOBS_OUT).write_bytes(body); Path(ONLY_OUT).write_bytes(only)
print(json.dumps({**plan, "jobs_sha256": hashlib.sha256(body).hexdigest()}))
