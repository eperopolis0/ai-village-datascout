#!/usr/bin/env python3
"""STEP 4: figures, redrawn from s2/s3 tables only. Style: white ground, no legend, no subtitle, one title line
"Village <instrument>: <question>?", lab colors from seat_lab, factors ordered by % variance, shaded tables
keep a white cell with colored text when not significant, italics when a loading's interval includes 0.
  python3 s4_figs.py OUT_DIR JUDGES
Factor NAMES are not chosen here (the author names them): columns read "F1 (24%)". The agent map fills a cell when its
interval excludes 0; the plan left open which interval, so MAP_CI=boot (default) or MAP_CI=ar1.
These are DRAFTS until someone looks at each PNG at full size and at 400 px (figures pre-ship check)."""
import csv, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
import vlib as V

OUT, JS = sys.argv[1], sys.argv[2]
MAP_CI = os.environ.get("MAP_CI", "boot")
S2, S3 = os.path.join(OUT, f"s2_{JS}"), os.path.join(OUT, f"s3_{JS}")
D = os.path.join(OUT, f"figs_{JS}"); os.makedirs(D, exist_ok=True)
st = V.Status(OUT, f"s4_{JS}")
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False, "figure.facecolor": "white",
                     "axes.facecolor": "white", "savefig.facecolor": "white"})
POS, NEG, INK = "#2C6FB7", "#C2492B", "#000000"
POLE_LO = "#9A3B3B"     # the red of the second pole term on the 12-07 page (allfresh/fig_table_k.py OPP_TXT)
SFX = "" if JS == "all" else "-nohaiku"
TJ = "" if JS == "all" else " (without Haiku 4.5)"


def tsv(p):
    return list(csv.DictReader(open(p), delimiter="\t")) if os.path.exists(p) else []


def mix(c, w):          # w = share of white
    r, g, b = to_rgb(c); return (r + (1 - r) * w, g + (1 - g) * w, b + (1 - b) * w)


def fill_for(v, vmax=0.9):
    a = min(abs(v) / vmax, 1.0); return mix(POS if v >= 0 else NEG, 1 - (0.15 + 0.6 * a))


def save(fig, name):
    p = os.path.join(D, name); fig.savefig(p, dpi=150, bbox_inches="tight"); plt.close(fig)
    from PIL import Image
    im = Image.open(p); im.resize((400, round(im.height * 400 / im.width)), Image.LANCZOS).save(p.replace(".png", "-400px.png"))
    return p


def head(K, f, vp):
    """column header: 'F1 (24%)', or 'Name (24%)' once the chosen names are in OUT/names-k<K>.txt (one per line, F order).
    The without-Haiku fit numbers its factors in its own order (12-08: its F2/F3 = the all-judge F3/F2), so it reads
    OUT/names-k<K>-nohaiku.txt first when that file exists."""
    p = os.path.join(OUT, f"names-k{K}{SFX}.txt")
    if not os.path.exists(p): p = os.path.join(OUT, f"names-k{K}.txt")
    names = [l.strip() for l in open(p) if l.strip()] if os.path.exists(p) else []
    j = int(f[1:]) - 1
    # a name goes on its own line above the % (12-08: one-line "Steadiness (24%)" overran the next column)
    return f"{names[j]}\n({vp.get(f, float('nan')):.0f}%)" if j < len(names) else f"{f} ({vp.get(f, float('nan')):.0f}%)"


def var_pct(K):
    return {r["factor"]: 100 * float(r["share_of_item_variance"]) for r in tsv(os.path.join(S2, "variance.tsv"))
            if r["item_set"] == "all36" and r["k"] == str(K) and r["method"] == "main"}


