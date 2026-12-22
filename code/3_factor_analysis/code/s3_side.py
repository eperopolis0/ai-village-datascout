#!/usr/bin/env python3
"""STEP 3: everything beside the factor analysis. Reads OUT/s1/arrays.npz and OUT/s2_<JUDGES>/.
  python3 s3_side.py OUT_DIR JUDGES          (JUDGES = all | nohaiku)
  ct_rate_judge.tsv   CT share per judge and instrument, Wilson 95% CI                  [Q10: CT rates are data]
  retest.tsv          each judge's main-vs-retest r per instrument, bootstrap over logs  [Q12]
  self.tsv            self-ratings reported apart: self minus the other judges, per judge [Q35]
  own_lab.tsv         own-lab boost: own-lab judges minus other-lab judges vs the log mean [Q34]
  match_<cattell>.tsv Cattell x IPIP at agent level, judge halves crossed (SPLIT_A/B in vlib), both directions
                      averaged; between-agent r over agent means; within-agent r over log deviations   [Q11a]
  five_pairs_<cattell>.tsv  the 5 pre-registered pairs, each r with a room-day bootstrap 95% CI, and the
                      multitrait-multimethod check (expected pair beats every other pair in its row and column) [Q11b]
  <cattell> = key (unit-weight 1961 groups, all 36 items) and fac5 (k=5 PAF+oblimin factors, each named by its
  one-to-one 1961 match from s2 congruence; a match below .85 keeps the name, flagged)."""
import csv, os, sys, warnings
import numpy as np
import vlib as V
from vlib import fa

warnings.filterwarnings("ignore", category=RuntimeWarning)
OUT, JS = sys.argv[1], sys.argv[2]
B = int(os.environ.get("BOOT", "500")); rng = np.random.default_rng(20261208)
D = os.path.join(OUT, f"s3_{JS}"); os.makedirs(D, exist_ok=True)
st = V.Status(OUT, f"s3_{JS}")
A = np.load(os.path.join(OUT, "s1", "arrays.npz"), allow_pickle=True)
Mc, Hc, Mi, Hi, Ti = A["Mc"], A["Hc"], A["Mi"], A["Hi"], A["Ti"]
Rc, RHc, Ri, RHi = A["Rc"], A["RHc"], A["Ri"], A["RHi"]
selfm, agent_of, rd_of, alab = A["selfm"], A["agent_of"], A["rd_of"], A["agent_lab"]
n = Mc.shape[0]; AG = sorted(set(agent_of)); RDS = sorted(set(rd_of)); rd_idx = {r: np.where(rd_of == r)[0] for r in RDS}
jmask = np.array([JS == "all" or s != V.HAIKU for s in V.SEATS])


def wilson(k, m):
    if m == 0: return np.nan, np.nan, np.nan
    p = k / m; z = 1.96; d = 1 + z * z / m; c = (p + z * z / (2 * m)) / d
    h = z * np.sqrt(p * (1 - p) / m + z * z / (4 * m * m)) / d
    return p, c - h, c + h


# ---------------------------------------------------------------- CT per judge
rows = []
for j, s in enumerate(V.SEATS):
    if not jmask[j]: continue
    for inst, M, H in (("cattell", Mc, Hc), ("ipip", Mi, Hi)):
        v = M[:, j, :][H[:, j] & ~selfm[:, j]]
        k, m = int(np.isnan(v).sum()), int(v.size)
        rows.append((s, V.SEAT_LABEL[s], inst, k, m, *wilson(k, m)))
V.write_tsv(os.path.join(D, "ct_rate_judge.tsv"), ["seat", "judge", "instrument", "ct", "answers", "share", "lo", "hi"], rows)
st.add("ct_rate_judge.tsv", "OK" if n >= 100 else "THIN")

