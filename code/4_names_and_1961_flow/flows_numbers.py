#!/usr/bin/env python3
"""Village-36 flows, step 1: the numbers behind the two flow figures and the trait page. $0, local only.
  nice -n 19 python3 flows_numbers.py            (BOOT, CBOOT env: bootstrap sizes, default 1000 and 300)
Reads the final run (main-20261208T203627Z: the CT-tolerant export main-export-ct, 17,572/17,572 OK) and the chain code (vlib, fa);
writes TSVs into this folder. Never writes into the run or the chain.

Our four traits = k = 4, all 36 items (35 usable: p31 is 99.96% "can't tell"), PAF + oblimin ("main"), 14 judges,
self-ratings out. Scores = the chain's regression factor scores per log (s2_all/scores_k4_all36_main.npz).

(a) 1961 five -> ours
   congruence: Tucker phi of each 1961 factor's printed mean loadings with each of our four, items p01-p30 ONLY
               (p31-p36 have no transcribed 1961 loadings). Point values = s2_all/congruence_1961.tsv (checked
               equal here). Interval: room-day cluster bootstrap, refit k = 4 main on each resample, factors aligned
               to the reference by Tucker phi one-to-one (s2's own align rule), CBOOT replicates.
   r:          1961 key scale scores = plain mean of the items in each 1961 group, items p01-p30 only (so every
               1961 number here uses p01-p30). The chain's all-36 key (key1961_scores.npy) is kept as a check.
               between agents = Pearson r over the 21 agent means (each agent weighted once, as s3_side.py);
               within agent = Pearson r over the 600 log deviations from the agent's own mean.
(b) IPIP five -> ours
   IPIP-50 Big Five per log = the chain's own keying (s1_matrix.ipip_traits: per judge, mean of keyed items with
   reverse = 6 - x, CT skipped; then mean over non-self judges) = arrays.npz B5_all. Same r between and within.
   Check: crossed judge halves (s3_side.py's rule: our traits from half A, IPIP from half B, and the reverse,
   averaged), to see how much of r is the same judges' halo.
Intervals for r: room-day cluster bootstrap (s3_side.py's resampling: draw 124 room-days with replacement, keep all
their logs), BOOT replicates, percentile 95%. Scores held fixed (not refit) in the r bootstrap.
"""
import csv, os, sys, warnings
import numpy as np

warnings.filterwarnings("ignore", category=RuntimeWarning)
CODE = "WORKDIR/village-then-1208/code"
RUN = "WORKDIR/village-then-1208/runs/main-20261208T203627Z"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CODE)
import vlib as V          # noqa: E402
from vlib import fa       # noqa: E402

B = int(os.environ.get("BOOT", "1000")); CB = int(os.environ.get("CBOOT", "300"))
rng = np.random.default_rng(20261208)

A = np.load(os.path.join(RUN, "s1", "arrays.npz"), allow_pickle=True)
Z = np.load(os.path.join(RUN, "s2_all", "scores_k4_all36_main.npz"))
S, L, Phi, items = Z["S"], Z["L"], Z["Phi"], [str(x) for x in Z["items"]]
agent_of, rd_of = A["agent_of"], A["rd_of"]
assert (Z["agent_of"] == agent_of).all()
n = len(S); AG = sorted(set(agent_of)); RDS = sorted(set(rd_of)); rd_idx = {r: np.where(rd_of == r)[0] for r in RDS}
TR = ["F1", "F2", "F3", "F4"]
print(f"n logs {n}, agents {len(AG)}, room-days {len(RDS)}, items in fit {len(items)} (missing: "
      f"{[p for p in V.PID if p not in items]})")

# check S reproduces from Xc_all with the chain's scorer
Xc = A["Xc_all"]; ix = [V.PID.index(p) for p in items]
X = Xc[:, ix]; Zs = (X - X.mean(0)) / X.std(0)
assert np.allclose(fa.factor_scores(Zs, L, Phi), S, atol=1e-8), "S does not reproduce"
print("check: factor scores reproduce from Xc_all with fa.factor_scores")

# ---------------------------------------------------------------- left-side scores
p30 = V.PID[:30]
KEY30 = np.stack([Xc[:, [V.PID.index(p) for p in p30 if V.TC_GROUP[p] == f]].mean(1) for f in V.TC_FACTORS], 1)
KEY36 = np.load(os.path.join(RUN, "s2_all", "key1961_scores.npy"))
nitems30 = {f: sum(V.TC_GROUP[p] == f for p in p30) for f in V.TC_FACTORS}
print("1961 key items per factor, p01-p30:", nitems30)
B5 = A["B5_all"]


