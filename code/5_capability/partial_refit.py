"""Release-date partial correlation, Steadiness x AA Progress Index, with a bootstrap that REFITS the release-date
regression in every draw (reviewer audit 2026-12-08: corr.py's *_partial_release CIs resample residuals with the
release fit held fixed, which is too narrow).
Each draw: resample agents with replacement; regress trait and measure on release days (OLS with intercept) within the
draw; correlate the two residual vectors. 10,000 draws, seed 1208, percentile 95% CI. Draws where release days, the
trait or the measure is constant are skipped (count printed). Agent sets = corr.tsv's ge10_partial_release and
all_partial_release rows (read from its 'agents' column, so the subsets match exactly). Point r = the full-sample partial
r (must equal corr.tsv's pearson_r). Inputs: scores.tsv, corr.tsv. Output: partial_refit.tsv. $0, local only."""
import csv, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
B, SEED = 10000, 1208
TRAIT, MEAS, CTRL = "Steadiness", "aa_progress_index_v1", "control_release_days"

rows = list(csv.DictReader(open(os.path.join(HERE, "scores.tsv")), delimiter="\t"))
T, V = {}, {}
for r in rows:
    T[r["agent"]] = float(r[TRAIT])
    if r["value"] not in ("missing", ""):
        V.setdefault(r["benchmark"], {})[r["agent"]] = float(r["value"])
corr = list(csv.DictReader(open(os.path.join(HERE, "corr.tsv")), delimiter="\t"))


def partial(x, y, z):
    Z = np.c_[np.ones(len(z)), z]
    res = lambda v: v - Z @ np.linalg.lstsq(Z, v, rcond=None)[0]
    a, b = res(x), res(y)
    return float(np.dot(a - a.mean(), b - b.mean()) / np.sqrt(((a - a.mean()) ** 2).sum() * ((b - b.mean()) ** 2).sum()))


out = []
for sub in ("ge10_partial_release", "all_partial_release"):
    c = [r for r in corr if r["measure"] == MEAS and r["trait"] == TRAIT and r["subset"] == sub]
    assert len(c) == 1, sub
    ag = c[0]["agents"].split(";")
    x = np.array([T[a] for a in ag]); y = np.array([V[MEAS][a] for a in ag]); z = np.array([V[CTRL][a] for a in ag])
    r0 = partial(x, y, z)
    assert f"{r0:.3f}" == c[0]["pearson_r"], (sub, r0, c[0]["pearson_r"])
    rng = np.random.default_rng(SEED)
    rs = []
    for _ in range(B):
        I = rng.integers(0, len(ag), len(ag))
        if np.ptp(z[I]) == 0 or np.ptp(x[I]) == 0 or np.ptp(y[I]) == 0:
            continue
        r = partial(x[I], y[I], z[I])
        if np.isfinite(r):
            rs.append(r)
    lo, hi = np.percentile(rs, [2.5, 97.5])
    out.append({"measure": MEAS, "trait": TRAIT, "subset": sub, "n_agents": len(ag), "pearson_r": f"{r0:.3f}",
                "refit_lo": f"{lo:.3f}", "refit_hi": f"{hi:.3f}", "fixed_fit_lo": c[0]["pearson_lo"],
                "fixed_fit_hi": c[0]["pearson_hi"], "n_boot_ok": len(rs), "agents": ";".join(ag)})
    print(f"{sub}: n {len(ag)} r {r0:.3f} refit CI [{lo:.3f}, {hi:.3f}] (fixed fit [{c[0]['pearson_lo']}, "
          f"{c[0]['pearson_hi']}]); draws ok {len(rs)}/{B}")
with open(os.path.join(HERE, "partial_refit.tsv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0]), delimiter="\t"); w.writeheader(); w.writerows(out)
