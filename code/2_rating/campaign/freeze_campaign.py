#!/usr/bin/env python3
"""Freeze the campaign job list from the earlier refire's frozen job list
(jobs-fix8-cells.json, sha256-pinned): its cattell30 jobs = 18 judges x 599 masked fix8 logs, minus the same 34
planned context skips. For each kept (log, judge) it writes
  a Cattell job  (instrument tc36 | tc36lit: the 36 T&C rows, shuffled, no side swaps), and
  an IPIP job    (instrument ipip50, wording B2, items shuffled), with "after" = that log's Cattell job, so the
                 sweep starts it right after the Cattell call ends (same judge, same pin, same log prefix: cache).
SWITCHES (recorded in meta and in the tag; the app refuses any job whose rebuilt prompt sha256 differs):
  --wording built|literal|def   tc36 (built lines) | tc36lit (T&C's printed "Not So" / "Slight vs Marked ..." forms) |
                            tc36def (Cattell 1947 / Fiske 1949 label + definition per pole, all 36 rows)
  --judges  peers14|all18   peers14 = the 10 Era-1 peer seats + gpt51 opus46 opus47 sonnet46 (no FRONT4)
  --self    keep|skip       keep the jobs where the judge model is the rated agent (the refire kept them)
  --ipip    yes|no
  --retest  N               N logs (not pilot logs; fixed sha order) re-rated by every judge with a second seed
  --cache   anthropic|none  "ephemeral" cache breakpoint after the log prefix on anthropic-pinned jobs (both calls)
max_tokens: Cattell = the refire's per-seat mt0/mt_top (10000/20000); IPIP = the 12-05 IPIP rule (32000, rerun
64000), each capped at the route's max_completion_tokens in the launch rates file.
Parity check first: 20 sampled refire jobs rebuild their frozen cattell30 prompt sha256 through the same code."""
import argparse, collections, hashlib, json, random, sys, time
from pathlib import Path
RS = "CAMPAIGN_DIR/reps-src/experiments/village-rater"
sys.path.insert(0, RS); sys.path.insert(0, "CAMPAIGN_DIR/reps-src/lib/reps-experiment")
from village_rater import core  # noqa: E402

SRC = "WORKDIR/village-fix8-install-1206/jobs-fix8-cells.json"
SRC_SHA = "09fd72ffa3cb5d40ccad14ec5b87837c307c56def4fe0cd95411898a726ad3ad"
MAN = "WORKDIR/village-scout-v9-1207/village-datascout-analysis/data/manifest.json"
FRONT4 = ["opus55", "sol62", "neon4", "grok47"]   # run_main.FRONT4 (run_main.py line 81)
PEER4_AGENT = {"opus46": "Claude Opus 4.6", "opus47": "Claude Opus 4.7", "sonnet46": "Claude Sonnet 4.6", "gpt51": "GPT-5.1"}
PILOT = ["claude-opus-4-6_2026-05-18_rest", "gemini-3-1-pro_2026-06-04_rest", "deepseek-v3-2_2026-06-25_general"]
ap = argparse.ArgumentParser()
ap.add_argument("--wording", choices=["built", "literal", "def"], required=True)
ap.add_argument("--judges", choices=["peers14", "all18"], required=True)
ap.add_argument("--self", dest="self_", choices=["skip", "keep"], required=True)
ap.add_argument("--ipip", choices=["yes", "no"], required=True)
ap.add_argument("--retest", type=int, required=True)
ap.add_argument("--cache", choices=["anthropic", "none"], required=True)
ap.add_argument("--outdir", required=True)
# 12-07: --cells org-allrooms = the "Organizer" label, American spelling (cells
# relabelled, same bytes otherwise) + every qualifying room (the added cells of
# organizer-allrooms-1207/allrooms_build.json, rated by every judge, never in the retest); the cell source is then
# reps-src launch/cell-source.json (HEAD). --mt-fit sets reply limits so that prompt plus reply
# fit the context: for the listed jobs, mt_top = floor(context - est_prompt_tokens x (1 + margin)).
# --main all = every job in main (the pilot logs are rerun in main).
ap.add_argument("--cells", choices=["fix8", "org-allrooms"], required=True)
ap.add_argument("--mt-fit", default="none", help="TSV (context-fit-nofit.tsv columns) of jobs whose mt_top is cut to fit")
ap.add_argument("--mt-fit-ids", default="none", help="the job ids to cut (context-fit-nofit-ids.txt); must be in --mt-fit")
ap.add_argument("--mt-fit-margin", type=float, default=0.02)
ap.add_argument("--main", choices=["all", "minus-pilot"], required=True)
a = ap.parse_args()
ALLROOMS = "WORKDIR/village-era1-main-1203/organizer-allrooms-1207/allrooms_build.json"
LABEL = __import__("re").compile(r"^(\[\d\d:\d\d\] )Organiser: ")
inst = {"built": "tc36", "literal": "tc36lit", "def": "tc36def"}[a.wording]
raw = Path(SRC).read_bytes(); assert hashlib.sha256(raw).hexdigest() == SRC_SHA, "source job list changed"
doc = json.loads(raw); meta0 = doc["meta"]; cells_dir = meta0["cell_source"]["cells_dir"]
rates = {r["id"]: r for r in json.load(open(f"{RS}/launch/rates-openrouter.json"))["data"]}
own = dict(json.load(open(MAN))["judge_agents"]); own.update(PEER4_AGENT)
src = [j for j in doc["jobs"] if j["instrument"] == "cattell30"]
if a.judges == "peers14": src = [j for j in src if j["seat"] not in FRONT4]
nself = sum(own.get(j["seat"]) == j["agent"] for j in src)
if a.self_ == "skip": src = [j for j in src if own.get(j["seat"]) != j["agent"]]
cache = {}
def lines(cell, sha):
    if cell not in cache:
        b = (Path(cells_dir) / f"{cell}.lines.json").read_bytes()
        assert hashlib.sha256(b).hexdigest() == sha, f"cell {cell} changed since the refire freeze"
        cache[cell] = json.loads(b)["lines"]
    return cache[cell]
