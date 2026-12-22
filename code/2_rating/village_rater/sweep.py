"""Run the frozen Village refire job list, one REPS run per job, through the registered experiment app.

Each job is ``<app> --non-interactive --seed S --data-dir D --spend-ledger L ... --set k=v``; the REPS runner records
the run, the budget guard reserves and settles every paid attempt in the shared ledger. This driver adds:
  * the job list: a frozen JSON (tools/freeze_jobs.py) whose sha256 must match --jobs-sha256; --scope picks
    changed-only (default) or everything; nothing is recomputed here;
  * before any run: every cell file the scope reads must still hash to the frozen cell_sha256 (these are the bytes
    the app reads, and it checks them again), and the leak preflight (leak_scan.preflight, as run_main.fire, with
    the cell source's LEAK_REVIEWED list) must find 0 blocking hits on exactly those cells;
  * curfew: no run starts between --curfew-start and --curfew-end Pacific (default 00-06, as run_main); in-flight
    runs finish; rc 2, rerun the same line to resume;
  * order (run_main.run_jobs): within each provider, slow judges first, then a seeded hash of the cell id; at most
    --max-per-provider runs of one provider at a time and --workers runs in all (2 by default);
  * money: a SOFT STOP below the ledger's hard cap: no job starts once committed spend (settled + open reservations,
    read from the ledger) plus the job's first reservation would pass --soft-stop; in-flight jobs finish under the
    hard cap (the guard). Stop also on the first ledger refusal (cap) or halt, as the BBB sweep; rc 2 (soft stop,
    cap, curfew) / 3 (halt). Every exit writes <state>.left.tsv: the jobs not OK, with their last status;
  * a state file bound to a fingerprint (jobs sha256, scope, pins, rates, app, attempts). Resume = the same line:
    jobs whose run ended OK are skipped; any other job (not run, failed, CTX_SKIP, cut short) runs again with the
    same seed and call keys, so replies already settled in the ledger replay without a new paid call.
It never calls a provider itself.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")
ORDER_SEED = 20261203                       # run_main.SEED: the order key f"{SEED}:order:{cell}"
SLOW = {"neon4": 42, "grok47": 23, "kimi26": 106}   # run_main.SLOW
DEFAULT_CONC = {"anthropic": 4, "openai": 4, "google-ai-studio": 6, "xai": 4, "siliconflow": 2, "moonshotai": 4}
SCOPES = ("changed-only", "everything")
EXTRA_DRAWS = 2
_RUN_LINE = re.compile(r"run (\S+) started")
_STORE_LINE = re.compile(r"store\s+(\S+)")


def sha256_file(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_jobs(path: str, expect_sha: str, scope: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = Path(path).read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != expect_sha:
        raise SystemExit(f"REFUSED: {path} sha256 {got} != --jobs-sha256 {expect_sha}")
    doc = json.loads(data)
    if scope not in SCOPES:
        raise SystemExit(f"--scope must be one of {SCOPES}")
    return doc["meta"], [j for j in doc["jobs"] if scope in j["scopes"]]


def job_params(job: dict[str, Any], cells_dir: str, model_prefix: str = "openrouter/") -> dict[str, Any]:
    """The app's params for one job (models.Params)."""
    return {"job_id": job["job_id"], "model": model_prefix + job["slug"], "provider_pin": job["provider_pin"],
            "instrument": job["instrument"], "fmt": job["fmt"], "cells_dir": cells_dir, "cell": job["cell"],
            "cell_sha256": job["cell_sha256"], "cut": job["cut"], "layout_seed": job["layout_seed"],
            "prompt_sha256": job["prompt_sha256"], "max_tokens": job["mt0"], "max_tokens_rerun": job["mt_top"],
            "extra_draws": EXTRA_DRAWS, "cache": job.get("cache", "none")}


def order_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """run_main.run_jobs: slow seats first, then sha256(f"{SEED}:order:{cell}"), phase, seat."""
    return sorted(jobs, key=lambda j: (-SLOW.get(j["seat"], 0),
                                       hashlib.sha256(f"{ORDER_SEED}:order:{j['cell']}".encode()).hexdigest(),
                                       j["phase"], j["seat"], j["part"]))


