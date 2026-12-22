#!/usr/bin/env python3
"""STEP 1: export -> rating arrays (analysis plan items 1, 7 and Q35, Q37, Q39, Q40). Reads only the export.
  python3 s1_matrix.py EXPORT_DIR OUT_DIR
Rules applied here (plan text in brackets):
  last record per job decides; a not-OK final record gives no ratings          [export rule, merge_redraw.py]
  "CT" = missing                                                              [Q10, Q17]
  main rows = phase tc36def / ipip; retest rows (phase *-retest) kept apart    [Q12]
  self-ratings (judge model == rated agent) out of the main mean               [Q35]
  log-item score = plain mean over the judges who answered                     [Q37]
  a log-item cell where every judge said CT = that item's mean                 [Q39]
  no centering of judges or agents                                             [Q40]
  two judge sets: all 14, and without Haiku 4.5                                [Q13]
Writes OUT/s1/: arrays.npz, long_cattell.tsv.gz, long_ipip.tsv.gz (one row per judge x log x item), counts.tsv; OUT/status/s1.tsv."""
import collections, gzip, json, os, sys, warnings
import numpy as np
import vlib as V
warnings.filterwarnings("ignore", category=RuntimeWarning)

EX, OUT = sys.argv[1], sys.argv[2]
D = os.path.join(OUT, "s1"); os.makedirs(D, exist_ok=True)
st = V.Status(OUT, "s1")
files = V.export_files(EX)
counts = []

def build(inst, items, main_phase):
    recs = V.load_final(files[inst])
    rows = []
    for cid, r in recs.items():
        ph = r.get("phase", "")
        if ph not in (main_phase, main_phase + "-retest"):
            st.add(f"{inst} record {cid}", "SKIPPED", f"unknown phase {ph!r}"); continue
        retest = ph.endswith("-retest")
        seat = r["seat"]
        if seat not in V.SEAT_AGENT:
            raise SystemExit(f"REFUSED: unknown judge seat {seat!r} (add it to vlib.SEAT_AGENT)")
        rows.append(dict(cid=cid, cell=r["cell"], agent=r["agent"], agent_lab=r.get("agent_lab", ""),
                         room_day=r["room_day"], day=r["day"], seat=seat, judge_lab=r.get("judge_lab", ""),
                         self=int(V.SEAT_AGENT[seat] == r["agent"]), retest=int(retest), ok=int(bool(r.get("ok"))),
                         status=r.get("status", ""), redraw=int(bool(r.get("redraw"))),
                         vals=V.ratings(r, items) if r.get("ok") else {i: None for i in items}))
    c = collections.Counter((x["retest"], x["ok"]) for x in rows)
    counts.extend([(inst, "main_jobs", sum(v for (rt, ok), v in c.items() if not rt)),
                   (inst, "main_jobs_ok", c[(0, 1)]), (inst, "retest_jobs", sum(v for (rt, ok), v in c.items() if rt)),
                   (inst, "retest_jobs_ok", c[(1, 1)]), (inst, "jobs_from_redraw", sum(x["redraw"] for x in rows)),
                   (inst, "self_jobs_ok", sum(1 for x in rows if x["self"] and x["ok"] and not x["retest"]))])
    with gzip.open(os.path.join(D, f"long_{inst}.tsv.gz"), "wt") as fh:
        fh.write("cell\tagent\tagent_lab\troom_day\tday\tseat\tjudge_lab\tself\tretest\tok\tstatus\tredraw\titem\tvalue\tct\n")
        for x in rows:
            for it in items:
                v = x["vals"][it]
                fh.write(f"{x['cell']}\t{x['agent']}\t{x['agent_lab']}\t{x['room_day']}\t{x['day']}\t{x['seat']}\t"
                         f"{x['judge_lab']}\t{x['self']}\t{x['retest']}\t{x['ok']}\t{x['status']}\t{x['redraw']}\t{it}\t"
                         f"{'' if v is None else int(v)}\t{int(x['ok'] and v is None)}\n")
    return rows

rc = build("cattell", V.PID, "tc36def")
ri = build("ipip", V.IID, "ipip")
cells = sorted({x["cell"] for x in rc if not x["retest"]} | {x["cell"] for x in ri if not x["retest"]})
meta = {}
for x in rc + ri:
    meta.setdefault(x["cell"], (x["agent"], x["agent_lab"], x["room_day"], x["day"]))
ci = {c: i for i, c in enumerate(cells)}; si = {s: j for j, s in enumerate(V.SEATS)}

def cube(rows, items, retest):
    M = np.full((len(cells), len(V.SEATS), len(items)), np.nan)
    have = np.zeros((len(cells), len(V.SEATS)), bool)           # an OK record exists
    for x in rows:
        if x["retest"] != retest or not x["ok"] or x["cell"] not in ci: continue
        have[ci[x["cell"]], si[x["seat"]]] = True
        for k, it in enumerate(items):
            v = x["vals"][it]
            if v is not None: M[ci[x["cell"]], si[x["seat"]], k] = v
    return M, have

