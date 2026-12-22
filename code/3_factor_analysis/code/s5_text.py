#!/usr/bin/env python3
"""STEP 5: text from the tables. Tables and bullets only; the report's prose was written by its author.
  python3 s5_text.py OUT_DIR LABEL
  text/numbers.tsv      every number the page or README may cite: key, value, with-Haiku / without-Haiku, source file
  text/facts.txt        bullet facts drafted from numbers.tsv (a person rewrites them before use)
  text/methods-notes.txt  the WRITE-UP COMMITMENTS lines (plan items Q14, Q15, Q16, Q33, Q34) + the
                        fixed-before-data rules, filled with this run's numbers
  internal/q2-frontier-check.tsv  Compares these scores with an earlier version that used 4 judges and 30 trait pairs. Not used in any reported result."""
import csv, os, sys
import numpy as np
import vlib as V

OUT, LABEL = sys.argv[1], sys.argv[2]
T = os.path.join(OUT, "text"); I = os.path.join(OUT, "internal"); os.makedirs(T, exist_ok=True); os.makedirs(I, exist_ok=True)
st = V.Status(OUT, "s5")
FLIP = "WORKDIR/village-5pairs-reps-1207/flip-test/flip-test-rerun-1739.out"
F0 = "WORKDIR/village-scout-v9-1207/village-datascout-analysis/results/prep/F0.npz"


def tsv(p):
    return list(csv.DictReader(open(p), delimiter="\t")) if os.path.exists(p) else []


nums = []          # key, all, nohaiku, source


def put(key, fn, src):
    a, b = fn("all"), fn("nohaiku")
    nums.append((key, a, b, src))


cnt = {(r["scope"], r["what"]): r["value"] for r in tsv(os.path.join(OUT, "s1", "counts.tsv"))}
for k in ("logs", "room_days", "agents", "judges_with_any_ok"):
    nums.append((k, cnt.get(("all", k), ""), "", "s1/counts.tsv"))
for inst in ("cattell", "ipip"):
    for k in ("main_jobs", "main_jobs_ok", "retest_jobs_ok", "jobs_from_redraw", "self_jobs_ok", "ct_share_main_nonself"):
        nums.append((f"{inst}_{k}", cnt.get((inst, k), ""), "", "s1/counts.tsv"))
put("nfactors", lambda js: "; ".join(f"{r['criterion']} {r['k']}" for r in tsv(os.path.join(OUT, f"s2_{js}", "nfactors.tsv"))),
    "s2_*/nfactors.tsv")
for K in (4, 5):
    put(f"k{K}_variance_by_factor", lambda js: ", ".join(
        f"{r['factor']} {100 * float(r['share_of_item_variance']):.0f}%" for r in tsv(os.path.join(OUT, f"s2_{js}", "variance.tsv"))
        if r["item_set"] == "all36" and r["k"] == str(K) and r["method"] == "main"), "s2_*/variance.tsv")

    def top(js, K=K):
        rows = tsv(os.path.join(OUT, f"s2_{js}", f"loadings_k{K}_all36_main.tsv"))
        if not rows: return ""
        out = []
        for j in range(K):
            f = f"F{j + 1}"; o = sorted(rows, key=lambda r: -abs(float(r[f])))[:3]
            out.append(f"{f}: " + ", ".join(f"{(r['right_pole_7'] if float(r[f]) > 0 else r['left_pole_1'])} {abs(float(r[f])):.2f}" for r in o))
        return " | ".join(out)
    put(f"k{K}_top3_items_per_factor (pole the factor points to)", top, f"s2_*/loadings_k{K}_all36_main.tsv")

    def m1961(js, K=K):
        return "; ".join(f"{r['factor_1961']}->{r['best_ours'] or '-'} {float(r['abs_phi']):.2f}{'' if r['fair_ge_085'] == '1' else ' (<.85)'}"
                         for r in tsv(os.path.join(OUT, f"s2_{js}", "congruence_1961.tsv"))
                         if r["item_set"] == "all36" and r["k"] == str(K) and r["method"] == "main" and r["abs_phi"])
    put(f"k{K}_1961_match_oblimin", m1961, "s2_*/congruence_1961.tsv")

    def m1961v(js, K=K):
        return "; ".join(f"{r['factor_1961']}->{r['best_ours'] or '-'} {float(r['abs_phi']):.2f}"
                         for r in tsv(os.path.join(OUT, f"s2_{js}", "congruence_1961.tsv"))
                         if r["item_set"] == "all36" and r["k"] == str(K) and r["method"] == "vmx" and r["abs_phi"])
    put(f"k{K}_1961_match_varimax_replication_arm", m1961v, "s2_*/congruence_1961.tsv")