def in_curfew(start: int, end: int, now: datetime | None = None) -> bool:
    """run_main.curfew: start <= hour < end, Pacific; start >= end means no curfew."""
    h = (now or datetime.now(PT)).hour
    return start <= h < end if start < end else False


def check_cells(jobs: list[dict[str, Any]], cells_dir: str) -> tuple[int, list[str]]:
    """Every cell the jobs read still has its frozen sha256. -> (cells checked, mismatches)."""
    want: dict[str, str] = {}
    for j in jobs:
        if want.setdefault(j["cell"], j["cell_sha256"]) != j["cell_sha256"]:
            raise SystemExit(f"jobs file holds two sha256 for cell {j['cell']}")
    bad = [c for c, s in sorted(want.items()) if sha256_file(os.path.join(cells_dir, c + ".lines.json")) != s]
    return len(want), bad


def leak_preflight(cfg: dict[str, Any], cells: set[str], python: str = sys.executable) -> tuple[int, dict, dict, str]:
    """leak_scan.preflight on exactly these cells (run_main.fire's check), in a child python, with the cell
    source's reviewed list. -> (blocking hits, by term, examples, stdout)."""
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import leak_scan\n"
            "a = json.loads(sys.stdin.read())\n"
            "n, by, ex = leak_scan.preflight(set(a['cells']), cells_dir=a['cells_dir'], manifest=a['manifest'],"
            " first_seen=a['first_seen'], reviewed=a['reviewed'])\n"
            "print('PREFLIGHT_JSON ' + json.dumps({'n': n, 'by': by, 'ex': {k: str(v)[:300] for k, v in ex.items()}}))\n")
    payload = json.dumps({"cells": sorted(cells), "cells_dir": cfg["cells_dir"], "manifest": cfg["manifest"],
                          "first_seen": cfg["first_seen"], "reviewed": cfg["leak_reviewed"]})
    proc = subprocess.run([python, "-c", code, cfg["leak_scan_dir"]], input=payload, capture_output=True, text=True)
    line = [l for l in proc.stdout.splitlines() if l.startswith("PREFLIGHT_JSON ")]
    if proc.returncode or not line:
        raise SystemExit(f"leak preflight failed to run (rc {proc.returncode}): {proc.stderr[-800:]}")
    out = json.loads(line[0].split(" ", 1)[1])
    return out["n"], out["by"], out["ex"], "\n".join(l for l in proc.stdout.splitlines() if not l.startswith("PREFLIGHT_JSON"))


def ledger_status(ledger: str) -> tuple[int, str | None]:
    """(refusal count, halt reason), read straight from the ledger (as the BBB sweep)."""
    if not os.path.exists(ledger):
        return 0, None
    last: Exception | None = None
    for attempt in range(5):
        try:
            with contextlib.closing(sqlite3.connect(ledger, timeout=60)) as conn:
                try:
                    (n,) = conn.execute("SELECT COUNT(*) FROM refusals").fetchone()
                    row = conn.execute("SELECT value FROM meta WHERE key='halt'").fetchone()
                except sqlite3.OperationalError:
                    return 0, None
            return int(n), None if row is None else str(row[0])
        except sqlite3.OperationalError as exc:
            last = exc
            time.sleep(1 + attempt)
    return 0, f"sweep could not read the ledger after 5 tries: {last}"


def ledger_committed(ledger: str) -> float:
    """The guard's committed spend: settled cost + open and orphaned reservations at full value (spend.Ledger)."""
    if not os.path.exists(ledger):
        return 0.0
    with contextlib.closing(sqlite3.connect(f"file:{ledger}?mode=ro", uri=True, timeout=60)) as conn:
        try:
            (v,) = conn.execute("SELECT COALESCE(SUM(CASE WHEN state='reserved' THEN reserved_usd ELSE cost_usd END), 0)"
                                " FROM calls").fetchone()
        except sqlite3.OperationalError:
            return 0.0
    return float(v)


