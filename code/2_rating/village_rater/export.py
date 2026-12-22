"""Export a Village refire's REPS runs to run_main's raw.jsonl, so analyze_main.py and score_ipip.py /
score_ocean_v3.py read them unchanged. $0, reads only.

For each job of the scope, the LAST run the sweep state file records for it is read (its events.jsonl): one
run_main record per attempt observation, in attempt order, with the job's frozen fields (agent, seat, layout, ...)
joined from the job list. A job never run has no record (run_main: a job never sent has none). Cost = the
provider-reported usage.cost; with none, tokens x the seat's list price and cost_estimated true (run_main's rule).
Each record is audited against the run's llm.call event for the same attempt: the prompt sha256, max_tokens and the
OpenRouter fields sent must be the job's (a mismatch stops the export).

Out: OUT/cattell/raw.jsonl (old14 + peers4, phase main, format anchored) and OUT/ipip/raw.jsonl (phase ipip, format
ipip50b2), each with planned_skips.jsonl (cattell) and export.json (counts, sources).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from . import core
from .sweep import load_jobs, read_state


def run_events(run_dir: str) -> list[dict[str, Any]]:
    return [json.loads(l) for l in (Path(run_dir) / "events.jsonl").read_text().splitlines() if l.strip()]


def is_ipip(job: dict[str, Any]) -> bool:
    return job["instrument"] == "ipip50"


def _text(content: Any) -> str:
    return content if isinstance(content, str) else "".join(p.get("text", "") for p in (content or []))


def records_for(job: dict[str, Any], run_label: str, events: list[dict[str, Any]],
                tags: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    head = None; attempts = []; calls = []; start = {}; run_id = None
    for env in events:
        ev = env.get("event", {})
        if ev.get("type") == "run.start":
            start = ev; run_id = env.get("run")
        if ev.get("type") == "custom" and isinstance(ev.get("data"), dict):
            d = ev["data"]
            if d.get("phase") == "job": head = d
            elif d.get("phase") == "attempt": attempts.append((env, d))
        elif ev.get("type") == "llm.call":
            calls.append(ev)
    if head is None or head.get("job_id") != job["job_id"] or head.get("prompt_sha256") != job["prompt_sha256"]:
        raise SystemExit(f"{job['job_id']}: run head missing or not this job")
    out = []
    for k, (env, d) in enumerate(attempts):
        if d["attempt"] != k:
            raise SystemExit(f"{job['job_id']}: attempt {d['attempt']} out of order")
        n429 = 0
        if k < len(calls):        # one llm.call event per attempt (errors included), in order
            req = (calls[k].get("call") or {}).get("request") or {}
            msgs = req.get("messages") or []
            want = core.sdk_kwargs(job["slug"], job["provider_pin"], "", d["max_tokens"])
            content = msgs[0].get("content") if len(msgs) == 1 else None
            cache_ok = (isinstance(content, str) if job.get("cache", "none") == "none" else
                        isinstance(content, list) and len(content) == 2
                        and content[0].get("cache_control") == {"type": "ephemeral"}
                        and core.sha256_text(content[0].get("text", "")) == job.get("prefix_sha256"))
            if not (len(msgs) == 1 and cache_ok and core.sha256_text(_text(content)) == job["prompt_sha256"]
                    and req.get("max_tokens") == d["max_tokens"] and req.get("extra_body") == want["extra_body"]
                    and "max_completion_tokens" not in req and "seed" not in req and "temperature" not in req):
                raise SystemExit(f"{job['job_id']} attempt {k}: the llm.call request is not the job's run_main body")
            sp = ((calls[k].get("metadata") or {}).get("reps_spend") or {})
            n429 = sum(1 for x in sp.get("attempts") or [] if x.get("outcome") == "http_429")
        else:   # ChatClient emits one llm.call per request, failed ones included
            raise SystemExit(f"{job['job_id']}: attempt {k} has no llm.call event")
        body = core.request_body(job["slug"], job["provider_pin"], "", d["max_tokens"])
        u = d.get("usage") or {}
        ptd = u.get("prompt_tokens_details") or {}
        rec = {"run": run_label, "cid": job["job_id"], "phase": job["phase"], "cell": job["cell"], "agent": job["agent"],
               "agent_lab": job["agent_lab"], "day": job["day"], "room": job["room"], "room_day": job["room_day"],
               "era": job["era"], "smoke_cell": job["smoke_cell"], "seat": job["seat"], "model": job["slug"],
               "judge_lab": job["judge_lab"], "provider_pin": job["provider_pin"], "effort": job["effort"],
               "trim_policy": job["trim_policy"], "text_tag": job["tag"], "cut": job["cut"], "own_cut": job["own_cut"],
               "cell_cut_any": job["cell_cut_any"], "sensitivity": job["sensitivity"], "format": job["format"],
               "instrument": job["instrument_label"], "seat_label": job["seat_label"], "attempt": k,
               "max_tokens": d["max_tokens"], "order": job["order"], "flipped": job["flipped"],
               "seed": job["layout_seed"], "prompt_chars": job["prompt_chars"], "prompt_sha256": job["prompt_sha256"],
               "ts": env.get("ts", "")[:19] + "Z", "ok": bool(d["ok"]), "status": d["status"], "cost": 0.0,
               "n429": n429, "latency_s": d.get("latency_s"),
               "request": {k2: v for k2, v in body.items() if k2 != "messages"},
               # provenance on every row (step 10): the REPS run, its condition (the params fingerprint), the
               # experiment source hash, the REPS fetch ref (the repo commit when the app was built with repsRev),
               # and the campaign / ledger / job-list ids given to the export
               "reps_run": run_id, "reps_condition": start.get("condition"), "reps_source": start.get("source"),
               "reps_fetch_ref": start.get("fetch_ref") or (start.get("runtime") or {}).get("fetch_ref"),
               "instrument_id": job["instrument"], "cache_mode": job.get("cache", "none"),
               "cached_tokens": ptd.get("cached_tokens"), "cache_write_tokens": ptd.get("cache_write_tokens"),
               **(tags or {})}
        for key in ("response", "served_model", "served_provider", "finish_reason", "answer", "usage", "parsed",
                    "scores", "error"):
            if key in d: rec[key] = d[key]
        if "usage" in d:          # a reply was read (run_main sets cost from it; else the attempt cost 0)
            c = d.get("cost")
            if c is None:
                u = d.get("usage") or {}
                c = ((u.get("prompt_tokens") or 0) * job["price_in_per_m"]
                     + (u.get("completion_tokens") or 0) * job["price_out_per_m"]) / 1e6
                rec["cost_estimated"] = True
            rec["cost"] = float(c)
        if "served_provider" in d:
            rec["provider_mismatch"] = (d.get("served_provider") or "").lower().replace(" ", "").replace("-", "") not in \
                job["provider_pin"].lower().replace("-", "")
        out.append(rec)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="village-rater-export", description=__doc__.split("\n")[0])
    ap.add_argument("--jobs", required=True); ap.add_argument("--jobs-sha256", required=True)
    ap.add_argument("--scope", default="changed-only"); ap.add_argument("--state", required=True)
    ap.add_argument("--fingerprint", required=True, help="the sweep fingerprint (first line of its state file)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-cattell", required=True, help="raw.jsonl 'run' label for the Cattell records")
    ap.add_argument("--run-ipip", required=True, help="raw.jsonl 'run' label for the IPIP records")
    ap.add_argument("--reuse-cattell", default=None, metavar="JSONL",
                    help="changed-only: run-14 records for the untouched (cell, judge) pairs that PASSED the gate's reuse "
                         "check (gate/reuse_cattell.jsonl); appended as they are (their run label stays run-14's)")
    ap.add_argument("--reuse-ipip", default=None, metavar="JSONL", help="the same for ocean172 (gate/reuse_ipip.jsonl)")
    ap.add_argument("--campaign", default=None, help="campaign id written on every row (e.g. village-36-reps-1207)")
    ap.add_argument("--ledger-cattell", default=None, help="ledger path written on Cattell rows")
    ap.add_argument("--ledger-ipip", default=None, help="ledger path written on IPIP rows")
    ap.add_argument("--lib-commit", default=None, help="the REPS repo commit the app was built from (git rev-parse HEAD)")
    a = ap.parse_args(argv)
    meta, jobs = load_jobs(a.jobs, a.jobs_sha256, a.scope)
    state = read_state(a.state, a.fingerprint)
    out = {"cattell": [], "ipip": []}
    counts = collections.Counter()
    for job in jobs:
        entry = state.get(job["job_id"])
        if not entry or not entry.get("run_dir") or not os.path.exists(os.path.join(entry["run_dir"], "events.jsonl")):
            counts["no_run"] += 1
            continue
        tags = {"campaign": a.campaign, "jobs_sha256": a.jobs_sha256, "sweep_fingerprint": a.fingerprint,
                "lib_commit": a.lib_commit, "ledger": a.ledger_ipip if is_ipip(job) else a.ledger_cattell}
        recs = records_for(job, a.run_ipip if is_ipip(job) else a.run_cattell, run_events(entry["run_dir"]), tags)
        out["ipip" if is_ipip(job) else "cattell"].extend(recs)
        counts["jobs_ok" if recs and recs[-1]["ok"] else "jobs_not_ok"] += 1
        counts["records"] += len(recs)
    for name, path in (("cattell", a.reuse_cattell), ("ipip", a.reuse_ipip)):
        if not path:
            continue
        mine = {r["cid"] for r in out[name]}
        reuse = [json.loads(l) for l in open(path) if l.strip()]
        clash = sorted({r["cid"] for r in reuse} & mine)
        if clash:
            raise SystemExit(f"--reuse-{name}: {len(clash)} pair(s) also refired, e.g. {clash[:3]}; refusing to mix")
        out[name].extend(reuse)
        counts[f"reused_{name}_records"] += len(reuse)
        counts[f"reused_{name}_pairs"] += len({r["cid"] for r in reuse})
    for name, recs in out.items():
        d = Path(a.out) / name; d.mkdir(parents=True, exist_ok=True)
        with open(d / "raw.jsonl", "w", encoding="utf-8") as fh:
            for r in recs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        if name == "cattell":
            with open(d / "planned_skips.jsonl", "w") as fh:
                for ph, c, s in meta.get("old14_skips_frozen", []) + meta.get("peers4_skips", []) + meta.get("planned_skips", []):
                    fh.write(json.dumps({"phase": ph, "cell": c, "seat": s, "why": "prompt + 20,000 > context"}) + "\n")
        (d / "export.json").write_text(json.dumps({
            "jobs": a.jobs, "jobs_sha256": a.jobs_sha256, "scope": a.scope, "state": a.state,
            "records": len(recs), "ok_jobs": len({r["cid"] for r in recs if r["ok"]}),
            "spend_usd_records": round(sum(r["cost"] for r in recs), 6),
            "raw_sha256": hashlib.sha256((d / "raw.jsonl").read_bytes()).hexdigest()}, indent=1))
    print(json.dumps({"scope": a.scope, "jobs": len(jobs), **counts,
                      "cattell_records": len(out["cattell"]), "ipip_records": len(out["ipip"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