# ---------------------------------------------------------------- r between / within, bootstrap
def btw_wth(Y, P, idx):
    ag = agent_of[idx]; Yi, Pi = Y[idx], P[idx]
    us = sorted(set(ag))
    Ya = np.array([Yi[ag == a].mean(0) for a in us]); Pa = np.array([Pi[ag == a].mean(0) for a in us])
    Ym = np.array([Yi[ag == a].mean(0) for a in us]); mi = {a: i for i, a in enumerate(us)}
    rows = np.array([mi[a] for a in ag])
    Yd = Yi - Ym[rows]; Pd = Pi - np.array([Pi[ag == a].mean(0) for a in us])[rows]
    k, m = Y.shape[1], P.shape[1]
    bt = np.array([[np.corrcoef(Ya[:, i], Pa[:, j])[0, 1] for j in range(m)] for i in range(k)])
    wt = np.array([[np.corrcoef(Yd[:, i], Pd[:, j])[0, 1] for j in range(m)] for i in range(k)])
    return bt, wt, len(us), len(idx)


def boot_r(Y, P, reps):
    bt0, wt0, na, nl = btw_wth(Y, P, np.arange(n))
    bb, ww = [], []
    for _ in range(reps):
        idx = np.concatenate([rd_idx[r] for r in rng.choice(RDS, len(RDS))])
        b_, w_, _, _ = btw_wth(Y, P, idx); bb.append(b_); ww.append(w_)
    bb, ww = np.array(bb), np.array(ww)
    q = lambda a: (np.nanpercentile(a, 2.5, 0), np.nanpercentile(a, 97.5, 0))
    return dict(bt=bt0, wt=wt0, bt_ci=q(bb), wt_ci=q(ww), n_agents=na, n_logs=nl, reps=reps)


def write_r(path, left_names, res, extra=None):
    hdr = ["left", "trait", "level", "r", "lo", "hi", "ci_excludes_0", "n_units", "unit", "n_logs", "boot_reps"]
    rows = []
    for i, f in enumerate(left_names):
        for j, t in enumerate(TR):
            for lev, key, nu, unit in (("between", "bt", res["n_agents"], "agents"), ("within", "wt", res["n_logs"], "logs")):
                r = res[key][i, j]; lo, hi = res[key + "_ci"][0][i, j], res[key + "_ci"][1][i, j]
                rows.append((f, t, lev, r, lo, hi, int(lo > 0 or hi < 0), nu, unit, res["n_logs"], res["reps"]))
    V.write_tsv(path, hdr, rows)


R61 = boot_r(KEY30, S, B)
write_r(os.path.join(HERE, "r_1961key_ours.tsv"), V.TC_FACTORS, R61)
R61_36 = boot_r(KEY36, S, 0)
RIP = boot_r(B5, S, B)
write_r(os.path.join(HERE, "r_ipip_ours.tsv"), V.BIG5, RIP)

# crossed judge halves check (IPIP), point values only
def logmean(M, half):
    m = np.array([s in half for s in V.SEATS])
    W = M.copy(); W[A["selfm"]] = np.nan; W[:, ~m, ...] = np.nan
    return np.nanmean(W, axis=1)


def our_scores_from(Xh):
    Xh = Xh[:, ix]; Xh = np.where(np.isnan(Xh), np.nanmean(Xh, 0), Xh)
    return fa.factor_scores((Xh - Xh.mean(0)) / Xh.std(0), L, Phi)


cx = []
for ha, hb in ((V.SPLIT_A, V.SPLIT_B), (V.SPLIT_B, V.SPLIT_A)):
    Sh = our_scores_from(logmean(A["Mc"], ha)); Ih = logmean(A["Ti"], hb)
    ok = np.isfinite(Ih).all(1) & np.isfinite(Sh).all(1)
    print(f"crossed halves: {ok.sum()} of {n} logs have all five IPIP scores in the half")
    cx.append(btw_wth(Ih, Sh, np.where(ok)[0])[:2])
CXb = (cx[0][0] + cx[1][0]) / 2; CXw = (cx[0][1] + cx[1][1]) / 2