def write_left(path: str, jobs: list[dict[str, Any]], last: dict[str, dict[str, Any]]) -> collections.Counter:
    """job ids not OK (never started, or ended without OK), one per line with part, seat, cell and last status."""
    left = [j for j in jobs if not last.get(j["job_id"], {}).get("ok")]
    with open(path, "w") as fh:
        fh.write("# job_id\tpart\tseat\tcell\tlast_status\n")
        for j in left:
            e = last.get(j["job_id"])
            fh.write(f"{j['job_id']}\t{j['part']}\t{j['seat']}\t{j['cell']}\t"
                     f"{'never_started' if e is None else (e.get('status') or 'rc' + str(e.get('rc')))}\n")
    return collections.Counter((j["part"], j["seat"]) for j in left)


def run_result(run_dir: str | None) -> dict[str, Any]:
    """The job's end observation (status, ok, attempts) from a run's events.jsonl; {} if absent."""
    path = Path(run_dir or "") / "events.jsonl"
    if not run_dir or not path.exists():
        return {}
    end: dict[str, Any] = {}
    for line in path.read_text().splitlines():
        event = json.loads(line).get("event", {})
        data = event.get("data") if event.get("type") == "custom" else None
        if isinstance(data, dict) and data.get("phase") == "end":
            end = data
    return end


def app_revision(app: str) -> dict[str, str | None]:
    try:
        text = Path(app).read_text(errors="replace")
    except OSError:
        text = ""
    found = dict(re.findall(r"^export (REPS_[A-Z_]+)=(\S*)", text, re.M))
    return {"app": os.path.realpath(app), "source": found.get("REPS_SOURCE"),
            "experiment_bin": found.get("REPS_EXPERIMENT_BIN"), "fetch_ref": found.get("REPS_FETCH_REF")}


def read_state(path: str, fp: str) -> dict[str, dict[str, Any]]:
    """job_id -> its last run entry under this fingerprint; refuse another campaign's state file."""
    last: dict[str, dict[str, Any]] = {}
    if not os.path.exists(path):
        return last
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("fingerprint") != fp:
            raise SystemExit(f"{path} belongs to another campaign (fingerprint {entry.get('fingerprint')!r}, this one "
                             f"{fp!r}); use a new --state file")
        if entry.get("type") == "run":
            last[entry["job_id"]] = entry
    return last