for j in random.Random(0).sample(src, 20):
    p, o, f = core.build_prompt("cattell30", j["fmt"], lines(j["cell"], j["cell_sha256"]), j["cut"], j["layout_seed"])
    assert core.sha256_text(p) == j["prompt_sha256"] and o == j["order"] and f == j["flipped"], j["job_id"]
print("parity: 20/20 sampled refire jobs rebuild their frozen cattell30 prompt sha256, order and flips")
# retest logs: chosen from the SOURCE logs only (an added log is never a retest log)
cells = sorted({j["cell"] for j in src} - set(PILOT), key=lambda c: hashlib.sha256(f"retest:{c}".encode()).hexdigest())
cell_source = meta0["cell_source"]; new_sha = {}; added_cells = []
if a.cells == "org-allrooms":
    cell_source = json.load(open(f"{RS}/launch/cell-source.json"))
    nd = cell_source["cells_dir"]; assert nd != cells_dir, "org-allrooms needs a new cells_dir in launch/cell-source.json"
    ncache = {}
    def lines_new(cell):
        if cell not in ncache:
            b = (Path(nd) / f"{cell}.lines.json").read_bytes()
            new_sha[cell] = hashlib.sha256(b).hexdigest(); ncache[cell] = json.loads(b)["lines"]
        return ncache[cell]
    nrel = 0
    for c in sorted({j["cell"] for j in src}):   # a source cell = its pinned refire bytes with only the label relabelled
        old = lines(c, next(j["cell_sha256"] for j in src if j["cell"] == c))
        want = [LABEL.sub(r"\1Organizer: ", l) for l in old]; nrel += sum(x != y for x, y in zip(old, want))
        assert lines_new(c) == want, f"{c}: new cell != pinned refire cell with 'Organiser: ' -> 'Organizer: '"
    ab = json.load(open(ALLROOMS)); nman = json.load(open(cell_source["manifest"]))["cells"]
    for rec in ab["added"]:
        c = rec["cell"]; L = lines_new(c)
        assert hashlib.sha256("\n\n".join(L).encode()).hexdigest() == nman[c]["sha256"] and not any("Organiser" in l for l in L)
        added_cells.append(c)
    print(f"cells: {len({j['cell'] for j in src})} source logs == pinned refire bytes with {nrel} 'Organiser: ' labels -> "
          f"'Organizer: ' (nothing else); added (Q26 all rooms): {added_cells}; dir {nd}")
    # one job per (added log, judge), fields from that judge's job on a log of the same agent and day (busiest room)
    seats = sorted({j["seat"] for j in src}); add = []
    for rec in ab["added"]:
        for s in seats:
            t = next(j for j in src if j["seat"] == s and j["cell"] == rec["busiest_room_cell"])
            n = dict(t)
            n.update(job_id=f"main:{rec['cell']}:{s}:default:full:anchored", cell=rec["cell"], room=rec["room"],
                     room_day=rec["room_day"], day=rec["day"], agent=rec["agent"], agent_lab=rec["agent_lab"], era=rec["era"],
                     layout_seed=None, order=None, flipped=None, prompt_chars=None, prompt_sha256=None, message_bytes=None,
                     cell_sha256=None, smoke_cell=None, cut=0, added_1207="Q26 all-rooms rule (allrooms_build.json)")
            assert t["cut"] == 0 and t["agent"] == rec["agent"] and t["day"] == rec["day"]
            add.append(n)
    nself += sum(own.get(j["seat"]) == j["agent"] for j in add)
    if a.self_ == "skip": add = [j for j in add if own.get(j["seat"]) != j["agent"]]
    src = src + add