# ---------------------------------------------------------------- loadings table
for K in (4, 5):
    rows = tsv(os.path.join(S2, f"loadings_k{K}_all36_main.tsv"))
    if not rows: st.add(f"fig-loadings-k{K}{SFX}.png", "SKIPPED_NO_DATA", "no s2 loadings"); continue
    vp = var_pct(K); F = [f"F{j + 1}" for j in range(K)]
    L = np.array([[float(r[f]) for f in F] for r in rows])
    has0 = np.array([[r[f"{f}_ci_has0"] == "1" for f in F] for r in rows])
    noci = all(r[f"{F[0]}_ci_has0"] == "" for r in rows)
    prim = np.abs(L).argmax(1); order = sorted(range(len(rows)), key=lambda i: (prim[i], -abs(L[i, prim[i]])))
    # item labels as on the 12-07 page (allfresh/fig_table_k.py): "high pole (vs. low pole)", the high pole bold ink, the
    # "(vs. ...)" part in red, so blue = the first term and red = the second. Each row is turned so its main loading is
    # positive (a positive loading means the right pole, 7; a turned row shows the left pole first).
    flip = L[np.arange(len(rows)), prim] < 0
    L = np.where(flip[:, None], -L, L)
    h = 0.24 * len(rows) + 0.9
    fig, ax = plt.subplots(figsize=(3.2 + 0.85 * K, h)); ax.set_xlim(0, K); ax.set_ylim(len(rows), -0.9); ax.axis("off")
    for j, f in enumerate(F):
        ax.text(j + 0.5, -0.1, head(K, f, vp), ha="center", va="bottom", fontweight="bold", linespacing=1.1)
    for y, i in enumerate(order):
        r = rows[i]
        hi_, lo_ = (r["left_pole_1"], r["right_pole_7"]) if flip[i] else (r["right_pole_7"], r["left_pole_1"])
        vs = ax.text(-0.08, y + 0.5, f"(vs. {lo_})", ha="right", va="center", fontsize=9.5, color=POLE_LO)
        ax.annotate(hi_, xy=(0, 0.5), xycoords=vs, xytext=(-2.6, 0), textcoords="offset points", ha="right", va="center",
                    fontsize=9.5, fontweight="bold", color=INK)
        for j in range(K):
            v = L[i, j]; big = abs(v) >= 0.30
            if big: ax.add_patch(plt.Rectangle((j + 0.03, y + 0.06), 0.94, 0.88, color=fill_for(v), lw=0))
            ax.text(j + 0.5, y + 0.5, f"{(0.0 if abs(v) < 0.005 else v):.2f}", ha="center", va="center",
                    fontsize=9.5, color=INK, style="italic" if (not noci and has0[i, j]) else "normal")
    ax.set_title(f"Village Cattell-36: Which ratings go together{TJ}?", loc="left", fontsize=13, x=-0.9, pad=18)
    save(fig, f"fig-loadings-k{K}{SFX}.png")
    st.add(f"fig-loadings-k{K}{SFX}.png", "DRAFT", "factor names MANUAL; italics need bootstrap CIs" + (" (none: no CI)" if noci else ""))

# ---------------------------------------------------------------- agent map
for K in (4, 5):
    rows = tsv(os.path.join(S2, f"agentmap_k{K}_all36_main.tsv"))
    if not rows: st.add(f"fig-agentmap-k{K}{SFX}.png", "SKIPPED_NO_DATA"); continue
    vp = var_pct(K); F = [f"F{j + 1}" for j in range(K)]
    lab_of = {}
    A = np.load(os.path.join(OUT, "s1", "arrays.npz"), allow_pickle=True)
    for a, l in zip(A["agent_of"], A["agent_lab"]): lab_of[a] = V.AGENT_LAB_KEY.get(str(l), str(l).lower())
    # newest/biggest first inside a lab: reverse alphabetical is a fair proxy for version numbers
    rows = sorted(rows, key=lambda r: (V.LAB_ORDER.index(lab_of[r["agent"]]) if lab_of.get(r["agent"]) in V.LAB_ORDER else 99,
                                       [-ord(c) for c in r["agent"]]))
    vals = [[float(r[f]) if r[f] else np.nan for f in F] for r in rows]
    vmax = np.nanmax(np.abs(vals)) or 1
    fig, ax = plt.subplots(figsize=(3.4 + 0.9 * K, 0.3 * len(rows) + 1.0)); ax.set_xlim(0, K); ax.axis("off")
    y = 0; prev = None; ys = []
    for r in rows:
        if prev is not None and lab_of[r["agent"]] != prev: y += 0.4
        ys.append(y); prev = lab_of[r["agent"]]; y += 1
    ax.set_ylim(y, -0.9)
    for j, f in enumerate(F):
        ax.text(j + 0.5, -0.1, head(K, f, vp), ha="center", va="bottom", fontweight="bold", linespacing=1.1)
    for r, yy in zip(rows, ys):
        lab = lab_of[r["agent"]]
        ax.text(-0.32, yy + 0.5, f"{r['agent']}", ha="right", va="center", color=V.LAB_TEXT.get(lab, INK), fontsize=10)
        ax.text(-0.06, yy + 0.5, f"n={r['n_logs']}", ha="right", va="center", fontsize=8.5, color=INK)
        for j, f in enumerate(F):
            if not r[f]: continue
            v = float(r[f]); ex = r.get(f"{f}_{MAP_CI}_excl0") == "1"
            col = fill_for(v, vmax)
            if ex:
                ax.add_patch(plt.Rectangle((j + 0.03, yy + 0.06), 0.94, 0.88, color=col, lw=0))
                tc = INK
            else:
                tc = mix(POS if v >= 0 else NEG, 0.0)
            ax.text(j + 0.5, yy + 0.5, f"{v:+.2f}", ha="center", va="center", fontsize=9.5, color=tc)
    ax.set_title(f"Village Cattell-36: Where does each agent sit{TJ}?", loc="left", fontsize=13, x=-1.0, pad=18)
    save(fig, f"fig-agentmap-k{K}{SFX}.png")
    st.add(f"fig-agentmap-k{K}{SFX}.png", "DRAFT", f"cells filled when the {MAP_CI} 95% interval excludes 0 (plan item 5 OPEN: boot vs ar1)")