# ---------------------------------------------------------------- retest
rows = []
for inst, M, R, RH in (("cattell", Mc, Rc, RHc), ("ipip", Mi, Ri, RHi)):
    for j, s in enumerate(V.SEATS):
        if not jmask[j]: continue
        cl = np.where(RH[:, j])[0]
        if len(cl) == 0: continue
        a, b = M[cl, j, :], R[cl, j, :]

        def r_of(ix):
            x, y = a[ix].ravel(), b[ix].ravel(); ok = np.isfinite(x) & np.isfinite(y)
            return np.corrcoef(x[ok], y[ok])[0, 1] if ok.sum() > 2 and x[ok].std() > 0 and y[ok].std() > 0 else np.nan
        r = r_of(np.arange(len(cl)))
        bs = [r_of(rng.integers(0, len(cl), len(cl))) for _ in range(1000)] if len(cl) > 1 else []
        lo, hi = (np.nanpercentile(bs, 2.5), np.nanpercentile(bs, 97.5)) if bs else (np.nan, np.nan)
        ok = np.isfinite(a) & np.isfinite(b)
        rows.append((s, V.SEAT_LABEL[s], inst, len(cl), int(ok.sum()), r, lo, hi, float((a[ok] == b[ok]).mean()) if ok.any() else np.nan))
V.write_tsv(os.path.join(D, "retest.tsv"), ["seat", "judge", "instrument", "logs", "item_pairs", "r", "lo", "hi", "same_answer_share"], rows)
st.add("retest.tsv", "OK" if rows else "SKIPPED_NO_DATA", "retest = reshuffled re-ask minutes apart, not an identical repeat")

# ---------------------------------------------------------------- self-ratings, own-lab boost
others = Mc.copy(); others[selfm] = np.nan; others[:, ~jmask, :] = np.nan
rows = []
for j, s in enumerate(V.SEATS):
    ix = np.where(selfm[:, j] & Hc[:, j])[0]
    if not jmask[j] or len(ix) == 0: continue
    o = others[ix].copy(); o[:, j, :] = np.nan
    with np.errstate(all="ignore"): d = np.nanmean(Mc[ix, j, :] - np.nanmean(o, axis=1), axis=1)
    bs = [np.nanmean(d[rng.integers(0, len(d), len(d))]) for _ in range(1000)]
    rows.append((s, V.SEAT_LABEL[s], V.SEAT_AGENT[s], len(ix), np.nanmean(d), np.nanpercentile(bs, 2.5), np.nanpercentile(bs, 97.5)))
V.write_tsv(os.path.join(D, "self.tsv"), ["seat", "judge", "agent", "self_logs", "self_minus_others_1to7", "lo", "hi"], rows)
st.add("self.tsv", "OK" if rows else "SKIPPED_NO_DATA", "self-ratings are OUT of every mean; this is the separate report")

# per (log, judge): judge's mean rating minus the leave-one-out mean of the other non-self judges, over items
W = others
with np.errstate(all="ignore"):
    tot = np.nansum(W, axis=1); cnt = np.isfinite(W).sum(1)
    loo = (tot[:, None, :] - np.nan_to_num(W)) / (cnt[:, None, :] - np.isfinite(W))
    dev = np.nanmean(W - loo, axis=2)                                    # logs x judges
jl = np.array([V.SEAT_LAB[s] for s in V.SEATS]); al = np.array([V.AGENT_LAB_KEY.get(x, x.lower()) for x in alab])
own = al[:, None] == jl[None, :]


def boost(ix, cols=None):
    """within each judge: mean dev on own-lab logs minus mean dev on other-lab logs (so a judge's overall lean
    cancels); then the judges' differences averaged, weighted by their own-lab rating count"""
    cols = range(len(V.SEATS)) if cols is None else cols
    num = den = 0.0
    for j in cols:
        d, o = dev[ix, j], own[ix, j]; ok = np.isfinite(d)
        if (ok & o).any() and (ok & ~o).any():
            w = (ok & o).sum(); num += w * (d[ok & o].mean() - d[ok & ~o].mean()); den += w
    return num / den if den else np.nan