put("cfa_1961_key_all36", lambda js: "; ".join(f"{k} {float(r[k]):.3f}" for r in tsv(os.path.join(OUT, f"s2_{js}", "cfa_1961_key.tsv"))
                                              if r["item_set"] == "all36" for k in ("cfi", "rmsea", "srmr")), "s2_*/cfa_1961_key.tsv")
put("items_ct_over_50pct", lambda js: next((r["items_dropped"] or "none" for r in tsv(os.path.join(OUT, f"s2_{js}", "item_sets.tsv"))
                                            if r["set"] == "ctdrop"), ""), "s2_*/item_sets.tsv")
for c in ("key", "fac5"):
    put(f"five_pairs_{c}", lambda js, c=c: "; ".join(
        f"{r['cattell']}~{r['ipip']} r {float(r['r_between']):+.2f} [{r['lo'] and float(r['lo']):+.2f}, {r['hi'] and float(r['hi']):+.2f}]"
        f"{' MTMM ok' if r['beats_all_unexpected_mtmm'] == '1' else ''}"
        for r in tsv(os.path.join(OUT, f"s3_{js}", f"five_pairs_{c}.tsv")) if r["lo"]), f"s3_*/five_pairs_{c}.tsv")
    put(f"dec5_rule_matches_{c}", lambda js, c=c: "; ".join(
        f"{r['cattell']}->{r['best_ipip']} {float(r['r_between']):+.2f}" for r in tsv(os.path.join(OUT, f"s3_{js}", f"match_{c}.tsv"))
        if r["dec5_rule_match"] == "1") or "none", f"s3_*/match_{c}.tsv")
put("own_lab_boost_1to7", lambda js: next((f"{float(r['boost_1to7']):+.3f} [{r['lo_roomday_boot'] and float(r['lo_roomday_boot']):+.3f}, "
                                           f"{r['hi_roomday_boot'] and float(r['hi_roomday_boot']):+.3f}]"
                                           for r in tsv(os.path.join(OUT, f"s3_{js}", "own_lab.tsv")) if r["judge_lab"] == "all labs"
                                           and r["boost_1to7"]), ""), "s3_*/own_lab.tsv")
put("retest_r_median_cattell_ipip", lambda js: " / ".join(
    f"{np.median([float(r['r']) for r in tsv(os.path.join(OUT, f's3_{js}', 'retest.tsv')) if r['instrument'] == i and r['r']]):.2f}"
    if any(r["instrument"] == i and r["r"] for r in tsv(os.path.join(OUT, f"s3_{js}", "retest.tsv"))) else "-" for i in ("cattell", "ipip")),
    "s3_*/retest.tsv")
NA = "NOT COMPUTED (see status/)"
nums = [(k, a if a not in ("", None) else NA, b if (b not in ("", None) or src.startswith("s1/")) else NA, src)
        for k, a, b, src in nums]
V.write_tsv(os.path.join(T, "numbers.tsv"), ["key", "with_haiku", "without_haiku", "source"], nums)

# ---------------------------------------------------------------- facts (bullets, never prose; human rewrites)
n = dict((k, a) for k, a, b, s in nums)
nn = dict((k, b) for k, a, b, s in nums)
facts = [f"DATA VERSION: {LABEL}. Drafted from text/numbers.tsv by s5_text.py; every bullet is a fact to check, not page text.",
         f"- {n['logs']} logs ({n['room_days']} room-days, the effective n for intervals), {n['agents']} agents, "
         f"{n['judges_with_any_ok']} peer judges; Cattell-36 and IPIP-50.",
         f"- How many traits: {n['nfactors']}.",
         f"- k=4 variance: {n['k4_variance_by_factor']}. k=5: {n['k5_variance_by_factor']}.",
         f"- k=4 top items: {n['k4_top3_items_per_factor (pole the factor points to)']}",
         f"- k=5 top items: {n['k5_top3_items_per_factor (pole the factor points to)']}",
         f"- 1961 match (oblimin, Tucker phi on p01-p30): k=4 {n['k4_1961_match_oblimin']}; k=5 {n['k5_1961_match_oblimin']}.",
         f"- 1961 replication arm (varimax): k=5 {n['k5_1961_match_varimax_replication_arm']}.",
         f"- 1961 key as a confirmatory model (all 36): {n['cfa_1961_key_all36']}.",
         f"- Items can't-tell on more than half of answers: {n['items_ct_over_50pct']}.",
         f"- Five expected Cattell~IPIP pairs (1961 key scales): {n['five_pairs_key']}.",
         f"- Dec 5 rule matches (1961 key scales): {n['dec5_rule_matches_key']}.",
         f"- Own-lab boost (1-7 points): {n['own_lab_boost_1to7']}.",
         f"- Retest median r, Cattell / IPIP: {n['retest_r_median_cattell_ipip']}.",
         "WITHOUT HAIKU 4.5 (Q13: report both):",
         f"- k=5 1961 match: {nn['k5_1961_match_oblimin']}; five pairs: {nn['five_pairs_key']}."]
