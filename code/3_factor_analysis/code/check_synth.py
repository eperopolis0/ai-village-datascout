#!/usr/bin/env python3
"""SELFTEST checks on a synthetic run (regen_all.sh --selftest). Known answers from synth_export.py truth.npz.
Each check prints PASS/FAIL; a NEGATIVE CONTROL (a wrong truth) must FAIL, or the check cannot fail and proves nothing.
  python3 check_synth.py OUT_DIR TRUTH_NPZ        exit 0 = all checks pass and every negative control fails."""
import csv, os, sys
import numpy as np
import vlib as V
from vlib import fa

OUT, TR = sys.argv[1], sys.argv[2]
t = np.load(TR, allow_pickle=True); LT = t["L"]
res = []


def check(name, ok, detail):
    res.append((name, bool(ok), detail)); print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")


def tsv(p): return list(csv.DictReader(open(p), delimiter="\t"))


for js in ("all", "nohaiku"):
    z = np.load(os.path.join(OUT, f"s2_{js}", "scores_k5_all36_main.npz"))
    _, m, _ = fa.tucker(z["L"], LT)
    check(f"{js}: k=5 loadings recover the true structure (mean Tucker phi >= .95)", m >= .95, f"{m:.4f}")
    rng = np.random.default_rng(1); wrong = LT[rng.permutation(36)]
    _, mw, _ = fa.tucker(z["L"], wrong)
    check(f"{js}: NEGATIVE CONTROL, rows-shuffled truth must NOT pass (phi < .95)", mw < .95, f"{mw:.4f}")
    nf = {r["criterion"]: int(r["k"]) for r in tsv(os.path.join(OUT, f"s2_{js}", "nfactors.tsv"))}
    check(f"{js}: parallel analysis finds the 5 true traits", nf["parallel analysis, PCA eigenvalues"] == 5, str(nf))
    fp = tsv(os.path.join(OUT, f"s3_{js}", "five_pairs_key.tsv"))
    check(f"{js}: all five expected pairs positive, CI excludes 0", all(r["ci_excludes_0"] == "1" and float(r["r_between"]) > 0 for r in fp),
          ", ".join(f"{float(r['r_between']):.2f}" for r in fp))
    ol = tsv(os.path.join(OUT, f"s3_{js}", "own_lab.tsv"))[0]
    check(f"{js}: no own-lab boost was planted (|boost| < .05)", abs(float(ol["boost_1to7"])) < .05, ol["boost_1to7"])
    sf = tsv(os.path.join(OUT, f"s3_{js}", "self.tsv"))
    check(f"{js}: planted self boost (+1) shows (every judge's self-minus-others > 0.3)", all(float(r["self_minus_others_1to7"]) > .3 for r in sf),
          f"{len(sf)} judges")
    check(f"{js}: Haiku in/out of the judge set as asked", ("haiku45" in {r["seat"] for r in sf}) == (js == "all"), js)
cnt = {(r["scope"], r["what"]): r["value"] for r in tsv(os.path.join(OUT, "s1", "counts.tsv"))}
check("s1: 20 not-OK main jobs replaced by their re-send rows (last record per job decides)",
      cnt[("cattell", "main_jobs_ok")] == "8400" and cnt[("cattell", "jobs_from_redraw")] == "20", f"ok {cnt[('cattell', 'main_jobs_ok')]}")
ct = {r["item"]: float(r["ct_share"]) for r in tsv(os.path.join(OUT, "s2_all", "ct_rate_item.tsv"))}
check("s2: the planted high-CT items (p31, p32, p35) are the ctdrop set",
      tsv(os.path.join(OUT, "s2_all", "item_sets.tsv"))[1]["items_dropped"] == "p31,p32,p35", str({k: round(v, 2) for k, v in ct.items() if v > .3}))

# 2026-12-08 bug: best_ours was taken from a one-to-one Tucker assignment, which can differ from the row's own
# best match (Dependability got F4/.3836 while phi_F1=.7130 was bigger). Re-check every row, every judge set.
cong_bad = []
for js in ("all", "nohaiku"):
    for r in tsv(os.path.join(OUT, f"s2_{js}", "congruence_1961.tsv")):
        phis = [float(r[f"phi_F{j}"]) for j in range(1, 6) if r[f"phi_F{j}"] != ""]
        jbest = max(range(len(phis)), key=lambda j: abs(phis[j]))
        exp_best, exp_abs = f"F{jbest + 1}", abs(phis[jbest])
        if r["best_ours"] != exp_best or abs(float(r["abs_phi"]) - exp_abs) > 1e-9:
            cong_bad.append(f"{js}/{r['item_set']}/k{r['k']}/{r['method']}/{r['factor_1961']}: "
                             f"best_ours={r['best_ours']} abs_phi={r['abs_phi']} but argmax|phi|={exp_best} ({exp_abs:.4f})")
check("s2: congruence_1961.tsv best_ours == row-wise argmax |phi| (every row, every judge set)",
      not cong_bad, "ok" if not cong_bad else "; ".join(cong_bad[:5]) + (f" ... +{len(cong_bad) - 5} more" if len(cong_bad) > 5 else ""))
bad = [r for r in res if not r[1]]
print(f"\nSELFTEST: {len(res) - len(bad)}/{len(res)} checks pass" + ("" if not bad else f"; FAILED: {[b[0] for b in bad]}"))
sys.exit(1 if bad else 0)
