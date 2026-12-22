#!/usr/bin/env python3
"""The $0 parity gate for the Village REPS port. No provider, no network beyond 127.0.0.1, no paid call.

Each subcommand writes OUT/<name>.json (counts, denominators, failures) and exits 0 on PASS, 1 on FAIL. Each takes
--mutant NAME to run the same check against a deliberately broken port; a mutant run must FAIL (that is how the
gate shows it can fail).

  prompts   (a) for EVERY job of the full refire: the adapter's prompt (main.load_prompt from the cell file) has the
            sha256 of run_main.prompt_of / run_ipip.prompt_of on run_main's OWN plan (rebuilt here, matched by cid);
            and == run-14's recorded prompt_sha256 for every old-14 job on the cells fix1-8 did not touch; and, with the
            ocean172 run id as the order label, == ocean172's recorded prompt_sha256 on the untouched IPIP cells.
            Mutants: template (one character of the Cattell frame changed), seed (layout seed fields swapped).
  bodies    (b) for EVERY job: main.run with the real ChatClient, the REPS budget guard (a scratch ledger, the launch
            pins and rates) and the SDK, against a local mock server that cuts the first reply off (finish length):
            the two HTTP bodies the SDK sends == run_main.request_body(seat, run_main's prompt, mt0) and (.., mt_top).
            --shard i/n splits the jobs. Mutants: bbb_llm (the bbb llm.py: the pin replaces provider{}),
            client_max_tokens (ChatClient(max_tokens=10000), which renames max_tokens).
  skips     (c) run_main.plan(--trim skip) on the current cells reproduces run-14's 34 planned skips; the frozen old-14
            job set == run-14's own job set (its raw.jsonl cids). Mutant: reserve (OUTPUT_RESERVE 20,000 -> 60,000).
  draws     run_main.Runner.run_job (its own code, a scripted post()) and core.rate_loop give the same
            (status, max_tokens) sequence on every scripted reply sequence. Mutant: extra1 (1 extra draw, not 2).
  reuse     Reviewer 12-06: per (cell, judge) on the untouched cells, may run-14's (ocean172's) rating stand in for a
            refire? Same input hash, same judge ids, same scoring schema; lists every pair that fails.
            Mutant: one_bad (one run-14 record's served provider changed: exactly that pair must fail).
  secretscan  reps-runner verify's secrets scan over every job's prompt: lists the jobs whose CELL TEXT trips it
            (verify then FAILs on those runs whatever they did). Mutant: inject (a userinfo URL added to one prompt).
  budget    the money picture for the one-ledger plan (not a pass/fail): per-job expected $ from run-14 / ocean172
            real costs and the peers' projection, the guard's per-attempt reservation, and the jobs a soft stop
            leaves at +0/+2/+5/+10% cost.
"""
import argparse, collections, contextlib, hashlib, json, os, random, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import runmain_bridge as B  # noqa: E402

OCEAN_RUN = "village-ipip50-ocean172-1205"
OCEAN_RAW = "WORKDIR/village-ipip-1205/ocean172/raw.jsonl"


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def load_all(a):
    cfg, RM, P = B.load(a.cell_source)
    doc = json.loads(Path(a.jobs).read_bytes())
    return cfg, RM, P, doc["meta"], doc["jobs"]


def changed_set(cfg):
    return {l.split()[0] for l in open(cfg["changed_cells"]) if l.strip() and not l.startswith("#")}


def rm_plan(RM, P, cfg, label):
    """run_main's own job dicts by cid (old 14, peers 4) and run_ipip's (IPIP, the given order label)."""
    out = {}
    for j in RM.plan("all21", "skip", fmt="anchored", roster=None):
        out[j["cid"]] = ("cattell", j)
    for j in RM.plan("all21", "skip", fmt="anchored", roster=["opus46", "opus47", "sonnet46", "gpt51"]):
        out[j["cid"]] = ("cattell", j)
    cells = json.load(open(cfg["ipip_cells"]))["cells"]
    for j in P.jobs_rate(cells, label):
        out[j["cid"]] = ("ipip", j)
    return out