open(os.path.join(T, "facts.txt"), "w").write("\n".join(facts) + "\n")

# ---------------------------------------------------------------- methods notes (write-up commitments)
flip = open(FLIP).read().split("=== 3 PILOT")[0].strip() if os.path.exists(FLIP) else "(flip test file missing)"
notes = [
    f"METHODS NOTES (write-up commitments fixed before data, ANALYSIS-PLAN-1207.txt lines ~83-102). DATA VERSION: {LABEL}.",
    "Q15: Our judges rate each scale 1-7; the 1961 cadets instead nominated the top and bottom third of their group per scale.",
    "Q16: Scale direction follows Tupes & Christal: 1 = their first pole, 7 = their second (as in every past run); "
    "the flip test below checks judges for position effects.",
    "Q33: Sonnet 4.5 is not a judge (no clean provider route), so there are 14 judges.",
    f"Q34: Own-lab ratings stay in the mean. Own-lab boost (with Haiku): {n['own_lab_boost_1to7']} points on 1-7.",
    "Q14: GPT-5.4, GPT-5.2 and DeepSeek-V3.2 stay unflagged; each judge's position lean (flip test, 30-pair refire, "
    "unflipped minus flipped mean, 95% CI):",
    flip,
    "Q13: Haiku 4.5 is flagged (follows position, +1.46 in the flip test); every result above is also reported without it.",
    "Q35: Self-ratings are left out of every mean and reported apart (s3_*/self.tsv, fig-self).",
    "Q10/Q37/Q39: can't tell = missing; a log-item score is the mean of the judges who answered; a cell where every "
    "judge said can't tell takes the item's mean; the factor analysis is also run without items can't-tell on >50%.",
    f"Q29: intervals resample whole room-days ({n['room_days']} room-days), not logs.",
    "Q12 caveat: the retest re-asks the same log in a new shuffle minutes later; it is not "
    "an identical repeat.",
]
open(os.path.join(T, "methods-notes.txt"), "w").write("\n".join(notes) + "\n")

# ---------------------------------------------------------------- Compares these scores with an earlier version that used 4 judges and 30 trait pairs. Not used in any reported result.
A = np.load(os.path.join(OUT, "s1", "arrays.npz"), allow_pickle=True)
rows = []
if os.path.exists(F0):
    z = np.load(F0, allow_pickle=True); old = {str(c): i for i, c in enumerate(z["cells"])}
    cells = [str(c) for c in A["cells"]]; both = [c for c in cells if c in old]
    if len(both) >= 3:
        Xn = A["Xc_all"][[cells.index(c) for c in both]][:, :30]; Xo = z["F0"][[old[c] for c in both]]
        for k in range(30):
            ok = np.isfinite(Xn[:, k]) & np.isfinite(Xo[:, k])
            r = np.corrcoef(Xn[ok, k], Xo[ok, k])[0, 1] if ok.sum() > 2 and Xn[ok, k].std() > 0 and Xo[ok, k].std() > 0 else np.nan
            rows.append((V.PID[k], len(both), r, float(np.nanmean(Xn[:, k]) - np.nanmean(Xo[:, k]))))
with open(os.path.join(I, "q2-frontier-check.tsv"), "w") as fh:
    fh.write("# Compares these scores with an earlier version that used 4 judges and 30 trait pairs. Not used in any reported result.\n")
    fh.write("item\tshared_logs\tr_new_vs_old\tmean_new_minus_old\n")
    for r in rows: fh.write("\t".join(V.fmt(x) for x in r) + "\n")
st.add("text/numbers.tsv", "OK" if nums else "FAILED")
st.add("text/facts.txt", "DRAFT", "bullets only; page text is written by the author")
st.add("text/methods-notes.txt", "DRAFT")
st.add("internal/q2-frontier-check.tsv", "OK" if rows else "SKIPPED_NO_DATA", "not used in any reported result")
st.save()
print("s5 done")
