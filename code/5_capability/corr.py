"""Correlate each Village trait (agent means) with each benchmark / project measure across agents.
Inputs: scores.tsv (public benchmarks) + house.tsv (the project's own measures, optional, not included; same long format). Output: corr.tsv, EVERY pair
computed (no filtering by size). Bootstrap: resample agents with replacement, 10,000 draws, seed 1208, percentile 95% CI;
draws where either column is constant are skipped (count in n_boot_ok).
Subsets: all = every agent with both values; ge10 = agents with >= 10 logs; claude / claude_ge10 = Claude agents only;
within_lab_ge10 = ge10 agents, trait and measure each centered on the lab mean (labs with >= 2 such agents only),
which removes between-lab differences (house style) from the correlation."""
import csv, os
import numpy as np
from scipy import stats
HERE = os.path.dirname(os.path.abspath(__file__))
TRAITS = ["Steadiness", "Warmth", "Energy", "Imagination"]
B, SEED = 10000, 1208


def lab(a):
    for p, l in [("Claude", "Anthropic"), ("GPT", "OpenAI"), ("Gemini", "Google"), ("DeepSeek", "DeepSeek"),
                 ("Kimi", "Moonshot"), ("GLM", "Zhipu")]:
        if a.startswith(p): return l
    raise ValueError(a)


rows = list(csv.DictReader(open(os.path.join(HERE, "scores.tsv")), delimiter="\t"))
if os.path.exists(os.path.join(HERE, "house.tsv")):
    rows += list(csv.DictReader(open(os.path.join(HERE, "house.tsv")), delimiter="\t"))
T = {}
for r in rows:
    T[r["agent"]] = {"n_logs": int(r["n_logs"]), **{t: float(r[t]) for t in TRAITS}}
MEAS = {}
for r in rows:
    if r["value"] not in ("missing", ""):
        MEAS.setdefault(r["benchmark"], {})[r["agent"]] = float(r["value"])
KIND = {r["benchmark"]: r.get("kind") or "public" for r in rows}


def _rowcorr(X, Y):
    X = X - X.mean(1, keepdims=True); Y = Y - Y.mean(1, keepdims=True)
    return (X * Y).sum(1) / np.sqrt((X * X).sum(1) * (Y * Y).sum(1))


def boot(x, y, rng):
    n = len(x); I = rng.integers(0, n, (B, n))
    X, Y = x[I], y[I]
    ok = (np.ptp(X, 1) > 0) & (np.ptp(Y, 1) > 0); X, Y = X[ok], Y[ok]
    pr = _rowcorr(X, Y)
    sr = _rowcorr(stats.rankdata(X, axis=1), stats.rankdata(Y, axis=1))   # Spearman = Pearson on average ranks
    q = lambda a: (np.percentile(a, 2.5), np.percentile(a, 97.5))
    return q(pr), q(sr), int(ok.sum())


SUBSETS = ["all", "ge10", "claude", "claude_ge10", "within_lab_ge10"]
out = []
for m, vals in MEAS.items():
    for sub in SUBSETS:
        ag = [a for a in vals if a in T]
        if sub in ("ge10", "claude_ge10", "within_lab_ge10"): ag = [a for a in ag if T[a]["n_logs"] >= 10]
        if sub.startswith("claude"): ag = [a for a in ag if lab(a) == "Anthropic"]
        if sub == "within_lab_ge10":
            labs = {}
            for a in ag: labs.setdefault(lab(a), []).append(a)
            ag = [a for l, aa in labs.items() if len(aa) >= 2 for a in aa]
        if len(ag) < 5: continue
        y = np.array([vals[a] for a in ag])
        for t in TRAITS:
            x = np.array([T[a][t] for a in ag])
            if sub == "within_lab_ge10":
                L = np.array([lab(a) for a in ag])
                cen = lambda v: v - np.array([v[L == l].mean() for l in L])
                x, yy = cen(x), cen(y)
            else:
                yy = y
            rng = np.random.default_rng(SEED)
            pr = np.corrcoef(x, yy)[0, 1]; sr = stats.spearmanr(x, yy)[0]
            (plo, phi), (slo, shi), nb = boot(x, yy, rng)
            out.append({"measure": m, "kind": KIND[m], "trait": t, "subset": sub, "n_agents": len(ag),
                        "pearson_r": f"{pr:.3f}", "pearson_lo": f"{plo:.3f}", "pearson_hi": f"{phi:.3f}",
                        "spearman_rho": f"{sr:.3f}", "spearman_lo": f"{slo:.3f}", "spearman_hi": f"{shi:.3f}",
                        "pearson_ci_excl0": int(plo > 0 or phi < 0), "spearman_ci_excl0": int(slo > 0 or shi < 0),
                        "n_boot_ok": nb, "agents": ";".join(ag)})
# Partial correlation on release date: residualize trait and measure on release days (OLS), then correlate residuals.
# Pearson only (Spearman column = Spearman of the residuals). Subsets all and ge10.
REL = MEAS.get("control_release_days", {})
for m, vals in MEAS.items():
    if m == "control_release_days": continue
    for sub in ("all", "ge10"):
        ag = [a for a in vals if a in T and a in REL and (sub == "all" or T[a]["n_logs"] >= 10)]
        if len(ag) < 6: continue
        z = np.array([REL[a] for a in ag]); Z = np.c_[np.ones(len(ag)), z]
        res = lambda v: v - Z @ np.linalg.lstsq(Z, v, rcond=None)[0]
        yy = res(np.array([vals[a] for a in ag]))
        for t in TRAITS:
            x = res(np.array([T[a][t] for a in ag]))
            rng = np.random.default_rng(SEED)
            pr = np.corrcoef(x, yy)[0, 1]; sr = stats.spearmanr(x, yy)[0]
            (plo, phi), (slo, shi), nb = boot(x, yy, rng)   # resamples residuals (release fit held fixed)
            out.append({"measure": m, "kind": KIND[m], "trait": t, "subset": sub + "_partial_release", "n_agents": len(ag),
                        "pearson_r": f"{pr:.3f}", "pearson_lo": f"{plo:.3f}", "pearson_hi": f"{phi:.3f}",
                        "spearman_rho": f"{sr:.3f}", "spearman_lo": f"{slo:.3f}", "spearman_hi": f"{shi:.3f}",
                        "pearson_ci_excl0": int(plo > 0 or phi < 0), "spearman_ci_excl0": int(slo > 0 or shi < 0),
                        "n_boot_ok": nb, "agents": ";".join(ag)})
with open(os.path.join(HERE, "corr.tsv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0]), delimiter="\t"); w.writeheader(); w.writerows(out)
print(len(out), "pairs written to corr.tsv")