retest_cells = set(cells[:a.retest])
rest = j0 = None
def mk(j, instrument, retest):
    tail = j["job_id"].split(":", 1)[1]
    r = ":retest" if retest else ""
    if instrument == "ipip50":
        seed = f"20261207-ipip:{j['cell']}:{j['seat']}{r}"; fmt = "B2"; jid = f"ipip{'r' if retest else ''}:{tail}"
        rr = rates[j["slug"]]; mxc = min(rr.get("max_completion_tokens") or 64000, rr.get("route_max_output_tokens") or 64000)
        mt0, mtt = min(32000, mxc), min(64000, mxc)
        label = "IPIP-50, wording B2 (12-05), items shuffled"
    else:
        seed = f"20261207-{inst}:{j['cell']}:{j['seat']}{r}"; fmt = "anchored"; jid = f"{inst}{'r' if retest else ''}:{tail}"
        mt0, mtt = j["mt0"], j["mt_top"]
        label = f"{inst}: 36 T&C rows ({a.wording} wording), pole anchors (1)/(7), shuffled, no side swaps"
    L = lines_new(j["cell"]) if a.cells == "org-allrooms" else lines(j["cell"], j["cell_sha256"])
    p, o, f = core.build_prompt(instrument, fmt, L, j["cut"], seed)
    n = dict(j)
    if a.cells == "org-allrooms": n["cell_sha256"] = new_sha[j["cell"]]
    n.update(job_id=jid, scopes=["everything"], phase=("ipip" if instrument == "ipip50" else inst) + ("-retest" if retest else ""),
             instrument=instrument, fmt=fmt, format=fmt, instrument_label=label, layout_seed=seed, order=o, flipped=f,
             mt0=mt0, mt_top=mtt, prompt_chars=len(p), prompt_sha256=core.sha256_text(p),
             prefix_sha256=core.sha256_text(core.split_prefix(p)[0]),
             message_bytes=len(json.dumps({"role": "user", "content": core.user_content(
                 p, "ephemeral" if a.cache == "anthropic" and j["provider_pin"] == "anthropic" else "none")},
                 ensure_ascii=False).encode()),
             cache="ephemeral" if a.cache == "anthropic" and j["provider_pin"] == "anthropic" else "none",
             source_job_id=j["job_id"], retest=retest, after=None)
    return n
jobs = []
for retest in (False, True):
    for j in src:
        if retest and j["cell"] not in retest_cells: continue
        c = mk(j, inst, retest); jobs.append(c)
        if a.ipip == "yes":
            i = mk(j, "ipip50", retest); i["after"] = c["job_id"]
            assert i["prefix_sha256"] == c["prefix_sha256"], "Cattell and IPIP log prefixes differ"
            jobs.append(i)