def rm_prompt(RM, P, kind, j):
    return RM.prompt_of(j) if kind == "cattell" else P.prompt_of(j)


def params_of(job, cfg, model_prefix="openrouter/"):
    from village_rater.sweep import job_params
    from village_rater.models import Params
    return Params.model_validate(job_params(job, cfg["cells_dir"], model_prefix))


def result(a, name, ok, body):
    body = {"check": name, "mutant": a.mutant, "verdict": "PASS" if ok else "FAIL",
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **body}
    os.makedirs(a.out, exist_ok=True)
    tag = name + (f".mutant-{a.mutant}" if a.mutant else "") + (f".shard{a.shard.replace('/', 'of')}" if getattr(a, "shard", None) else "")
    Path(a.out, tag + ".json").write_text(json.dumps(body, indent=1))
    print(json.dumps({k: v for k, v in body.items() if not isinstance(v, (list, dict)) or k == "counts"}))
    return 0 if ok else 1


# ---------------------------------------------------------------- (a) prompts
def cmd_prompts(a):
    cfg, RM, P, meta, jobs = load_all(a)
    from village_rater import core, main as M
    if a.mutant == "template":
        core.TEMPLATE30 = core.TEMPLATE30.replace("Agent X", "Agent  X", 1)
    if a.mutant == "seed":
        jobs = [dict(j, layout_seed=":".join([j["layout_seed"].split(":")[0], j["seat"], j["cell"]])
                     if j["instrument"] == "cattell30" else j["layout_seed"]) for j in jobs]
    if a.limit:
        jobs = jobs[:a.limit]
    rm = rm_plan(RM, P, cfg, cfg["ipip_order_label"])
    frozen_ids = {j["job_id"] for j in jobs}
    miss_plan = sorted(frozen_ids - set(rm))
    n = ok = 0; fails = []
    by_part = collections.Counter(); ok_part = collections.Counter()
    for j in sorted(jobs, key=lambda j: (j["cell"], j["job_id"])):
        n += 1; by_part[j["part"]] += 1
        kind, rj = rm.get(j["job_id"], (None, None))
        try:
            mine, _, _ = M.load_prompt(params_of(j, cfg))
            mine_sha = sha(mine)
        except ValueError as e:
            mine_sha = f"REFUSED: {str(e)[:120]}"
        theirs = sha(rm_prompt(RM, P, kind, rj)) if rj else None
        if theirs is not None and mine_sha == theirs == j["prompt_sha256"]:
            ok += 1; ok_part[j["part"]] += 1
        elif len(fails) < 50:
            fails.append({"job": j["job_id"], "adapter": mine_sha, "run_main": theirs, "frozen": j["prompt_sha256"]})
    # vs run-14 on the cells no fix touched (old 14)
    changed = changed_set(cfg)
    r14 = {}
    for l in open(cfg["run14_raw"]):
        r = json.loads(l); r14.setdefault(r["cid"], set()).add(r["prompt_sha256"])
    untouched = [j for j in jobs if j["part"] == "old14" and j["cell"] not in changed]
    u_ok = 0; u_fail = []
    for j in untouched:
        try:
            s = sha(M.load_prompt(params_of(j, cfg))[0])
        except ValueError:
            s = "REFUSED"
        if r14.get(j["job_id"]) == {s}: u_ok += 1
        elif len(u_fail) < 30: u_fail.append({"job": j["job_id"], "adapter": s, "run14": sorted(r14.get(j["job_id"], []))})
    # vs ocean172 on the untouched IPIP cells, with ocean172's own order label
    oc = {}
    for l in open(OCEAN_RAW):
        r = json.loads(l); oc.setdefault(r["cid"], set()).add((r["prompt_sha256"], r["seed"]))
    ip = [j for j in jobs if j["part"] == "ipip4" and j["cell"] not in changed]
    o_ok = 0; o_fail = []
    for j in ip:
        seed = f"20261205:{OCEAN_RUN}:{j['cell']}:{j['seat']}"
        lines = json.load(open(os.path.join(cfg["cells_dir"], j["cell"] + ".lines.json")))["lines"]
        p, _, _ = core.build_prompt("ipip50", "B2", lines, 0, seed)
        if oc.get(j["job_id"]) == {(sha(p), seed)}: o_ok += 1
        elif len(o_fail) < 30: o_fail.append({"job": j["job_id"], "adapter": sha(p), "ocean172": sorted(oc.get(j["job_id"], []))})
    n_untouched_cells = len({j["cell"] for j in untouched})
    passed = ok == n and not miss_plan and u_ok == len(untouched) and o_ok == len(ip) and n > 0
    return result(a, "prompts", passed, {
        "counts": {"jobs": n, "adapter==run_main==frozen": ok, "by_part": dict(by_part), "ok_by_part": dict(ok_part),
                   "frozen_ids_not_in_run_main_plan": len(miss_plan),
                   "old14_on_untouched_cells": len(untouched), "untouched_cells": n_untouched_cells,
                   "adapter==run14": u_ok, "ipip_on_untouched_cells": len(ip), "adapter(ocean172 label)==ocean172": o_ok},
        "fails": fails, "run14_fails": u_fail, "ocean172_fails": o_fail, "not_in_plan": miss_plan[:20]})


