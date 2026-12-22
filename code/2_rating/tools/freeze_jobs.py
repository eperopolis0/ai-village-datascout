#!/usr/bin/env python3
"""Freeze the Village refire job list from the CURRENT runner. $0, no calls, writes one JSON file.

Parts (each job tagged with the scopes it belongs to):
  old14  run_main.plan(--agents all21 --trim skip --format anchored, the 14 judges of run-14), minus run-14's
         planned_skips.jsonl (FROZEN: the 34 pairs are read from run-14, not recomputed). The recomputed skip list
         is stored beside it for the parity gate (c).                       scopes: everything; changed-only if the
                                                                              cell is in cell-source changed_cells
  peers4 run_main.plan(same flags, --roster opus46,opus47,sonnet46,gpt51); its planned skips are computed here and
         frozen in this file (no run-14 list exists for them).             scopes: everything, changed-only
  ipip4  run_ipip.jobs_rate(subset172, B2, 32k), the item order seeded with the FIXED label cell-source
         ipip_order_label in place of a run id (f"20261205:{label}:{cell}:{seat}").
                                                                            scopes: everything; changed-only if changed
Each job carries run_main's cid and record fields, the slug and pin, max_tokens (mt0) and the 2x rerun (mt_top),
the cell file's sha256 and the run_main / run_ipip prompt sha256 (prompt text is NOT stored).

Usage: freeze_jobs.py --cell-source launch/cell-source.json --out FILE
"""
import argparse, collections, hashlib, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runmain_bridge as B  # noqa: E402

OLD14_NOTE = "run-14-skip-anch: --agents all21 --trim skip --format anchored (14 judges = run_main.SEATS_FULL)"
PEERS4 = ["opus46", "opus47", "sonnet46", "gpt51"]