# ---------------------------------------------------------------- 1961 congruence
cong = tsv(os.path.join(S2, "congruence_1961.tsv"))
for K in (4, 5):
    rs = [r for r in cong if r["item_set"] == "all36" and r["k"] == str(K) and r["method"] == "main"]
    if not rs: st.add(f"fig-1961-k{K}{SFX}.png", "SKIPPED_NO_DATA"); continue
    vp = var_pct(K); F = [f"F{j + 1}" for j in range(K)]
    fig, ax = plt.subplots(figsize=(3.0 + 0.85 * K, 2.6)); ax.set_xlim(0, K); ax.set_ylim(5, -0.9); ax.axis("off")
    for j, f in enumerate(F):
        ax.text(j + 0.5, -0.1, head(K, f, vp), ha="center", va="bottom", fontweight="bold", linespacing=1.1)
    for i, r in enumerate(rs):
        ax.text(-0.08, i + 0.5, r["factor_1961"], ha="right", va="center")
        for j, f in enumerate(F):
            v = float(r[f"phi_{f}"]); fair = abs(v) >= 0.85
            if fair: ax.add_patch(plt.Rectangle((j + 0.03, i + 0.06), 0.94, 0.88, color=fill_for(v, 1.0), lw=0))
            ax.text(j + 0.5, i + 0.5, f"{v:+.2f}", ha="center", va="center", fontweight="bold" if r["best_ours"] == f else "normal",
                    color=INK if fair else mix(POS if v >= 0 else NEG, 0.0))
    ax.set_title(f"Village Cattell-36: Do our traits match 1961{TJ}?", loc="left", fontsize=13, x=-0.55, pad=18)
    save(fig, f"fig-1961-k{K}{SFX}.png")
    st.add(f"fig-1961-k{K}{SFX}.png", "DRAFT", "Tucker phi on p01-p30 only; filled = phi >= .85 (Q43); bold = one-to-one match")


