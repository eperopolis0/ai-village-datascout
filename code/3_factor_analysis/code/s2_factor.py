#!/usr/bin/env python3
"""STEP 2: the factor analysis (analysis plan items 1, 4, 5, 6 and the 1961 replication arm). Reads OUT/s1/arrays.npz.
  python3 s2_factor.py OUT_DIR JUDGES        JUDGES = all | nohaiku  (Q13: every result with and without Haiku 4.5)
Per item set (Q10, Q38):  all36 = all 36 items; ctdrop = without items CT on > 50% of (log, judge) answers;
                          noflag = without jealous, neurotic, hypochondriacal (p32, p33, p35).
Per k in K_LIST (default 4 5; plan: "4- and 5-factor"):
  main   PAF + oblimin (quartimin), as past Village runs                                   [Q41]
  vmx    PAF + varimax: the "1961 replication" arm (T&C rotated orthogonally, varimax check) [tupes-christal-1961-method.txt]
  pca    principal components + oblimin, robustness                                        [Q41]
Factors are signed (largest loading positive) and ordered by % variance, biggest first.
Also: parallel analysis + Velicer MAP (k checks); Tucker's phi with the 1961 mean printed loadings on p01-p30 (the
only rows transcribed), one-to-one, >= .85 = fair match [Q43]; ML confirmatory fit of the 1961 five-group key on the
item set [Q41a]; unit-weight 1961 key scores per log; regression factor scores, agent score = mean of its logs'
scores [Q42]; intervals two ways, both written (the plan left open which one fills the agent map):
  boot   room-day cluster bootstrap (B = $BOOT, default 500): loadings CI (Q45 italics) and agent-mean CI [Q29]
  ar1    pooled AR(1) effective-n t-interval on agent means, as traits_k.py / peers_k.py [Q44]
Writes OUT/s2_<JUDGES>/... and OUT/status/s2_<JUDGES>.tsv."""
import os, sys, warnings
import numpy as np
from scipy import optimize, stats
import vlib as V
from vlib import fa

warnings.filterwarnings("ignore", category=RuntimeWarning)
OUT, JS = sys.argv[1], sys.argv[2]
B = int(os.environ.get("BOOT", "500")); KS = [int(k) for k in os.environ.get("K_LIST", "4 5").split()]
SEED = 20261208
D = os.path.join(OUT, f"s2_{JS}"); os.makedirs(D, exist_ok=True)
st = V.Status(OUT, f"s2_{JS}")
A = np.load(os.path.join(OUT, "s1", "arrays.npz"), allow_pickle=True)
X_all = A[f"Xc_{JS}"]; agent_of = A["agent_of"]; rd_of = A["rd_of"]; day_of = A["day_of"]
Mc, Hc, selfm = A["Mc"], A["Hc"], A["selfm"]
n = X_all.shape[0]; AG = sorted(set(agent_of)); RDS = sorted(set(rd_of))
jmask = np.array([JS == "all" or s != V.HAIKU for s in V.SEATS])

# ---------------------------------------------------------------- item sets
answered = Hc & ~selfm & jmask[None, :]
ct_item = np.array([np.isnan(Mc[:, :, k][answered]).mean() if answered.any() else np.nan for k in range(36)])
SETS = {"all36": list(range(36)),
        "ctdrop": [k for k in range(36) if not ct_item[k] > 0.5],
        "noflag": [k for k in range(36) if V.PID[k] not in V.FLAGGED_Q38]}
V.write_tsv(os.path.join(D, "item_sets.tsv"), ["set", "n_items", "items_dropped"],
            [(s, len(ix), ",".join(V.PID[k] for k in range(36) if k not in ix)) for s, ix in SETS.items()])
V.write_tsv(os.path.join(D, "ct_rate_item.tsv"), ["item", "left_pole_1", "right_pole_7", "ct_share", "dropped_in_ctdrop"],
            [(V.PID[k], *V.POLES[V.PID[k]], ct_item[k], int(k not in SETS["ctdrop"])) for k in range(36)])


def usable(ix):
    """drop items with no data or zero variance (only happens on thin data); report what was dropped"""
    X = X_all[:, ix]
    ok = [j for j, k in enumerate(ix) if np.isfinite(X[:, j]).all() and X[:, j].std() > 0]
    return [ix[j] for j in ok], [V.PID[k] for j, k in enumerate(ix) if j not in ok]