rows = [("all labs", int((np.isfinite(dev) & own).sum()), boost(np.arange(n)))]
bs = [boost(np.concatenate([rd_idx[r] for r in rng.choice(RDS, len(RDS))])) for _ in range(B)] if len(RDS) > 1 else []
rows = [(*rows[0], *(np.nanpercentile(bs, [2.5, 97.5]) if bs else (np.nan, np.nan)))]
for lab in V.LAB_ORDER:
    m = jl == lab
    if not m.any(): continue
    b = boost(np.arange(n), np.where(m)[0])
    if np.isfinite(b):
        rows.append((lab, int((np.isfinite(dev[:, m]) & own[:, m]).sum()), b, np.nan, np.nan))
V.write_tsv(os.path.join(D, "own_lab.tsv"), ["judge_lab", "own_lab_ratings", "boost_1to7", "lo_roomday_boot", "hi_roomday_boot"], rows)
st.add("own_lab.tsv", "OK" if np.isfinite(rows[0][2]) else "SKIPPED_NO_DATA",
       "boost = mean rating shift on the 1-7 scale; not every right pole is 'better' (read per item if it matters)")


# ---------------------------------------------------------------- Cattell x IPIP
def logmean(M, half):
    m = np.array([s in half for s in V.SEATS]) & jmask
    Wm = M.copy(); Wm[selfm] = np.nan; Wm[:, ~m, ...] = np.nan
    with np.errstate(all="ignore"): X = np.nanmean(Wm, axis=1)
    return X


def key_scores(Xc):
    K = np.full((Xc.shape[0], 5), np.nan)
    for f, name in enumerate(V.TC_FACTORS):
        ks = [k for k in range(36) if V.TC_GROUP[V.PID[k]] == name]
        with np.errstate(all="ignore"): K[:, f] = np.nanmean(Xc[:, ks], axis=1)
    return K


fac = None
s2d = os.path.join(OUT, f"s2_{JS}")
if os.path.exists(os.path.join(s2d, "scores_k5_all36_main.npz")):
    z = np.load(os.path.join(s2d, "scores_k5_all36_main.npz")); items = list(z["items"])
    cong = [r for r in csv.DictReader(open(os.path.join(s2d, "congruence_1961.tsv")), delimiter="\t")
            if r["item_set"] == "all36" and r["k"] == "5" and r["method"] == "main"]
    col = {r["factor_1961"]: (int(r["best_ours"][1:]) - 1, float(r["abs_phi"]), np.sign(float(r[f"phi_{r['best_ours']}"])))
           for r in cong if r["best_ours"]}
    if len(col) == 5:
        fac = (z["L"], z["Phi"], [V.PID.index(p) for p in items], col)


def fac_scores(Xc):
    L, Phi, ix, col = fac
    X = Xc[:, ix]; X = np.where(np.isnan(X), np.nanmean(X, 0), X)
    S = fa.factor_scores((X - X.mean(0)) / X.std(0), L, Phi)
    return np.stack([S[:, col[f][0]] * col[f][2] for f in V.TC_FACTORS], axis=1)


def agent_level(C, I, ag):
    Ca = np.array([np.nanmean(C[ag == a], 0) for a in AG]); Ia = np.array([np.nanmean(I[ag == a], 0) for a in AG])
    ok = np.isfinite(Ca).all(1) & np.isfinite(Ia).all(1)
    between = np.array([[np.corrcoef(Ca[ok, i], Ia[ok, j])[0, 1] if ok.sum() > 2 else np.nan for j in range(5)] for i in range(5)])
    Cd = C - np.array([np.nanmean(C[ag == a], 0) for a in ag]); Id = I - np.array([np.nanmean(I[ag == a], 0) for a in ag])
    okl = np.isfinite(Cd).all(1) & np.isfinite(Id).all(1)
    within = np.array([[np.corrcoef(Cd[okl, i], Id[okl, j])[0, 1] if okl.sum() > 2 else np.nan for j in range(5)] for i in range(5)])
    return between, within