def reservation_usd(job: dict[str, Any], rate_row: dict[str, Any], mt: int) -> float:
    """The guard's per-attempt reservation for this job's request (spend.max_call_cost, run_main body)."""
    from reps_experiment.spend import Rate, max_call_cost
    rate = Rate(float(rate_row["pricing"]["prompt"]), float(rate_row["pricing"]["completion"]),
                rate_row.get("max_completion_tokens"), rate_row.get("route_max_output_tokens"))
    # the prompt text is not in the jobs file; the guard's input bound depends only on the message's JSON byte length,
    # which the freeze stored (message_bytes), so an ASCII stand-in of that length gives the same reservation
    pad = job["message_bytes"] - len(json.dumps({"role": "user", "content": ""}, ensure_ascii=False).encode())
    kw = {"model": job["slug"], "max_tokens": mt, "messages": [{"role": "user", "content": "x" * pad}],
          "extra_body": {"provider": {"order": [job["provider_pin"]], "allow_fallbacks": False, "data_collection": "deny"},
                         "usage": {"include": True}}}
    return max_call_cost(kw, rate)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="village-rater-sweep", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", required=True, help="$(nix-build --no-out-link -A exec.village-rater)")
    ap.add_argument("--jobs", required=True, help="frozen job list (tools/freeze_jobs.py)")
    ap.add_argument("--jobs-sha256", required=True, help="its sha256; any other file is refused")
    ap.add_argument("--cell-source", required=True, help="launch/cell-source.json: cells_dir, leak preflight paths")
    ap.add_argument("--scope", choices=SCOPES, default="changed-only",
                    help="changed-only: old 14 judges + IPIP on the changed cells, 4 peers on all 599 (one ledger); "
                         "everything: every cell")
    ap.add_argument("--parts", default="old14,peers4,ipip4", help="comma subset of old14,peers4,ipip4")
    ap.add_argument("--only-jobs", metavar="FILE", default=None, help="run only these job ids (one per line): pilot")
    ap.add_argument("--seed", type=int, default=1, help="REPS run seed (call-key scope); keep it for a resume")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--workers-max", type=int, default=8,
                    help="bound on --workers (default 8, as the 12-06 refire); raising it is a deliberate switch, <= 32")
    ap.add_argument("--ipip-spend-ledger", default=None,
                    help="second ledger: ipip50 jobs settle here, every other job in --spend-ledger (one driver, one "
                         "pass, so a log's Cattell and IPIP calls can run back to back for the prompt cache)")
    ap.add_argument("--ipip-spend-cap", type=float, default=None)
    ap.add_argument("--ipip-soft-stop", type=float, default=None)
    ap.add_argument("--max-per-provider", default=None, metavar="JSON",
                    help=f"per-provider run limits (default run_main's {DEFAULT_CONC}, each capped at --workers)")
    ap.add_argument("--state", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--spend-ledger", required=True)
    ap.add_argument("--spend-rates", required=True)
    ap.add_argument("--provider-pins", required=True)
    ap.add_argument("--spend-cap", type=float, required=True)
    ap.add_argument("--spend-max-attempts", type=int, default=3)
    ap.add_argument("--soft-stop", type=float, required=True, metavar="USD",
                    help="start no new job once the ledger's committed spend (settled + open reservations) plus that "
                         "job's first reservation would pass this; must be below --spend-cap. In-flight jobs finish "
                         "under the hard cap. The jobs left are written to <state>.left.tsv")
    ap.add_argument("--curfew-start", type=int, default=0)
    ap.add_argument("--curfew-end", type=int, default=6)
    ap.add_argument("--mock", action="store_true",
                    help="send to mock/<slug> instead of openrouter/<slug> (wiring smoke only; no ledger, no provider)")
    ap.add_argument("--no-leak-preflight", action="store_true", help="only with --mock")
    ap.add_argument("--credential", action="append", default=[], help="passed to the app, SET=NAME")
    ap.add_argument("--dry-run", action="store_true", help="checks + plan + first commands; runs nothing")
    a = ap.parse_args(argv)
    if not 1 <= a.workers_max <= 32:
        raise SystemExit("--workers-max must be in 1..32")
    if not 1 <= a.workers <= a.workers_max:
        raise SystemExit(f"--workers must be in 1..{a.workers_max} (--workers-max)")
    if a.no_leak_preflight and not a.mock:
        raise SystemExit("--no-leak-preflight is for mock smokes only")
    cfg = json.loads(Path(a.cell_source).read_text())
    meta, jobs = load_jobs(a.jobs, a.jobs_sha256, a.scope)
    parts = {p.strip() for p in a.parts.split(",") if p.strip()}
    if parts - {"old14", "peers4", "ipip4"}:
        raise SystemExit(f"--parts: unknown {sorted(parts - {'old14', 'peers4', 'ipip4'})}")
    jobs = [j for j in jobs if j["part"] in parts]
    two = a.ipip_spend_ledger is not None
    if two and (a.ipip_spend_cap is None or a.ipip_soft_stop is None):
        raise SystemExit("--ipip-spend-ledger needs --ipip-spend-cap and --ipip-soft-stop")
    if two and os.path.realpath(a.ipip_spend_ledger) == os.path.realpath(a.spend_ledger):
        raise SystemExit("--ipip-spend-ledger must be another file than --spend-ledger")
    if a.only_jobs:
        want = [l.strip() for l in Path(a.only_jobs).read_text().splitlines() if l.strip() and not l.startswith("#")]
        have = {j["job_id"] for j in jobs}
        missing = [w for w in want if w not in have]
        if missing or not want:
            raise SystemExit(f"--only-jobs: {len(missing)} id(s) not in this scope/parts, e.g. {missing[:3]}; or empty")
        jobs = [j for j in jobs if j["job_id"] in set(want)]
    if meta["cell_source"]["cells_dir"] != cfg["cells_dir"]:
        raise SystemExit(f"REFUSED: the jobs were frozen from {meta['cell_source']['cells_dir']}, the cell source says "
                         f"{cfg['cells_dir']}")
    pin_file = json.loads(Path(a.provider_pins).read_text())
    rates = {r["id"]: r for r in json.loads(Path(a.spend_rates).read_text())["data"]}
    slugs = sorted({j["slug"] for j in jobs})
    bad_pin = [s for s in slugs if s not in pin_file["pins"] or pin_file["pins"][s]["order"] !=
               [next(j["provider_pin"] for j in jobs if j["slug"] == s)]]
    if bad_pin:
        raise SystemExit(f"REFUSED: pin file has no pin, or another pin than run_main, for {bad_pin}")
    if [s for s in slugs if s not in rates]:
        raise SystemExit(f"REFUSED: no rate for {[s for s in slugs if s not in rates]}")
    over = sorted({j["slug"] for j in jobs if (rates[j["slug"]].get("max_completion_tokens") or 0) < j["mt_top"]})
    if over:
        raise SystemExit(f"REFUSED: the 2x rerun max_tokens is above the route limit for {over}")
    if not a.mock and not a.dry_run and not (pin_file.get("verified") is True and pin_file.get("slugs_checked") is True):
        raise SystemExit(f"REFUSED: {a.provider_pins} is not marked verified (refresh endpoints, tools/build_launch.py "
                         "--verified)")
    from reps_experiment.spend import HARD_CAP_USD
    if a.spend_cap > HARD_CAP_USD:
        raise SystemExit(f"--spend-cap above the REPS hard cap (${HARD_CAP_USD:,.0f} per ledger)")
    if not 0 < a.soft_stop < a.spend_cap:
        raise SystemExit("--soft-stop must be above 0 and below --spend-cap")
    if two:
        if a.ipip_spend_cap > HARD_CAP_USD:
            raise SystemExit(f"--ipip-spend-cap above the REPS hard cap (${HARD_CAP_USD:,.0f} per ledger)")
        if not 0 < a.ipip_soft_stop < a.ipip_spend_cap:
            raise SystemExit("--ipip-soft-stop must be above 0 and below --ipip-spend-cap")

    def ledger_of(job: dict[str, Any]) -> tuple[str, float, float]:
        """(ledger, hard cap, soft stop) for this job: ipip50 -> the IPIP ledger when one is given."""
        if two and job["instrument"] == "ipip50":
            return a.ipip_spend_ledger, a.ipip_spend_cap, a.ipip_soft_stop
        return a.spend_ledger, a.spend_cap, a.soft_stop
    ledgers = [a.spend_ledger] + ([a.ipip_spend_ledger] if two else [])
    by_id = {j["job_id"]: j for j in jobs}
    bad_after = [j["job_id"] for j in jobs if j.get("after") and (j["after"] not in by_id
                 or by_id[j["after"]]["provider_pin"] != j["provider_pin"])]
    if bad_after:
        raise SystemExit(f"REFUSED: 'after' names a job not in this scope or on another provider: {bad_after[:3]}")
    conc = dict(DEFAULT_CONC)
    if a.max_per_provider:
        conc.update(json.loads(a.max_per_provider))
    limit = {p: max(1, min(n, a.workers)) for p, n in conc.items()}

    fp_config = {"sweep": 1, "jobs_sha256": a.jobs_sha256, "scope": a.scope, "parts": sorted(parts),
                 "only_jobs_sha256": sha256_file(a.only_jobs) if a.only_jobs else None, "seed": a.seed,
                 "pins_sha256": sha256_file(a.provider_pins), "rates_sha256": sha256_file(a.spend_rates),
                 "max_attempts": a.spend_max_attempts, "app": app_revision(a.app), "mock": a.mock,
                 "cell_source_sha256": sha256_file(a.cell_source), "two_ledgers": two}
    # recorded, not identity: the soft stop changes when the sweep stops, not what a request is
    fp = hashlib.sha256(json.dumps(fp_config, sort_keys=True).encode()).hexdigest()

    # ---- money picture (printed, never enforced here: the ledger enforces)
    res = {j["job_id"]: reservation_usd(j, rates[j["slug"]], j["mt0"]) for j in jobs}
    by_part = collections.Counter(j["part"] for j in jobs)
    big = sorted(((v, k) for k, v in res.items()), reverse=True)[:1]
    print(f"sweep: fingerprint {fp[:12]}; scope {a.scope}; parts {sorted(parts)}; jobs {len(jobs)} {dict(by_part)}; "
          f"workers {a.workers}; per-provider {limit}", file=sys.stderr)
    print(f"sweep: per-attempt reservation (guard bound) mean ${sum(res.values()) / max(len(res), 1):.2f}, largest "
          f"${big[0][0]:.2f} ({big[0][1] if big else '-'}); each 429/5xx attempt keeps its full reservation", file=sys.stderr)

    # ---- the bytes: cell sha256, then the leak preflight on exactly these cells
    cells_dir = cfg["cells_dir"]
    n_cells, bad = check_cells(jobs, cells_dir)
    if bad:
        raise SystemExit(f"REFUSED: {len(bad)} of {n_cells} cell files changed since the freeze, e.g. {bad[:5]}")
    print(f"sweep: cell bytes: {n_cells} cell files == frozen sha256", file=sys.stderr)
    if not a.no_leak_preflight:
        n, by, ex, text = leak_preflight(cfg, {j["cell"] for j in jobs})
        print(f"sweep: leak preflight ({cfg['leak_reviewed']}): {n_cells} cells, {n} blocking hits {by or ''}"
              + (f"\n{text}" if text else ""), file=sys.stderr)
        if n:
            raise SystemExit(f"REFUSED: identity leaks in cells to be sent: {by}; e.g. {ex}")

    prefix = "mock/" if a.mock else "openrouter/"
    base0 = [a.app, "--non-interactive", "--seed", str(a.seed), "--data-dir", a.data_dir]
    for credential in a.credential:
        base0 += ["--credential", credential]

    def command(job: dict[str, Any]) -> list[str]:
        args = list(base0)
        if not a.mock:
            ledger, cap, _ = ledger_of(job)
            args += ["--spend-ledger", ledger, "--spend-rates", a.spend_rates, "--provider-pins", a.provider_pins,
                     "--spend-cap", repr(cap), "--spend-max-attempts", str(a.spend_max_attempts)]
        for key, value in job_params(job, cells_dir, prefix).items():
            args += ["--set", f"{key}={json.dumps(value, separators=(',', ':'))}"]
        return args

    done_before = read_state(a.state, fp)
    todo_all = [j for j in jobs if not done_before.get(j["job_id"], {}).get("ok")]
    todo_ids = {j["job_id"] for j in todo_all}
    # order: leaders by run_main's rule; each job with "after" (its log's Cattell call) placed right behind its leader,
    # so that it is the first to start when the leader ends (prompt cache: same log prefix, same judge, same pin)
    followers = collections.defaultdict(list)
    for j in todo_all:
        if j.get("after") and j["after"] in todo_ids:
            followers[j["after"]].append(j)
    todo = []
    for j in order_jobs([j for j in todo_all if not (j.get("after") and j["after"] in todo_ids)]):
        todo.append(j); todo += followers.get(j["job_id"], [])
    assert len(todo) == len(todo_all)
    print(f"sweep: {len(jobs) - len(todo)} jobs already OK in {a.state}; {len(todo)} to run", file=sys.stderr)
    if a.dry_run:
        for j in todo[:5]:
            print(shlex.join(command(j)))
        return 0
    if in_curfew(a.curfew_start, a.curfew_end):
        print(f"sweep: curfew {a.curfew_start:02d}-{a.curfew_end:02d} PT (now {datetime.now(PT):%H:%M}); no run started",
              file=sys.stderr)
        return 2

    lock_handles = []
    for ledger in ledgers:
        lock_handles.append(open(ledger + ".driver.lock", "a+"))
        try:
            fcntl.flock(lock_handles[-1], fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(f"another sweep holds {ledger}.driver.lock")
    start_refusals = {}
    for ledger in ledgers:
        start_refusals[ledger], halt = ledger_status(ledger)
        if halt:
            raise SystemExit(f"ledger {ledger} halted: {halt}\nCheck it, then clear it with a person's note")
    with open(a.state, "a") as handle:
        handle.write(json.dumps({"type": "campaign", "fingerprint": fp, "config": fp_config, "soft_stop": a.soft_stop,
                                 "spend_cap": a.spend_cap, "workers": a.workers, "jobs": len(jobs),
                                 "todo": len(todo), "started_at": time.time(), "pid": os.getpid()}) + "\n")

    stop = threading.Event()
    reason: list[str] = []
    lock = threading.Lock()
    slots = threading.Condition(lock)
    running: collections.Counter[str] = collections.Counter()
    counts = collections.Counter()

    finished: set[str] = set()

    def check_stop() -> None:
        for ledger in ledgers:
            refused, halted = ledger_status(ledger)
            if halted:
                reason.append(f"halt: {halted} ({ledger})"); stop.set()
            elif refused > start_refusals[ledger]:
                reason.append(f"budget: {ledger} refused a reservation (cap)"); stop.set()

    def run_one(job: dict[str, Any]) -> None:
        try:
            check_stop()
            if stop.is_set():
                return
            started = time.time()
            proc = subprocess.run(command(job), stdin=subprocess.DEVNULL, capture_output=True, text=True)
            run_id = _RUN_LINE.search(proc.stderr); store = _STORE_LINE.search(proc.stderr)
            run_dir = store.group(1) if store else None
            end = run_result(run_dir)
            entry = {"type": "run", "fingerprint": fp, "job_id": job["job_id"], "rc": proc.returncode,
                     "ok": bool(proc.returncode == 0 and end.get("ok") == 1), "status": end.get("status"),
                     "attempts": end.get("attempts"), "run_id": run_id.group(1) if run_id else None,
                     "run_dir": run_dir, "started_at": started, "seconds": round(time.time() - started, 2),
                     "stderr_tail": proc.stderr[-800:] if proc.returncode else None}
            with lock:
                with open(a.state, "a") as handle:
                    handle.write(json.dumps(entry) + "\n")
                counts["ok" if entry["ok"] else f"not_ok:{entry['status'] or 'rc' + str(proc.returncode)}"] += 1
            print(f"{time.strftime('%H:%M:%S')} {job['part']:6} {job['seat']:10} {job['cell'][:44]:44} rc {proc.returncode} "
                  f"{entry['status']} a{entry['attempts']} {entry['seconds']}s", file=sys.stderr, flush=True)
            check_stop()
        finally:
            with slots:
                running[job["provider_pin"]] -= 1
                finished.add(job["job_id"])
                slots.notify_all()

    pending = list(todo)
    futures = []
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        with slots:
            while pending and not stop.is_set():
                if in_curfew(a.curfew_start, a.curfew_end):
                    reason.append(f"curfew {a.curfew_start:02d}-{a.curfew_end:02d} PT"); stop.set(); break
                pick = None
                if sum(running.values()) < a.workers:
                    pick = next((i for i, j in enumerate(pending)
                                 if running[j["provider_pin"]] < limit.get(j["provider_pin"], 1)
                                 and not (j.get("after") in todo_ids and j.get("after") not in finished)), None)
                if pick is None:
                    slots.wait(5)
                    continue
                job = pending[pick]
                if not a.mock:
                    ledger, _, soft = ledger_of(job)
                    committed = ledger_committed(ledger)
                    if committed + res[job["job_id"]] > soft:
                        reason.append(f"soft stop ({ledger}): committed ${committed:.2f} + next reservation "
                                      f"${res[job['job_id']]:.2f} > ${soft:.2f}")
                        stop.set(); break
                pending.pop(pick)
                running[job["provider_pin"]] += 1
                futures.append(pool.submit(run_one, job))
    for future in futures:
        future.result()
    last = read_state(a.state, fp)
    ok = sum(1 for j in jobs if last.get(j["job_id"], {}).get("ok"))
    not_ok = collections.Counter(last[j["job_id"]].get("status") or "rc" for j in jobs
                                 if j["job_id"] in last and not last[j["job_id"]].get("ok"))
    left = write_left(a.state + ".left.tsv", jobs, last)
    summary = {"jobs": len(jobs), "ok": ok, "not_ok_by_status": dict(not_ok), "left_file": a.state + ".left.tsv",
               "left_by_part": dict(collections.Counter(p for (p, _), n in left.items() for _ in range(n))),
               "committed_usd": None if a.mock else {l: round(ledger_committed(l), 4) for l in ledgers},
               "never_started": sum(1 for j in jobs if j["job_id"] not in last),
               "this_pass": dict(counts), "stopped": reason[0] if reason else None}
    print(json.dumps(summary))
    if reason and reason[0].startswith("halt"):
        return 3
    if reason:
        return 2
    return 0 if ok == len(jobs) else 3


if __name__ == "__main__":
    sys.exit(main())