# ---------------------------------------------------------------- congruence + bootstrap
TCL = V.tc1961_loadings()                     # 30 x 5
r30 = [i for i, p in enumerate(items) if p in p30]
T30 = TCL[[V.PID.index(items[i]) for i in r30]]
C0 = np.array([[fa.phi(L[r30, j], T30[:, t]) for t in range(5)] for j in range(4)])   # ours x 1961
cg = [r for r in csv.DictReader(open(os.path.join(RUN, "s2_all", "congruence_1961.tsv")), delimiter="\t")
      if r["item_set"] == "all36" and r["k"] == "4" and r["method"] == "main"]
for r in cg:
    t = V.TC_FACTORS.index(r["factor_1961"])
    for j in range(4):
        assert abs(float(r[f"phi_F{j + 1}"]) - C0[j, t]) < 6e-5, (r["factor_1961"], j)
print("check: congruence equals s2_all/congruence_1961.tsv (k4 main, 20 cells, 4 dp)")


def fit_main(Xb, k=4):
    R = np.corrcoef(Xb, rowvar=False); L0, h, conv = fa.paf(R, k); Lr, Ph = fa.oblimin(L0)
    sg = np.array([1.0 if Lr[np.argmax(np.abs(Lr[:, j])), j] >= 0 else -1.0 for j in range(k)])
    Lr = Lr * sg; Ph = Ph * np.outer(sg, sg); o = np.argsort(-(Lr ** 2).sum(0))
    return Lr[:, o], Ph[np.ix_(o, o)]


Cb = []
for b in range(CB):
    idx = np.concatenate([rd_idx[r] for r in rng.choice(RDS, len(RDS))])
    Xb = X[idx]
    if (Xb.std(0) == 0).any(): continue
    try:
        Lb, Pb = fit_main(Xb)
    except Exception:  # noqa: BLE001
        continue
    pairs, _, _ = fa.tucker(Lb, L)               # s2's align(): one-to-one by phi, signs to agree
    perm = [l for t, l, p in pairs]; sg = np.array([np.sign(p) or 1.0 for t, l, p in pairs])
    Lb = Lb[:, perm] * sg
    Cb.append([[fa.phi(Lb[r30, j], T30[:, t]) for t in range(5)] for j in range(4)])
Cb = np.array(Cb)
Clo, Chi = np.percentile(Cb, 2.5, 0), np.percentile(Cb, 97.5, 0)
rows = []
for t, f in enumerate(V.TC_FACTORS):
    best = int(np.argmax(np.abs(C0[:, t])))
    for j in range(4):
        rows.append((f, TR[j], C0[j, t], Clo[j, t], Chi[j, t], int(Clo[j, t] > 0 or Chi[j, t] < 0),
                     int(abs(C0[j, t]) >= 0.85), int(j == best), len(r30), len(Cb)))
V.write_tsv(os.path.join(HERE, "congruence_1961_ours.tsv"),
            ["factor_1961", "trait", "phi", "lo", "hi", "ci_excludes_0", "ge_085", "largest_in_row", "n_items_p01_p30",
             "boot_reps"], rows)

# ---------------------------------------------------------------- one summary row per left factor
summ = []
for name, left, res, extra in (("1961", V.TC_FACTORS, R61, C0.T), ("IPIP", V.BIG5, RIP, None)):
    for i, f in enumerate(left):
        j = int(np.argmax(np.abs(res["bt"][i])))
        summ.append((name, f, TR[j], res["bt"][i, j], res["bt_ci"][0][i, j], res["bt_ci"][1][i, j], res["n_agents"],
                     res["wt"][i, j], res["wt_ci"][0][i, j], res["wt_ci"][1][i, j], res["n_logs"],
                     extra[i, j] if extra is not None else np.nan,
                     TR[int(np.argmax(np.abs(extra[i])))] if extra is not None else "",
                     CXb[i, j] if name == "IPIP" else R61_36["bt"][i, j],
                     CXw[i, j] if name == "IPIP" else R61_36["wt"][i, j]))
V.write_tsv(os.path.join(HERE, "best_match.tsv"),
            ["source", "left", "best_trait_by_r_between", "r_between", "lo", "hi", "n_agents", "r_within", "lo_w",
             "hi_w", "n_logs", "congruence_with_that_trait", "best_trait_by_congruence",
             "check_r_between (1961: all-36 key; IPIP: crossed judge halves)", "check_r_within"], summ)