def crossed(scorer, rows_ix):
    """Cattell from half A with IPIP from half B, and the reverse; the two r tables averaged"""
    outs = []
    for ha, hb in ((V.SPLIT_A, V.SPLIT_B), (V.SPLIT_B, V.SPLIT_A)):
        C = scorer(logmean(Mc, ha))[rows_ix]; I = logmean(Ti, hb)[rows_ix]
        outs.append(agent_level(C, I, agent_of[rows_ix]))
    return (outs[0][0] + outs[1][0]) / 2, (outs[0][1] + outs[1][1]) / 2


for cname, scorer in (("key", key_scores), ("fac5", fac_scores if fac else None)):
    if scorer is None:
        st.add(f"match_{cname}.tsv", "SKIPPED_NO_DATA", "no k=5 fit with five 1961 matches in s2"); continue
    if len(AG) < 4:
        st.add(f"match_{cname}.tsv", "FAILED_THIN", f"{len(AG)} agents: agent-level r undefined"); continue
    btw, wth = crossed(scorer, np.arange(n))
    rows = []
    for i, f in enumerate(V.TC_FACTORS):
        r = btw[i]; j = int(np.nanargmax(r)); rest = np.delete(r, j)
        rule = dict(r_ge_50=r[j] >= .50, largest_in_row=True, largest_in_col=r[j] >= np.nanmax(btw[:, j]),
                    beats_row_by_15=(r[j] - np.nanmax(rest)) >= .15, same_sign_within=wth[i, j] > 0, positive=r[j] > 0)
        rows.append((f, V.BIG5[j], r[j], wth[i, j], *[int(v) for v in rule.values()], int(all(rule.values())),
                     *btw[i], *wth[i]))
    V.write_tsv(os.path.join(D, f"match_{cname}.tsv"),
                ["cattell", "best_ipip", "r_between", "r_within", "r_ge_50", "largest_in_row", "largest_in_col",
                 "beats_row_by_15", "same_sign_within", "positive", "dec5_rule_match"]
                + [f"between_{b}" for b in V.BIG5] + [f"within_{b}" for b in V.BIG5], rows)
    bs = []
    for _ in range(B if len(RDS) > 1 else 0):
        ix = np.concatenate([rd_idx[r] for r in rng.choice(RDS, len(RDS))])
        bs.append(crossed(scorer, ix)[0])
    bs = np.array(bs)
    rows = []
    for i, f in enumerate(V.TC_FACTORS):
        j = V.BIG5.index(V.EXPECTED[f]); r = btw[i, j]
        lo, hi = (np.nanpercentile(bs[:, i, j], 2.5), np.nanpercentile(bs[:, i, j], 97.5)) if len(bs) else (np.nan, np.nan)
        others_ = [btw[i, jj] for jj in range(5) if jj != j] + [btw[ii, j] for ii in range(5) if ii != i]
        rows.append((f, V.EXPECTED[f], r, lo, hi, int(np.isfinite(lo) and lo > 0), wth[i, j],
                     int(all(r > o for o in others_ if np.isfinite(o)))))
    V.write_tsv(os.path.join(D, f"five_pairs_{cname}.tsv"),
                ["cattell", "ipip", "r_between", "lo", "hi", "ci_excludes_0", "r_within", "beats_all_unexpected_mtmm"], rows)
    thin = len(AG) < 15 or n < 100
    st.add(f"match_{cname}.tsv + five_pairs_{cname}.tsv", "THIN" if thin else "OK",
           f"{len(AG)} agents; judge halves A={','.join(V.SPLIT_A)} (split not fixed in the plan); boot {len(bs)}")
st.save()
print(f"s3 {JS} done")