def orient(L, Phi=None):
    k = L.shape[1]
    sg = np.array([1.0 if L[np.argmax(np.abs(L[:, j])), j] >= 0 else -1.0 for j in range(k)])
    L = L * sg; Phi = np.eye(k) if Phi is None else Phi * np.outer(sg, sg)
    o = np.argsort(-(L ** 2).sum(0))
    return L[:, o], Phi[np.ix_(o, o)]


def fit(X, k, method):
    R = np.corrcoef(X, rowvar=False)
    if method == "pca":
        w, Vv = np.linalg.eigh(R); i = np.argsort(w)[::-1][:k]
        L0 = Vv[:, i] * np.sqrt(np.clip(w[i], 0, None)); conv = True
        L, Phi = fa.oblimin(L0)
    else:
        L0, h, conv = fa.paf(R, k)
        if method == "vmx": L, _ = fa.varimax(L0); Phi = np.eye(k)
        else: L, Phi = fa.oblimin(L0)
    L, Phi = orient(L, Phi)
    return L, Phi, conv


def align(Lb, Phib, Lref):
    """match bootstrap factors to the reference one-to-one by Tucker's phi; flip signs to agree"""
    pairs, _, _ = fa.tucker(Lb, Lref)
    perm = [l for t, l, p in pairs]; sg = np.array([np.sign(p) or 1.0 for t, l, p in pairs])
    return Lb[:, perm] * sg, Phib[np.ix_(perm, perm)] * np.outer(sg, sg), np.array([abs(p) for t, l, p in pairs])


def scores(X, L, Phi):
    Z = (X - X.mean(0)) / X.std(0)
    return fa.factor_scores(Z, L, Phi)


def agent_means(S, ag):
    return np.array([S[ag == a].mean(0) if (ag == a).any() else np.full(S.shape[1], np.nan) for a in AG])


def ar1_intervals(S):
    K = S.shape[1]; num, den = np.zeros(K), np.zeros(K)
    for a in AG:
        ix = np.where(agent_of == a)[0]; ix = ix[np.argsort(day_of[ix])]
        R = S[ix] - S[ix].mean(0); num += (R[:-1] * R[1:]).sum(0); den += (R ** 2).sum(0)
    rho = np.where(den > 0, num / np.where(den > 0, den, 1), 0.0)
    out = []
    for a in AG:
        Xa = S[agent_of == a]; m = Xa.mean(0); na = len(Xa)
        neff = np.maximum(1.0, na * (1 - rho) / (1 + rho)); lo = np.full(K, np.nan); hi = np.full(K, np.nan)
        if na >= 2:
            sd = Xa.std(0, ddof=1)
            for j in range(K):
                if neff[j] > 1:
                    hw = stats.t.ppf(0.975, neff[j] - 1) * sd[j] / np.sqrt(neff[j]); lo[j], hi[j] = m[j] - hw, m[j] + hw
        out.append((a, na, m, lo, hi))
    return out, rho


def cfa_key(X, items):
    """ML CFA: each item loads only on its 1961 group factor; groups correlate; unique variances free.
    Fit on the correlation matrix. Returns dict of fit indices (N = logs; logs share room-days, so chi2 is optimistic)."""
    S = np.corrcoef(X, rowvar=False); p = len(items); N = X.shape[0]
    grp = [V.TC_FACTORS.index(V.TC_GROUP[V.PID[k]]) for k in items]; fs = sorted(set(grp)); m = len(fs)
    gi = [fs.index(g) for g in grp]; tri = np.tril_indices(m)
    _, ldS = np.linalg.slogdet(S)

    def unpack(th):
        lam = th[:p]; Cl = np.zeros((m, m)); Cl[tri] = th[p:p + len(tri[0])]; psi = np.exp(th[p + len(tri[0]):])
        P = Cl @ Cl.T + 1e-9 * np.eye(m); d = np.sqrt(np.diag(P)); P = P / np.outer(d, d)
        Lm = np.zeros((p, m)); Lm[np.arange(p), gi] = lam
        return Lm, P, psi

    def F(th):
        Lm, P, psi = unpack(th); Sig = Lm @ P @ Lm.T + np.diag(psi)
        s, ld = np.linalg.slogdet(Sig)
        if s <= 0: return 1e10
        return ld + np.trace(S @ np.linalg.inv(Sig)) - ldS - p
    th0 = np.concatenate([np.full(p, 0.5), np.eye(m)[tri], np.log(np.full(p, 0.75))])
    r = optimize.minimize(F, th0, method="L-BFGS-B", options={"maxiter": 5000})
    Lm, P, psi = unpack(r.x); Sig = Lm @ P @ Lm.T + np.diag(psi)
    q = p + m * (m - 1) // 2 + p; df = p * (p + 1) // 2 - q
    chi2 = (N - 1) * r.fun; chi0 = -(N - 1) * ldS; df0 = p * (p - 1) // 2
    rmsea = np.sqrt(max(chi2 - df, 0) / (df * (N - 1))) if df > 0 and N > 1 else np.nan
    cfi = 1 - max(chi2 - df, 0) / max(chi0 - df0, chi2 - df, 1e-12)
    res = (S - Sig)[np.tril_indices(p)]; srmr = float(np.sqrt((res ** 2).mean()))
    return dict(converged=bool(r.success), chi2=chi2, df=df, rmsea=rmsea, cfi=cfi, srmr=srmr, n_logs=N, n_items=p,
                min_loading=float(Lm[np.arange(p), gi].min()))