def sha_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def read_changed(path):
    out = []
    for l in open(path, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#"): out.append(l.split()[0])
    return set(out)


def job_record(RM, cfg, j, part, instrument, fmt, prompt, label, scopes, cell_sha):
    seat = j["seat"]; _, slug, pin, lab, pin_usd, pout_usd = RM.SEAT[seat]
    mt0 = j["mt0"]
    return {"job_id": j["cid"], "part": part, "scopes": scopes, "phase": j["phase"], "cell": j["cell"], "seat": seat,
            "slug": slug, "provider_pin": pin, "judge_lab": lab, "price_in_per_m": pin_usd, "price_out_per_m": pout_usd,
            "instrument": instrument, "fmt": fmt, "instrument_label": label, "format": j["fmt"],
            "effort": j["effort"], "cut": j["cut"], "tag": j["tag"], "trim_policy": j["trim_policy"],
            "cell_cut_any": j["cell_cut_any"], "own_cut": j["own_cut"], "sensitivity": j["sensitivity"],
            "seat_label": RM.SEAT_LABEL.get(seat, ""), "layout_seed": j["seed"], "order": list(j["order"]),
            "flipped": list(j["flipped"]), "mt0": mt0, "mt_top": B.mt_top(RM, seat, mt0),
            "prompt_chars": len(prompt), "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            # the budget guard's input bound counts these bytes (spend.max_call_cost)
            "message_bytes": len(json.dumps({"role": "user", "content": prompt}, ensure_ascii=False).encode()),
            "cell_sha256": cell_sha, "agent": j["agent"], "agent_lab": j["agent_lab"], "day": j["day"],
            "room": j["room"], "room_day": j["room_day"], "era": j["era"], "smoke_cell": j["smoke_cell"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cell-source", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg, RM, P = B.load(a.cell_source)
    C = RM.manifest()["cells"]
    era = sorted(c for c, v in C.items() if "era1" in v["sets"])
    changed = read_changed(cfg["changed_cells"])
    assert changed <= set(era), "changed_cells lists a cell outside Era-1"
    cell_sha = {}

    def csha(c):
        if c not in cell_sha: cell_sha[c] = sha_file(os.path.join(cfg["cells_dir"], c + ".lines.json"))
        return cell_sha[c]

    jobs = []
    # ---- old 14 (run-14 roster), frozen skips
    frozen = [json.loads(l) for l in open(cfg["run14_skips"]) if l.strip()]
    frozen_set = {(x["phase"], x["cell"], x["seat"]) for x in frozen}
    recomputed = []
    full = RM.plan("all21", "skip", fmt="anchored", roster=None, skipped=recomputed)
    rec_set = set(recomputed)
    if not rec_set <= frozen_set:
        raise SystemExit(f"REFUSED: the current cells need skips run-14 did not have (would need a trim): "
                         f"{sorted(rec_set - frozen_set)[:10]}")
    for j in full:
        if (j["phase"], j["cell"], j["seat"]) in frozen_set: continue      # frozen skip (run-14 list)
        p = RM.prompt_of(j)
        jobs.append(job_record(RM, cfg, j, "old14", "cattell30", "anchored", p, RM.INSTRUMENT["anchored"],
                               ["everything"] + (["changed-only"] if j["cell"] in changed else []), csha(j["cell"])))
    # ---- 4 new peers, computed skips frozen here
    peer_skips = []
    for j in RM.plan("all21", "skip", fmt="anchored", roster=PEERS4, skipped=peer_skips):
        p = RM.prompt_of(j)
        jobs.append(job_record(RM, cfg, j, "peers4", "cattell30", "anchored", p, RM.INSTRUMENT["anchored"],
                               ["everything", "changed-only"], csha(j["cell"])))
    # ---- IPIP 4 x subset172, B2, fixed order label
    P.use_parser("ipip")                   # sets the RM.INSTRUMENT ipip labels (and swaps RM.R/RM.prompt_of: Cattell is done)
    ipip_label = RM.INSTRUMENT["ipip50b2"]
    ipip_cells = json.load(open(cfg["ipip_cells"]))["cells"]            # run_ipip.cells_for("@subset172.json")
    assert len(ipip_cells) == len(set(ipip_cells)) and set(ipip_cells) <= set(era), "ipip cell file: dups or non-Era-1"
    for j in P.jobs_rate(ipip_cells, cfg["ipip_order_label"]):
        p = P.prompt_of(j)
        jobs.append(job_record(RM, cfg, j, "ipip4", "ipip50", "B2", p, ipip_label,
                               ["everything"] + (["changed-only"] if j["cell"] in changed else []), csha(j["cell"])))
    ids = [j["job_id"] for j in jobs]
    assert len(ids) == len(set(ids)), "duplicate job ids"
    by = collections.Counter((j["part"], s) for j in jobs for s in j["scopes"])
    meta = {"frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tool": "tools/freeze_jobs.py",
            "cell_source": cfg, "cell_source_sha256": sha_file(a.cell_source),
            "manifest_sha256": sha_file(cfg["manifest"]), "changed_cells_sha256": sha_file(cfg["changed_cells"]),
            "run14_skips_sha256": sha_file(cfg["run14_skips"]), "run_main_sha256": sha_file(RM.__file__),
            "run_ipip_sha256": sha_file(P.__file__), "old14": OLD14_NOTE,
            "old14_skips_frozen": sorted([list(x) for x in frozen_set]),
            "old14_skips_recomputed": sorted([list(x) for x in rec_set]),
            "peers4_skips": [list(x) for x in peer_skips], "ipip_order_label": cfg["ipip_order_label"],
            "counts": {f"{p}/{s}": n for (p, s), n in sorted(by.items())},
            "n_jobs": len(jobs), "n_cells_read": len(cell_sha)}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    data = json.dumps({"meta": meta, "jobs": jobs}, ensure_ascii=False, separators=(",", ":")).encode()
    open(a.out, "wb").write(data)
    print(f"froze {len(jobs)} jobs -> {a.out} sha256 {hashlib.sha256(data).hexdigest()}")
    print(f"  counts {meta['counts']}")
    print(f"  old14 skips: frozen {len(frozen_set)}, recomputed on these cells {len(rec_set)}; peers4 skips "
          f"{len(peer_skips)} {dict(collections.Counter(x[2] for x in peer_skips))}")


if __name__ == "__main__":
    main()