# ---------------------------------------------------------------- (b) bodies
def cmd_bodies(a):
    cfg, RM, P, meta, jobs = load_all(a)
    if a.mutant == "bbb_llm":
        assert "bbb-llm" in os.environ.get("PYTHONPATH", ""), "run the bbb_llm mutant with the overlay PYTHONPATH"
    from reps_events.event_socket import event_socket
    from reps_experiment import spend
    from reps_experiment.llm import ChatClient
    from reps_testing.mock_openai import MockServer, Plan
    from village_rater import main as M
    i, n_sh = (int(x) for x in a.shard.split("/"))
    jobs = sorted(jobs, key=lambda j: (j["cell"], j["job_id"]))
    jobs = [j for k, j in enumerate(jobs) if k % n_sh == i]
    if a.limit:
        jobs = jobs[:a.limit]
    rm = rm_plan(RM, P, cfg, cfg["ipip_order_label"])
    launch = HERE.parent / "launch"
    pins = json.loads((launch / "provider-pins.json").read_text())["pins"]
    reply = json.dumps({str(k): 3 for k in range(1, 51)})
    plan = Plan({"provider": {s: v["served"][0] for s, v in pins.items()}, "truncate": [1], "reply": reply, "cost": 0.0})
    tmp = tempfile.mkdtemp(prefix=f"gate-bodies-{i}-", dir=a.scratch)
    env = {"OPENROUTER_API_KEY": "mock", spend.ENV_LEDGER: os.path.join(tmp, "ledger.sqlite"), spend.ENV_CAP: str(spend.HARD_CAP_USD),
           spend.ENV_RATES: str(launch / "rates-openrouter.json"), spend.ENV_PINS: str(launch / "provider-pins.json"),
           spend.ENV_SCOPE: f"parity-gate-{i}", spend.ENV_MAX_ATTEMPTS: "3", spend.ENV_BACKOFF: "0"}
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(k, None)
    os.environ.update(env, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    factory = ChatClient
    if a.mutant == "client_max_tokens":
        factory = lambda *x, **k: ChatClient(*x, **{**k, "max_tokens": 10000})  # noqa: E731
    n = ok = 0; fails = []; counts = collections.Counter(); t0 = time.time()
    with MockServer(plan=plan) as server, event_socket(lambda ev: None) as sock:
        os.environ["OPENROUTER_BASE_URL"] = server.base_url
        os.environ["REPS_EVENT_SOCKET"] = sock
        for j in jobs:
            n += 1
            server.calls = 0; server.requests.clear()
            kind, rj = rm[j["job_id"]]
            prompt = rm_prompt(RM, P, kind, rj)
            want = [RM.request_body(j["seat"], prompt, j["mt0"]), RM.request_body(j["seat"], prompt, j["mt_top"])]
            err = None
            try:
                totals = M.run(params_of(j, cfg), client_factory=factory)
            except BaseException as e:      # noqa: BLE001  (a mutant may refuse or halt; that is a FAIL, not a crash)
                totals, err = None, repr(e)[:200]
            got = list(server.requests)
            good = (err is None and got == want and totals["ok"] == 1 and totals["attempts"] == 2
                    and totals["length_reruns"] == 1)
            counts["bodies_compared"] += len(got)
            if good: ok += 1; counts[j["part"]] += 1
            elif len(fails) < 30:
                diff = {}
                for k2, (g, w) in enumerate(zip(got, want)):
                    keys = sorted(set(g) | set(w))
                    diff[k2] = {key: [g.get(key) if key != "messages" else "...", w.get(key) if key != "messages" else "..."]
                                for key in keys if g.get(key) != w.get(key)}
                fails.append({"job": j["job_id"], "error": err, "n_bodies": len(got), "diff": diff})
            if n % 500 == 0:
                print(f"  shard {i}/{n_sh}: {n}/{len(jobs)} ({ok} ok) {time.time() - t0:.0f}s", flush=True)
    led = spend.Ledger(env[spend.ENV_LEDGER], spend.HARD_CAP_USD).summary()
    return result(a, "bodies", ok == n and n > 0, {
        "counts": {"jobs": n, "both_bodies_identical": ok, "http_bodies_compared": counts["bodies_compared"],
                   "ok_by_part": {k: v for k, v in counts.items() if k != "bodies_compared"},
                   "seconds": round(time.time() - t0)}, "scratch_ledger": led, "fails": fails})


# ---------------------------------------------------------------- (c) skips
def cmd_skips(a):
    cfg, RM, P, meta, jobs = load_all(a)
    if a.mutant == "reserve":
        RM.OUTPUT_RESERVE = 60000; RM.min_cut.cache_clear()
    frozen = {(x["phase"], x["cell"], x["seat"]) for x in map(json.loads, open(cfg["run14_skips"])) if x}
    sk = []
    RM.plan("all21", "skip", fmt="anchored", roster=None, skipped=sk)
    rec = set(sk)
    r14_cids = {json.loads(l)["cid"] for l in open(cfg["run14_raw"])}
    old = {j["job_id"] for j in jobs if j["part"] == "old14"}
    in_r14_skipped = [c for c in r14_cids if tuple(c.split(":")[:3]) in frozen]
    passed = rec == frozen and len(frozen) == 34 and old == r14_cids and not in_r14_skipped
    return result(a, "skips", passed, {
        "counts": {"run14_planned_skips": len(frozen), "recomputed_on_current_cells": len(rec),
                   "recomputed==run14": rec == frozen, "frozen_old14_jobs": len(old), "run14_job_cids": len(r14_cids),
                   "frozen_old14==run14_jobs": old == r14_cids, "run14_records_for_a_skipped_pair": len(in_r14_skipped),
                   "peers4_skips_frozen": len(meta["peers4_skips"])},
        "only_in_recomputed": sorted(map(list, rec - frozen)), "only_in_run14": sorted(map(list, frozen - rec)),
        "skips_by_seat": dict(collections.Counter(x[2] for x in frozen))})


# ---------------------------------------------------------------- draws: run_main's own loop vs core.rate_loop
def cmd_draws(a):
    cfg, RM, P, meta, jobs = load_all(a)
    import urllib.error, io
    from village_rater import core
    RM.time.sleep = lambda s: None
    RM.prompt_of = lambda j: "x" * 100
    sym = ["OK", "LENGTH", "EMPTY", "UNREADABLE", "E500", "E400", "CTX", "EXC"]
    ok30 = json.dumps({str(k): 4 for k in range(1, 31)})

    def reply(s):
        if s == "OK": return {"choices": [{"finish_reason": "stop", "message": {"content": ok30}}], "usage": {"cost": 0.001}, "model": "m", "provider": "P"}
        if s == "LENGTH": return {"choices": [{"finish_reason": "length", "message": {"content": "{\"1\": 4"}}], "usage": {"cost": 0.001}, "model": "m", "provider": "P"}
        if s == "EMPTY": return {"choices": [{"finish_reason": "stop", "message": {"content": "  "}}], "usage": {"cost": 0.001}, "model": "m", "provider": "P"}
        if s == "UNREADABLE": return {"choices": [{"finish_reason": "stop", "message": {"content": "I think 4."}}], "usage": {"cost": 0.001}, "model": "m", "provider": "P"}

    def http(code, txt):
        return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(txt.encode()))
    TXT = {"E500": (500, "upstream error"), "E400": (400, "invalid request"), "CTX": (400, "prompt is too long: exceeds maximum context")}
    rng = random.Random(20261206)
    seqs = set()
    for L in range(1, 4):
        import itertools
        seqs.update(itertools.product(sym, repeat=L))
    while len(seqs) < 4000:
        seqs.add(tuple(rng.choice(sym) for _ in range(rng.randint(4, 7))))
    seqs = sorted(seqs)
    n = same = 0; fails = []
    tmp = tempfile.mkdtemp(prefix="gate-draws-", dir=a.scratch)
    args = argparse.Namespace(cap=1e9, stop_at=1e9, curfew_start=0, curfew_end=0)
    for seat in ("opus55", "neon4", "gpt51"):
        mt0 = RM.MT0.get(seat, RM.MAX_TOKENS); mt_top = B.mt_top(RM, seat, mt0)
        for seq in seqs:
            seq = list(seq) + ["OK"] * 8          # never run out of replies
            out = os.path.join(tmp, "o"); os.makedirs(out, exist_ok=True)
            open(os.path.join(out, "raw.jsonl"), "w").close()
            runner = RM.Runner(args, out, "gate")
            it = iter(seq)

            def post(key, body, it=it):
                s = next(it)
                if s in TXT: raise http(*TXT[s])
                if s == "EXC": raise TimeoutError("timed out")
                return reply(s)
            runner.post = post
            j = {"cid": "c", "seat": seat, "mt0": mt0, "phase": "main", "cell": "c", "agent": "", "agent_lab": "",
                 "day": "", "room": "", "room_day": "", "era": "", "smoke_cell": None, "effort": "default",
                 "trim_policy": "skip", "tag": "full", "cut": 0, "own_cut": 0, "cell_cut_any": False, "sensitivity": False,
                 "fmt": "anchored", "order": list(RM.I.PID), "flipped": [], "seed": "s"}
            with contextlib.redirect_stdout(io.StringIO()):
                runner.run_job("k", j)
            theirs = [(r["status"], r["max_tokens"]) for r in map(json.loads, open(os.path.join(out, "raw.jsonl")))]
            it2 = iter(seq)

            def call(mt, it2=it2):
                s = next(it2)
                if s in TXT: raise core.CallError(f"HTTP {TXT[s][0]}: {TXT[s][1]}", TXT[s][0])
                if s == "EXC": raise core.CallError(repr(TimeoutError("timed out")))
                return reply(s)
            mine = [(r["status"], r["max_tokens"]) for r in core.rate_loop(
                call, core.parse30, core.decode30, list(RM.I.PID), [], mt0, mt_top,
                extra_draws=1 if a.mutant == "extra1" else core.EXTRA_DRAWS, sleep=lambda s: None)]
            n += 1
            if mine == theirs: same += 1
            elif len(fails) < 20: fails.append({"seat": seat, "replies": seq[:8], "run_main": theirs, "adapter": mine})
    return result(a, "draws", same == n and n > 0, {
        "counts": {"sequences": n, "identical": same, "symbols": sym, "seats": ["opus55", "neon4", "gpt51"]},
        "fails": fails,
        "not_compared": "HTTP 429 back-off (run_main: up to 12 waits inside one draw; REPS: the guard's attempts "
                        "inside one call key) and 5xx/transport retries inside the guard: transport, no reply content"})