# checks table: crossed halves for all 20 IPIP cells
V.write_tsv(os.path.join(HERE, "check_ipip_crossed_halves.tsv"), ["ipip", "trait", "r_between_crossed", "r_within_crossed",
                                                                 "r_between_same_judges", "r_within_same_judges"],
            [(f, TR[j], CXb[i, j], CXw[i, j], RIP["bt"][i, j], RIP["wt"][i, j]) for i, f in enumerate(V.BIG5) for j in range(4)])

# ---------------------------------------------------------------- IPIP: agent-level standardized betas (figure)
# Our four traits are near-uncorrelated across logs (phi |.04-.13|) but their AGENT MEANS correlate .43-.65 (F1-F2-F3),
# so between-agent r puts 17 of 20 IPIP links at |r| >= .30. The 12-07 flow grammar drew standardized betas (each left
# scale regressed on all four traits at once, OLS with intercept, every column z-scored over the units of the fit).
# Same here, at the agent level (21 agent means), room-day bootstrap 95% intervals.
def agent_beta(Y, P, idx):
    ag = agent_of[idx]; us = sorted(set(ag))
    Ya = np.array([Y[idx][ag == a].mean(0) for a in us]); Pa = np.array([P[idx][ag == a].mean(0) for a in us])
    zs = lambda M: (M - M.mean(0)) / M.std(0)
    D_ = np.c_[np.ones(len(us)), zs(Pa)]; Yz = zs(Ya)
    Bt, R2 = [], []
    for k in range(Y.shape[1]):
        b, *_ = np.linalg.lstsq(D_, Yz[:, k], rcond=None); Bt.append(b[1:]); R2.append(1 - np.var(Yz[:, k] - D_ @ b))
    return np.array(Bt), np.array(R2), len(us)


Bt0, R20, nag = agent_beta(B5, S, np.arange(n))
bb = []
for _ in range(B):
    idx = np.concatenate([rd_idx[r] for r in rng.choice(RDS, len(RDS))]); bb.append(agent_beta(B5, S, idx)[0])
bb = np.array(bb); Blo, Bhi = np.percentile(bb, 2.5, 0), np.percentile(bb, 97.5, 0)
V.write_tsv(os.path.join(HERE, "beta_ipip_ours.tsv"),
            ["ipip", "trait", "beta_agent_level", "lo", "hi", "ci_excludes_0", "R2_of_ipip_scale", "n_agents", "n_logs",
             "boot_reps"],
            [(f, TR[j], Bt0[i, j], Blo[i, j], Bhi[i, j], int(Blo[i, j] > 0 or Bhi[i, j] < 0), R20[i], nag, n, B)
             for i, f in enumerate(V.BIG5) for j in range(4)])
Sa = np.array([S[agent_of == a].mean(0) for a in AG])
V.write_tsv(os.path.join(HERE, "trait_intercorr.tsv"), ["level", "trait"] + TR,
            [("agents_21", TR[i], *np.corrcoef(Sa, rowvar=False)[i]) for i in range(4)]
            + [("logs_600", TR[i], *np.corrcoef(S, rowvar=False)[i]) for i in range(4)])

np.set_printoptions(precision=2, suppress=True)
print("\nIPIP agent-level betas (rows IPIP, cols F1-F4)"); print(Bt0); print("lo"); print(Blo); print("hi"); print(Bhi)
print("R2", R20)
print("\nCONGRUENCE (rows 1961, cols F1-F4), n items =", len(r30), "boot", len(Cb)); print(C0.T)
print("\n1961 KEY (p01-p30) r BETWEEN, n agents", R61["n_agents"]); print(R61["bt"])
print("1961 KEY r WITHIN, n logs", R61["n_logs"]); print(R61["wt"])
print("all-36 key check, between"); print(R61_36["bt"])
print("\nIPIP r BETWEEN"); print(RIP["bt"]); print("lo"); print(RIP["bt_ci"][0]); print("hi"); print(RIP["bt_ci"][1])
print("IPIP r WITHIN"); print(RIP["wt"])
print("IPIP crossed halves between"); print(CXb); print("crossed within"); print(CXw)
for r in summ: print(r[:4], "w", round(r[7], 2), "cong", r[11], r[12])