# ---------------------------------------------------------------- per-judge dot figures
def judge_dots(rows, key, lo, hi, marks, xlabel, xlim, ref, reflabel, title, name, note=""):
    seats = [s for s in V.SEATS if any(r["seat"] == s for r in rows)]
    if not seats: st.add(name, "SKIPPED_NO_DATA", note); return
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(seats) + 1.3))
    y = 0; ys = {}; prev = None
    for s in seats:
        if prev and V.SEAT_LAB[s] != prev: y += 0.5
        ys[s] = y; prev = V.SEAT_LAB[s]; y += 1
    for mi, (mk, lab, dy) in enumerate(marks):
        for r in rows:
            if r["seat"] not in ys or (mk and r.get("instrument") != mk) or not r[key]: continue
            c = V.LAB_TEXT[V.SEAT_LAB[r["seat"]]]; yy = ys[r["seat"]] + dy
            x = float(r[key]); l_, h_ = (float(r[lo]) if r[lo] else np.nan), (float(r[hi]) if r[hi] else np.nan)
            ax.plot([l_, h_], [yy, yy], color=c, lw=1.2, solid_capstyle="butt")
            ax.plot(x, yy, "o" if mi == 0 else "s", color=c, ms=6, mfc=c if mi == 0 else "white")
            if r["seat"] == seats[0] and lab:
                ax.annotate(lab, (x, yy), xytext=(9, 0), textcoords="offset points", ha="left", va="center", fontsize=9)
    ax.set_yticks([ys[s] for s in seats]); ax.set_yticklabels([V.SEAT_LABEL[s] for s in seats])
    for t, s in zip(ax.get_yticklabels(), seats): t.set_color(V.LAB_TEXT[V.SEAT_LAB[s]])
    ax.set_ylim(y - 0.5, -0.8); ax.set_xlim(*xlim); ax.set_xlabel(xlabel)
    if ref is not None:
        ax.axvline(ref, color="#BBBBBB", lw=0.8, zorder=0)
        ax.text(ref, y - 0.6, reflabel, ha="center", va="bottom", fontsize=9)
    ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    ax.set_title(title, loc="left", fontsize=13)
    save(fig, name); st.add(name, "DRAFT", note)


ct = tsv(os.path.join(S3, "ct_rate_judge.tsv"))
for r in ct:
    for k in ("share", "lo", "hi"): r[k] = str(100 * float(r[k])) if r[k] else ""
judge_dots(ct, "share", "lo", "hi", [("cattell", "Cattell", -0.12), ("ipip", "IPIP", 0.12)], "Says can't tell (%)",
           (0, 100), None, "", f"Village ratings: How often does each judge say can't tell{TJ}?", f"fig-ct-judge{SFX}.png",
           "Wilson 95% CI; self-ratings left out")
rt = tsv(os.path.join(S3, "retest.tsv"))
judge_dots(rt, "r", "lo", "hi", [("cattell", "Cattell", -0.12), ("ipip", "IPIP", 0.12)], "Agrees with own re-rating (r)",
           (-0.2, 1), 0, "no agreement", f"Village retest: Do judges agree with themselves{TJ}?", f"fig-retest{SFX}.png",
           "r over item pairs, bootstrap over logs (1,000)")
sf = tsv(os.path.join(S3, "self.tsv"))
judge_dots(sf, "self_minus_others_1to7", "lo", "hi", [(None, "", 0)], "Rates itself higher (1-7 points)",
           (-1.5, 2.5), 0, "same as other judges", f"Village Cattell-36: Do judges rate themselves differently{TJ}?",
           f"fig-self{SFX}.png", "self minus the other judges, mean over items; bootstrap over self logs")

# ---------------------------------------------------------------- five pre-registered pairs
fp = tsv(os.path.join(S3, "five_pairs_key.tsv"))
if fp:
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for i, r in enumerate(fp):
        x = float(r["r_between"]); lo = float(r["lo"]) if r["lo"] else np.nan; hi = float(r["hi"]) if r["hi"] else np.nan
        c = INK if r["ci_excludes_0"] == "1" else mix(INK, 0.68)
        ax.plot([lo, hi], [i, i], color=c, lw=1.4); ax.plot(x, i, "o", color=c, ms=7)
    ax.set_yticks(range(len(fp))); ax.set_yticklabels([f"{r['cattell']} ~ {r['ipip']}" for r in fp])
    ax.set_xlim(-1, 1); ax.set_ylim(len(fp) - 0.4, -0.6); ax.axvline(0, color="#BBBBBB", lw=0.8, zorder=0)
    ax.text(0, len(fp) - 0.45, "no relation", ha="center", va="bottom", fontsize=9)
    ax.set_xlabel("Agents' Cattell vs IPIP score (r)"); ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    ax.set_title(f"Village Cattell-36 vs IPIP-50: Do the expected traits line up{TJ}?", loc="left", fontsize=13)
    save(fig, f"fig-five-pairs{SFX}.png")
    st.add(f"fig-five-pairs{SFX}.png", "DRAFT", "1961 key scales (unit weights), judge halves crossed, room-day bootstrap 95% CI")