# ---------------------------------------------------------------- reuse (reviewer 12-06): may run-14 stand in?
def cmd_reuse(a):
    cfg, RM, P, meta, jobs = load_all(a)
    from village_rater import core
    from reps_experiment.spend import Pin
    pins = json.loads((HERE.parent / "launch" / "provider-pins.json").read_text())["pins"]
    changed = changed_set(cfg)
    r14 = collections.defaultdict(list)
    for l in open(cfg["run14_raw"]):
        r = json.loads(l); r14[r["cid"]].append(r)
    oc = collections.defaultdict(list)
    for l in open(OCEAN_RAW):
        r = json.loads(l); oc[r["cid"]].append(r)
    if a.mutant == "one_bad":
        k = sorted(c for c in r14 if c.split(":")[1] not in changed)[0]
        for r in r14[k]: r["served_provider"] = "Someone Else"
    out = {"cattell": [], "ipip": []}; fails = []; counts = collections.Counter()
    for j in jobs:
        if j["cell"] in changed or j["part"] == "peers4":
            continue
        src, recs = ("ipip", oc.get(j["job_id"], [])) if j["part"] == "ipip4" else ("cattell", r14.get(j["job_id"], []))
        counts[f"{src}_pairs"] += 1
        oks = [r for r in recs if r.get("ok")]
        why = []
        if len(oks) != 1:
            why.append(f"{len(oks)} OK records")
        else:
            r = oks[0]
            lines = json.load(open(os.path.join(cfg["cells_dir"], j["cell"] + ".lines.json")))["lines"]
            if src == "cattell":
                seed = j["layout_seed"]; fmt, inst = "anchored", "cattell30"
            else:
                seed = f"20261205:{OCEAN_RUN}:{j['cell']}:{j['seat']}"; fmt, inst = "B2", "ipip50"
            p, order, flipped = core.build_prompt(inst, fmt, lines, 0, seed)
            # 1. same input
            if r["prompt_sha256"] != sha(p) or r["prompt_chars"] != len(p): why.append("input hash")
            if r.get("seed") != seed or list(r["order"]) != order or list(r["flipped"]) != flipped: why.append("layout")
            # 2. same judge ids
            pin = pins[j["slug"]]
            if (r["seat"], r["model"], r["provider_pin"], r["judge_lab"]) != (j["seat"], j["slug"], j["provider_pin"], j["judge_lab"]):
                why.append("judge id")
            if not Pin(order=tuple(pin["order"]), served=tuple(pin["served"])).accepts(r.get("served_provider")):
                why.append(f"served provider {r.get('served_provider')!r}")
            if not (r.get("served_model") or "").startswith(j["slug"]):
                why.append(f"served model {r.get('served_model')!r}")
            # 3. same scoring schema
            parse, decode = core.PARSERS[inst]
            parsed = parse(r.get("answer"))
            if (r["format"], r["instrument"], r["phase"], r["cut"], r["sensitivity"], r["effort"]) != \
                    (j["format"], j["instrument_label"], j["phase"], 0, False, "default"):
                why.append("schema fields")
            if parsed is None or parsed != r["parsed"] or decode(parsed, order, flipped) != r["scores"]:
                why.append("scores != re-decode")
            if r.get("finish_reason") == "length" or r["status"] != "OK":
                why.append("status")
        if why:
            counts[f"{src}_fail"] += 1
            fails.append({"pair": j["job_id"], "source": src, "why": why})
        else:
            counts[f"{src}_pass"] += 1
            out[src].extend(sorted(recs, key=lambda r: (r.get("ts", ""), r.get("attempt", 0))))
    if not a.mutant:
        for src, recs in out.items():
            with open(os.path.join(a.out, f"reuse_{src}.jsonl"), "w") as fh:
                for r in recs: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_pairs = counts["cattell_pairs"] + counts["ipip_pairs"]
    return result(a, "reuse", not fails and n_pairs > 0, {
        "counts": dict(counts), "untouched_cells": len({j["cell"] for j in jobs if j["cell"] not in changed}),
        "checks": ["input: prompt sha256 + chars of the adapter's rebuild == the record's; seed, order, flipped",
                   "judge: seat, slug, pin, lab == the job's; served provider accepted by the pin; served model = slug",
                   "schema: format, instrument label, phase, cut 0, no sensitivity, effort default; exactly one OK "
                   "record; parse + decode of its answer with the adapter's code == its parsed and scores"],
        "fails": fails})