# ---------------------------------------------------------------- k checks on the main item set
ix0, dropped0 = usable(SETS["all36"])
if dropped0: st.add("item check", "THIN", f"dropped for no data / zero variance: {','.join(dropped0)}")
X0 = X_all[:, ix0]
minn = max(KS) * 3
if n < minn or len(ix0) <= max(KS):
    st.add("everything in s2", "FAILED_THIN", f"{n} logs, {len(ix0)} usable items: too few to fit k = {KS}")
    st.save(); print("s2: too thin to fit; status written"); sys.exit(0)
pa = fa.parallel_analysis(X0, n_iter=int(os.environ.get("PA_ITER", "500")), seed=0)
R0 = np.corrcoef(X0, rowvar=False); w, Vv = np.linalg.eigh(R0); o = np.argsort(w)[::-1]; w, Vv = w[o], Vv[:, o]
mask = ~np.eye(len(ix0), dtype=bool); fm = [float((R0[mask] ** 2).mean())]
for k in range(1, min(15, len(ix0) - 1) + 1):
    Lk = Vv[:, :k] * np.sqrt(np.clip(w[:k], 0, None)); res = R0 - Lk @ Lk.T
    dd = np.sqrt(np.clip(np.diag(res), 1e-12, None)); fm.append(float(((res / np.outer(dd, dd))[mask] ** 2).mean()))
V.write_tsv(os.path.join(D, "nfactors.tsv"), ["criterion", "k"],
            [("parallel analysis, PCA eigenvalues", pa["k_pca"]), ("parallel analysis, FA (SMC) eigenvalues", pa["k_fa"]),
             ("Velicer MAP", int(np.argmin(fm))), ("eigenvalues > 1", int((w > 1).sum()))])
V.write_tsv(os.path.join(D, "eigen.tsv"), ["k", "eigenvalue", "pa_threshold_pca", "pct_variance"],
            [(i + 1, w[i], pa["thr_pca"][i], 100 * w[i] / len(ix0)) for i in range(len(w))])
st.add("nfactors.tsv", "OK" if n >= 100 else "THIN", f"PA-PCA {pa['k_pca']}, PA-FA {pa['k_fa']}, MAP {int(np.argmin(fm))}")

TCL = V.tc1961_loadings()
rng = np.random.default_rng(SEED)
rd_idx = {r: np.where(rd_of == r)[0] for r in RDS}
cfa_rows, phi_rows, var_rows = [], [], []