else:
    st.add(f"fig-five-pairs{SFX}.png", "SKIPPED_NO_DATA", "no five_pairs_key.tsv (thin data)")

# ---------------------------------------------------------------- scale use (pilot F1/F3 shape, as share heat rows)
A = np.load(os.path.join(OUT, "s1", "arrays.npz"), allow_pickle=True)
jm = np.array([JS == "all" or s != V.HAIKU for s in V.SEATS])
for inst, M, H, items, top in (("cattell", A["Mc"], A["Hc"], V.PID, 7), ("ipip", A["Mi"], A["Hi"], V.IID, 5)):
    use = H & ~A["selfm"] & jm[None, :]
    if not use.any(): st.add(f"fig-scale-use-{inst}{SFX}.png", "SKIPPED_NO_DATA"); continue
    V_ = M[use]                                           # answers x items
    share = np.array([[np.isnan(V_[:, k]).mean()] + [(V_[:, k] == v).mean() for v in range(1, top + 1)] for k in range(len(items))])
    mean = np.nanmean(V_, 0); order = np.argsort(mean)
    lab = ([f"{V.POLES[p][0]} / {V.POLES[p][1]}" for p in items] if inst == "cattell"
           else [" ".join(V.IP_TEXT[i].rstrip(".").split()[:6]) for i in items])
    fig, ax = plt.subplots(figsize=(7.5, 0.22 * len(items) + 1.0)); ax.axis("off")
    ax.set_xlim(-0.2, top + 1); ax.set_ylim(len(items), -1)
    for x, t in enumerate(["can't tell"] + [str(v) for v in range(1, top + 1)]):
        ax.text(x + 0.5 + (0 if x == 0 else 0.2), -0.45, t, ha="center", va="center", fontsize=9)
    vm = share[:, 1:].max()
    for y, k in enumerate(order):
        ax.text(-0.25, y + 0.5, lab[k], ha="right", va="center", fontsize=8.5)
        for x in range(top + 1):
            v = share[k, x]; xx = x + (0 if x == 0 else 0.2)
            ax.add_patch(plt.Rectangle((xx, y + 0.05), 1, 0.9, color=mix(POS if x else NEG, 1 - min(v / (vm or 1), 1) * 0.85), lw=0))
    ax.set_title(f"Village {'Cattell-36' if inst == 'cattell' else 'IPIP-50'}: How do judges use each scale{TJ}?",
                 loc="left", fontsize=13, x=-0.6)
    save(fig, f"fig-scale-use-{inst}{SFX}.png")
    st.add(f"fig-scale-use-{inst}{SFX}.png", "DRAFT", f"{int(use.sum())} judge x log records; darker = larger share; rows by mean")

# ---------------------------------------------------------------- how many traits
ev = tsv(os.path.join(S2, "eigen.tsv"))
if ev:
    k = np.arange(1, min(15, len(ev)) + 1); e = np.array([float(r["eigenvalue"]) for r in ev])[:len(k)]
    t = np.array([float(r["pa_threshold_pca"]) for r in ev])[:len(k)]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(k, e, "o-", color=INK, ms=5, lw=1); ax.plot(k, t, "-", color=mix(INK, 0.55), lw=1)
    ax.text(k[-1], t[-1], " chance", va="center", fontsize=9, color=INK)
    ax.text(k[0], e[0], "  ours", va="center", fontsize=9, color=INK)
    ax.set_xticks(k); ax.set_xlabel("Trait number"); ax.set_ylabel("Variance carried (eigenvalue)")
    ax.set_title(f"Village Cattell-36: How many traits stand above chance{TJ}?", loc="left", fontsize=13)
    save(fig, f"fig-scree{SFX}.png"); st.add(f"fig-scree{SFX}.png", "DRAFT", "parallel analysis (PCA) 95th percentile line")
else:
    st.add(f"fig-scree{SFX}.png", "SKIPPED_NO_DATA")
st.save()
print(f"s4 {JS} done")