# ---------------------------------------------------------------- verify-scan precheck
def cmd_secretscan(a):
    """reps-runner verify's secrets scan (reps_events.secrets patterns) runs over every saved event, prompts
    included. A prompt that matches a pattern makes verify FAIL on that run whatever the run did. List those jobs."""
    cfg, RM, P, meta, jobs = load_all(a)
    from reps_events import secrets as SEC
    from village_rater import main as M
    if a.limit:
        jobs = jobs[:a.limit]
    hits = collections.defaultdict(list); cells = {}
    for j in sorted(jobs, key=lambda j: (j["cell"], j["job_id"])):
        prompt = M.load_prompt(params_of(j, cfg))[0]
        if a.mutant == "inject" and j is jobs[0]:
            prompt += "\nsee https://user:pw@host.invalid/x"
        for cat, rx in SEC._PATTERNS:
            m = rx.search(prompt)
            if m:
                hits[cat].append(j["job_id"])
                cells.setdefault(j["cell"], (cat, prompt[max(0, m.start() - 30):m.end() + 15].replace("\n", " ")))
    n_hit = len({x for v in hits.values() for x in v})
    by_scope = {s: sum(1 for j in jobs if s in j["scopes"] and j["cell"] in cells) for s in ("changed-only", "everything")}
    return result(a, "secretscan", n_hit == 0, {
        "counts": {"jobs_scanned": len(jobs), "jobs_whose_prompt_trips_verify": n_hit, "cells": len(cells),
                   "by_pattern": {k: len(v) for k, v in hits.items()}, "jobs_by_scope": by_scope},
        "cells": {c: {"pattern": v[0], "context": v[1]} for c, v in sorted(cells.items())},
        "jobs": sorted({x for v in hits.values() for x in v}),
        "note": "the runs complete and their data are unaffected; reps-runner verify reports 'secrets scan: "
                "events.jsonl: <pattern>' for these run dirs because the cell text itself matches"})