Mc, Hc = cube(rc, V.PID, 0); Mi, Hi = cube(ri, V.IID, 0)
Rc, RHc = cube(rc, V.PID, 1); Ri, RHi = cube(ri, V.IID, 1)
agent_of = np.array([meta[c][0] for c in cells]); lab_of = np.array([meta[c][1] for c in cells])
rd_of = np.array([meta[c][2] for c in cells]); day_of = np.array([meta[c][3] for c in cells])
selfm = np.array([[V.SEAT_AGENT[s] == a for s in V.SEATS] for a in agent_of])

def log_means(M, judges_mask):
    """Q35 self out, Q37 plain mean over answering judges, Q39 all-CT cell -> item mean. Returns X, n_filled."""
    W = M.copy(); W[selfm] = np.nan; W[:, ~judges_mask, :] = np.nan
    with np.errstate(all="ignore"):
        X = np.nanmean(W, axis=1)
        colm = np.nanmean(X, axis=0)
    fill = np.isnan(X)
    X = np.where(fill, colm[None, :], X)
    return X, int(fill.sum())

def ipip_traits(M):
    """per log x judge: Big Five = mean of keyed items (reverse = 6 - x), CT skipped. Returns logs x judges x 5."""
    T = np.full(M.shape[:2] + (5,), np.nan)
    for f, name in enumerate(V.BIG5):
        idx = [k for k, it in enumerate(V.IID) if V.IP_FACTOR[it] == name]
        keyed = np.stack([M[:, :, k] if V.IP_KEY[V.IID[k]] > 0 else 6 - M[:, :, k] for k in idx], axis=2)
        with np.errstate(all="ignore"): T[:, :, f] = np.nanmean(keyed, axis=2)
    return T

out = dict(cells=np.array(cells), agent_of=agent_of, agent_lab=lab_of, rd_of=rd_of, day_of=day_of, selfm=selfm,
           seats=np.array(V.SEATS), pid=np.array(V.PID), iid=np.array(V.IID),
           Mc=Mc, Hc=Hc, Mi=Mi, Hi=Hi, Rc=Rc, RHc=RHc, Ri=Ri, RHi=RHi, Ti=ipip_traits(Mi), RTi=ipip_traits(Ri))
for js, mask in (("all", np.ones(len(V.SEATS), bool)), ("nohaiku", np.array([s != V.HAIKU for s in V.SEATS]))):
    Xc, fc = log_means(Mc, mask); Xi, fi = log_means(Mi, mask)
    W = out["Ti"].copy(); W[selfm] = np.nan; W[:, ~mask, :] = np.nan
    with np.errstate(all="ignore"): B5 = np.nanmean(W, axis=1)
    out[f"Xc_{js}"], out[f"Xi_{js}"], out[f"B5_{js}"] = Xc, Xi, B5
    counts += [("cattell", f"logitem_cells_all_ct_filled_{js}", fc), ("ipip", f"logitem_cells_all_ct_filled_{js}", fi)]
np.savez_compressed(os.path.join(D, "arrays.npz"), **out)
counts += [("all", "logs", len(cells)), ("all", "room_days", len(set(rd_of))), ("all", "agents", len(set(agent_of))),
           ("all", "judges_with_any_ok", int((Hc.any(0) | Hi.any(0)).sum())),
           ("cattell", "ct_share_main_nonself", float(np.isnan(Mc[Hc & ~selfm]).mean()) if (Hc & ~selfm).any() else float("nan")),
           ("ipip", "ct_share_main_nonself", float(np.isnan(Mi[Hi & ~selfm]).mean()) if (Hi & ~selfm).any() else float("nan")),
           ("export", "layout", files["layout"]), ("export", "cattell_raw_sha256", V.sha256(files["cattell"])),
           ("export", "ipip_raw_sha256", V.sha256(files["ipip"]))]
if os.path.exists(files["merge_json"]):
    mj = json.load(open(files["merge_json"]))
    for inst in ("cattell", "ipip"):
        for k, v in mj.get(inst, {}).items(): counts.append((f"merge_{inst}", k, v))
V.write_tsv(os.path.join(D, "counts.tsv"), ["scope", "what", "value"], counts)
n = len(cells)
st.add("s1/arrays.npz", "OK" if n >= 100 else "THIN", f"{n} logs, {len(set(rd_of))} room-days")
st.add("s1/retest", "OK" if RHc.any() else "SKIPPED_NO_DATA", f"{int(RHc.sum())} Cattell + {int(RHi.sum())} IPIP retest records")
st.save()
print(f"s1 done: {n} logs, Cattell ok records {int(Hc.sum())}, IPIP ok records {int(Hi.sum())}")