ids = [j["job_id"] for j in jobs]; assert len(ids) == len(set(ids))
assert not (set(added_cells) & {j["cell"] for j in jobs if j["retest"]}), "an added log is in the retest"
# cut mt_top of the listed jobs to the largest value that fits the pinned route's context (estimated tokens)
mt_fit = None
if a.mt_fit != "none":
    import csv
    ids_fit = [l.strip() for l in open(a.mt_fit_ids) if l.strip()]
    est = {r["job_id"]: r for r in csv.DictReader(open(a.mt_fit), delimiter="\t")}
    byid = {j["job_id"]: j for j in jobs}; per = {}
    for i in ids_fit:
        j, r = byid[i], est[i]
        ctx = min(e["context_length"] for e in rates[j["slug"]]["matched"] if e["tag"].split("/")[0] == rates[j["slug"]]["pinned"])
        assert int(r["context"]) == ctx and r["seat"] == j["seat"] and r["instrument"] == j["instrument"], i
        new = int(ctx - float(r["est_prompt_tokens"]) * (1 + a.mt_fit_margin))
        assert j["mt0"] <= new < j["mt_top"], (i, j["mt0"], new, j["mt_top"])
        per[i] = {"mt_top_was": j["mt_top"], "mt_top": new, "est_prompt_tokens": float(r["est_prompt_tokens"]), "context": ctx}
        j["mt_top"] = new; j["mt_top_fit"] = f"Q9: floor({ctx} - {r['est_prompt_tokens']} x {1 + a.mt_fit_margin})"
    mt_fit = {"file": a.mt_fit, "sha256": hashlib.sha256(open(a.mt_fit, "rb").read()).hexdigest(), "ids_file": a.mt_fit_ids,
              "ids_sha256": hashlib.sha256(open(a.mt_fit_ids, "rb").read()).hexdigest(), "margin": a.mt_fit_margin,
              "rule": "mt_top = floor(context_length(pinned route) - est_prompt_tokens x (1 + margin)); estimates, not re-tokenized",
              "jobs": per}
    print(f"mt-fit: {len(per)} jobs' mt_top cut to fit: " + ", ".join(sorted({f"{j['seat']}/{j['instrument']} {v['mt_top_was']}->{v['mt_top']}" for i, v in per.items() for j in [byid[i]]})))
cv = "-org-allrooms" if a.cells == "org-allrooms" else ""
tag = f"{inst}{cv}-{a.judges}-self{a.self_}-ipip{a.ipip}-retest{a.retest}-cache{a.cache}"
meta = {"frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tool": "freeze_campaign.py", "switches": vars(a),
        "tag": tag, "cattell_instrument": inst, "wording_file_sha256": core.TC36_SHA256[a.wording],
        "cell_source": cell_source, "source_cell_source": meta0["cell_source"], "added_cells": added_cells,
        "allrooms_build": ALLROOMS if added_cells else None, "mt_top_fit": mt_fit,
        "source_jobs": SRC, "source_jobs_sha256": SRC_SHA,
        "planned_skips": [x for x in meta0["old14_skips_frozen"] + meta0["peers4_skips"] if x[2] in {j["seat"] for j in src}],
        "n_jobs": len(jobs), "self_jobs_in_source": nself, "retest_cells": sorted(retest_cells), "pilot_cells": PILOT,
        "by_instrument": dict(collections.Counter(j["instrument"] for j in jobs)),
        "by_seat": dict(collections.Counter(j["seat"] for j in jobs))}
out = Path(a.outdir); out.mkdir(parents=True, exist_ok=True)
data = json.dumps({"meta": meta, "jobs": jobs}, ensure_ascii=False, separators=(",", ":")).encode()
(out / f"jobs-{tag}.json").write_bytes(data)
pil = [j["job_id"] for j in jobs if j["cell"] in PILOT and not j["retest"]]
(out / f"pilot-{tag}.txt").write_text("".join(i + "\n" for i in pil))
mids = [j["job_id"] for j in jobs if a.main == "all" or j["job_id"] not in set(pil)]
(out / f"main-{tag}.txt").write_text("".join(i + "\n" for i in mids))
print(f"froze {len(jobs)} jobs ({tag}) sha256 {hashlib.sha256(data).hexdigest()}; pilot {len(pil)}; main {len(mids)} ({a.main}); "
      f"logs {len({j['cell'] for j in jobs})}; room-days {len({j['room_day'] for j in jobs})}")
print("by instrument", meta["by_instrument"], "| self jobs in source", nself, "| retest logs", len(retest_cells))
print("cache ephemeral jobs", sum(j["cache"] == "ephemeral" for j in jobs), "| ipip mt", sorted({(j["seat"], j["mt0"], j["mt_top"]) for j in jobs if j["instrument"] == "ipip50"}))