# ---------------------------------------------------------------- budget picture
def cmd_budget(a):
    cfg, RM, P, meta, jobs = load_all(a)
    from village_rater import sweep as S
    rates = {r["id"]: r for r in json.loads((HERE.parent / "launch" / "rates-openrouter.json").read_text())["data"]}
    cost = collections.Counter()
    for path in (cfg["run14_raw"], OCEAN_RAW):
        for l in open(path):
            r = json.loads(l); cost[r["cid"]] += float(r.get("cost") or 0)
    peer_total = {"opus46": 146.37, "opus47": 204.16, "sonnet46": 87.87, "gpt51": 33.00}   # price_fix12345678_1206.out item 3
    scope = [j for j in jobs if a.scope in j["scopes"]]
    pchars = collections.defaultdict(list)
    for j in scope:
        if j["part"] == "peers4": pchars[j["seat"]].append(j["prompt_chars"])
    exp = {}
    for j in scope:
        if j["part"] == "peers4":
            exp[j["job_id"]] = peer_total[j["seat"]] * j["prompt_chars"] / sum(pchars[j["seat"]])
        else:
            exp[j["job_id"]] = cost[j["job_id"]]
    res = {j["job_id"]: S.reservation_usd(j, rates[j["slug"]], j["mt0"]) for j in scope}
    res_top = {j["job_id"]: S.reservation_usd(j, rates[j["slug"]], j["mt_top"]) for j in scope}
    # guard bookings that are not spend: every failed HTTP/transport attempt keeps its full reservation (429s and
    # most transport errors carry no generation id, so they cannot be reconciled). If run-14's / ocean172's failures
    # repeat on these jobs:
    byid = {j["job_id"]: j for j in scope}
    phantom = collections.Counter(); ph_n = collections.Counter()
    for path, rl in ((cfg["run14_raw"], os.path.join(os.path.dirname(cfg["run14_raw"]), "ratelimit.jsonl")), (OCEAN_RAW, None)):
        for l in open(path):
            r = json.loads(l); j = byid.get(r["cid"])
            if j and r["status"] == "ERROR":
                phantom[j["seat"]] += S.reservation_usd(j, rates[j["slug"]], r["max_tokens"]); ph_n["error"] += 1
        if rl and os.path.exists(rl):
            for l in open(rl):
                r = json.loads(l); j = byid.get(r["cid"])
                if j:
                    phantom[j["seat"]] += res[j["job_id"]]; ph_n["429"] += 1
    ph_total = sum(phantom.values())
    order = S.order_jobs(scope)
    tot = sum(exp.values())
    scen = {}
    for up, ph in ((1.00, 0.0), (1.02, 0.0), (1.05, 0.0), (1.10, 0.0), (1.00, ph_total), (1.02, ph_total)):
        committed = ph; left = []
        for k, j in enumerate(order):
            if committed + res[j["job_id"]] > a.soft_stop:
                left = order[k:]; break
            committed += exp[j["job_id"]] * up
        name = f"+{round((up - 1) * 100)}%" + (" + run-14 failure bookings" if ph else "")
        scen[name] = {
            "expected_total": round(tot * up, 2), "jobs_left": len(left), "usd_left": round(sum(exp[j["job_id"]] * up for j in left), 2),
            "left_by_part": dict(collections.Counter(j["part"] for j in left)),
            "left_by_seat": dict(collections.Counter(j["seat"] for j in left)),
            "left_cells": len({j["cell"] for j in left})}
        Path(a.out, f"budget_left_{round((up - 1) * 100)}pct{'_phantom' if ph else ''}.tsv").write_text(
            "job_id\tpart\tseat\tcell\texpected_usd\n" + "".join(
                f"{j['job_id']}\t{j['part']}\t{j['seat']}\t{j['cell']}\t{exp[j['job_id']] * up:.4f}\n" for j in left))
    by_part = collections.defaultdict(float)
    for j in scope: by_part[j["part"]] += exp[j["job_id"]]
    tail = order[int(len(order) * 0.95):]
    return result(a, "budget", True, {
        "scope": a.scope, "jobs": len(scope), "soft_stop": a.soft_stop, "hard_cap": a.spend_cap,
        "expected_usd_by_part_no_margin": {k: round(v, 2) for k, v in by_part.items()},
        "expected_total_no_margin": round(tot, 2), "headroom_to_cap": round(a.spend_cap - tot, 2),
        "headroom_to_soft_stop": round(a.soft_stop - tot, 2),
        "reservation_per_attempt": {"mean": round(sum(res.values()) / len(res), 2), "max": round(max(res.values()), 2),
                                    "max_job": max(res, key=res.get), "max_at_mt_top": round(max(res_top.values()), 2),
                                    "max_in_last_5pct_of_order": round(max(res[j["job_id"]] for j in tail), 2),
                                    "by_seat_max": {s: round(max(res[j["job_id"]] for j in scope if j["seat"] == s), 2)
                                                    for s in sorted({j["seat"] for j in scope})}},
        "soft_stop_scenarios": scen,
        "failure_bookings_if_run14_repeats": {"usd": round(ph_total, 2), "events": dict(ph_n),
                                              "by_seat": {k: round(v, 2) for k, v in phantom.items()}},
        "basis": "old14/ipip4: each pair's REAL run-14 / ocean172 cost (all attempts); peers4: price file item 3 "
                 "spread by prompt chars. Order = sweep order (slow judges first, seeded cell hash). The simulation "
                 "dispatches serially; real runs overlap (in-flight reservations count too)."})


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("check", choices=("prompts", "bodies", "skips", "draws", "reuse", "secretscan", "budget"))
    ap.add_argument("--cell-source", default=str(HERE.parent / "launch" / "cell-source.json"))
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scratch", default=None)
    ap.add_argument("--mutant", default=None)
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--scope", default="changed-only")
    ap.add_argument("--soft-stop", type=float, default=1950.0)
    ap.add_argument("--spend-cap", type=float, default=None, help="budget: the ledger's hard cap (default: REPS HARD_CAP_USD)")
    a = ap.parse_args()
    if a.check != "bodies": a.shard = None
    if a.spend_cap is None:
        from reps_experiment.spend import HARD_CAP_USD
        a.spend_cap = HARD_CAP_USD
    return {"prompts": cmd_prompts, "bodies": cmd_bodies, "skips": cmd_skips, "draws": cmd_draws, "reuse": cmd_reuse,
            "secretscan": cmd_secretscan, "budget": cmd_budget}[a.check](a)


if __name__ == "__main__":
    sys.exit(main())