for sname, six in SETS.items():
    ix, dropped = usable(six); X = X_all[:, ix]; items = [V.PID[k] for k in ix]
    if dropped and sname != "all36": st.add(f"{sname} item check", "THIN", f"dropped {','.join(dropped)}")
    try:
        c = cfa_key(X, ix); cfa_rows.append((sname, *[c[k] for k in ("n_logs", "n_items", "chi2", "df", "rmsea", "cfi", "srmr", "min_loading", "converged")]))
    except Exception as e:  # noqa: BLE001
        st.add(f"cfa {sname}", "FAILED", repr(e)[:200])
    for K in KS:
        for meth in ("main", "vmx", "pca"):
            tag = f"k{K}_{sname}_{meth}"
            try:
                L, Phi, conv = fit(X, K, meth)
            except Exception as e:  # noqa: BLE001
                st.add(f"loadings_{tag}.tsv", "FAILED", repr(e)[:200]); continue
            var = (L ** 2).sum(0) / len(ix)
            var_rows += [(sname, K, meth, f"F{j + 1}", var[j], int(conv)) for j in range(K)]
            # 1961 congruence on the transcribed rows (p01-p30) present in this set
            r30 = [i for i, p in enumerate(items) if p in V.PID[:30]]
            T = TCL[[V.PID.index(items[i]) for i in r30]]
            pairs, mphi, C = fa.tucker(L[r30], T)  # pairs/mphi = one-to-one assignment (not used for best_ours: see below)
            for t, f61 in enumerate(V.TC_FACTORS):
                # best_ours is THIS 1961 construct's own best-matching factor: argmax |phi| over its own row
                # (phi_F1..phi_FK). NOT the one-to-one Tucker assignment above, which can give a different (and
                # globally-optimal-but-row-wrong) factor to a construct whose best factor was already claimed by
                # another 1961 construct's row (2026-12-08 bug: Dependability got F4/.3836 while phi_F1=.7130).
                row = C[:, t]
                jbest = int(np.argmax(np.abs(row)))
                l, p = jbest, row[jbest]
                phi_rows.append((sname, K, meth, f61, f"F{l + 1}" if l >= 0 else "", abs(p), int(abs(p) >= 0.85),
                                 *[C[j, t] for j in range(K)] + [np.nan] * (5 - K), len(r30)))
            boot_note, lo, hi, Ab_lo, Ab_hi, nb = "", None, None, None, None, 0
            S = scores(X, L, Phi); am = agent_means(S, agent_of)
            if meth == "main" and sname == "all36" and B > 0:
                Lb_all, Am_all = [], []
                for b in range(B):
                    pick = rng.choice(RDS, size=len(RDS), replace=True)
                    rows = np.concatenate([rd_idx[r] for r in pick])
                    Xb = X[rows]
                    if (Xb.std(0) == 0).any(): continue
                    try:
                        Lb, Phib, _ = fit(Xb, K, "main"); Lb, Phib, _ = align(Lb, Phib, L)
                    except Exception:  # noqa: BLE001
                        continue
                    Lb_all.append(Lb); Sb = scores(Xb, Lb, Phib); Am_all.append(agent_means(Sb, agent_of[rows]))
                nb = len(Lb_all)
                if nb >= 20:
                    Lb_all = np.array(Lb_all); Am_all = np.array(Am_all)
                    lo, hi = np.percentile(Lb_all, 2.5, 0), np.percentile(Lb_all, 97.5, 0)
                    Ab_lo, Ab_hi = np.nanpercentile(Am_all, 2.5, 0), np.nanpercentile(Am_all, 97.5, 0)
                else:
                    boot_note = f"bootstrap kept {nb} of {B} replicates (< 20): no intervals"
            with open(os.path.join(D, f"loadings_{tag}.tsv"), "w") as fh:
                fh.write("item\tleft_pole_1\tright_pole_7\tgroup_1961\t" + "\t".join(
                    f"F{j + 1}\tF{j + 1}_lo\tF{j + 1}_hi\tF{j + 1}_ci_has0" for j in range(K)) + "\th2\n")
                for i, p in enumerate(items):
                    cells = []
                    for j in range(K):
                        a, b_ = (lo[i, j], hi[i, j]) if lo is not None else (np.nan, np.nan)
                        cells += [V.fmt(L[i, j]), V.fmt(a), V.fmt(b_), "" if lo is None else str(int(a <= 0 <= b_))]
                    fh.write(f"{p}\t{V.POLES[p][0]}\t{V.POLES[p][1]}\t{V.TC_GROUP[p]}\t" + "\t".join(cells)
                             + f"\t{V.fmt(float((L[i] ** 2).sum()))}\n")
            V.write_tsv(os.path.join(D, f"phi_{tag}.tsv"), [""] + [f"F{j + 1}" for j in range(K)],
                        [(f"F{i + 1}", *Phi[i]) for i in range(K)])
            if meth == "main":
                ar, rho = ar1_intervals(S)
                hdr = ["agent", "n_logs"]
                for j in range(K): hdr += [f"F{j + 1}", f"F{j + 1}_boot_lo", f"F{j + 1}_boot_hi", f"F{j + 1}_boot_excl0",
                                           f"F{j + 1}_ar1_lo", f"F{j + 1}_ar1_hi", f"F{j + 1}_ar1_excl0"]
                rows_ = []
                for ai, (a, na, m, l1, h1) in enumerate(ar):
                    r_ = [a, na]
                    for j in range(K):
                        bl = Ab_lo[ai, j] if Ab_lo is not None else np.nan; bh = Ab_hi[ai, j] if Ab_hi is not None else np.nan
                        r_ += [m[j], bl, bh, "" if not np.isfinite(bl) else int(bl > 0 or bh < 0),
                               l1[j], h1[j], "" if not np.isfinite(l1[j]) else int(l1[j] > 0 or h1[j] < 0)]
                    rows_.append(r_)
                V.write_tsv(os.path.join(D, f"agentmap_{tag}.tsv"), hdr, rows_)
                np.savez(os.path.join(D, f"scores_{tag}.npz"), S=S, L=L, Phi=Phi, items=np.array(items),
                         agent_of=agent_of, rho=rho)
            thin = n < 100 or len(RDS) < 30
            st.add(f"loadings_{tag}.tsv", ("THIN" if thin else "OK") if conv else "FAILED_NOT_CONVERGED",
                   (f"boot {nb}/{B}; " if meth == "main" and sname == "all36" else "") + boot_note)

# unit-weight 1961 key scores per log (score by the 1961 key; used by s3 for the five-pair test)
KEY = np.zeros((n, 5))
for f, name in enumerate(V.TC_FACTORS):
    ks = [k for k in SETS["all36"] if V.TC_GROUP[V.PID[k]] == name and np.isfinite(X_all[:, k]).all()]
    KEY[:, f] = X_all[:, ks].mean(1) if ks else np.nan
np.save(os.path.join(D, "key1961_scores.npy"), KEY)
V.write_tsv(os.path.join(D, "cfa_1961_key.tsv"), ["item_set", "n_logs", "n_items", "chi2", "df", "rmsea", "cfi", "srmr",
                                                   "min_loading", "converged"], cfa_rows)

# self-check (2026-12-08 bug fix): best_ours/abs_phi must equal the row's own argmax |phi| over phi_F1..phi_F5,
# independent of how they were produced -- re-derives them from the printed phi columns and fails the build on
# any disagreement, so a regression to the one-to-one-assignment bug cannot ship silently again.
for r in phi_rows:
    sname_, K_, meth_, f61_, best_, absphi_, fair_, pF1, pF2, pF3, pF4, pF5, n30_ = r
    phis = [v for v in (pF1, pF2, pF3, pF4, pF5) if isinstance(v, (int, float)) and not np.isnan(v)]
    assert phis, f"congruence_1961 self-check: {sname_} k{K_} {meth_} {f61_}: no phi values in row"
    jbest = max(range(len(phis)), key=lambda j: abs(phis[j])); exp_best, exp_abs = f"F{jbest + 1}", abs(phis[jbest])
    assert best_ == exp_best, (f"congruence_1961 self-check FAILED: {sname_} k{K_} {meth_} {f61_}: "
                                f"best_ours={best_!r} but argmax|phi| over the row is {exp_best} (phis={phis})")
    assert abs(absphi_ - exp_abs) < 1e-9, (f"congruence_1961 self-check FAILED: {sname_} k{K_} {meth_} {f61_}: "
                                            f"abs_phi={absphi_} != |phi_{exp_best}|={exp_abs}")
    assert fair_ == int(exp_abs >= 0.85), (f"congruence_1961 self-check FAILED: {sname_} k{K_} {meth_} {f61_}: "
                                            f"fair_ge_085={fair_} inconsistent with abs_phi={exp_abs}")

V.write_tsv(os.path.join(D, "congruence_1961.tsv"), ["item_set", "k", "method", "factor_1961", "best_ours", "abs_phi",
                                                     "fair_ge_085", "phi_F1", "phi_F2", "phi_F3", "phi_F4", "phi_F5",
                                                     "n_rows_p01_p30"], phi_rows)
V.write_tsv(os.path.join(D, "variance.tsv"), ["item_set", "k", "method", "factor", "share_of_item_variance", "converged"],
            var_rows)
st.add("cfa_1961_key.tsv", "OK" if cfa_rows else "FAILED", "N = logs (non-independent: chi2/RMSEA optimistic)")
st.add("congruence_1961.tsv", "OK", "1961 loadings exist for p01-p30 only; p31-p36 not transcribed (MANUAL)")
st.save()
print(f"s2 {JS} done: B={B}, k={KS}")
