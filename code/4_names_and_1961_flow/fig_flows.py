#!/usr/bin/env python3
"""Village-36 flows, step 2: two flow figures in the 12-07 flow grammar (fig_flow_1961_ocean.py / fig_flow_k.py),
drawn only from this folder's TSVs (flows_numbers.py). $0.
  fig-flow-1961-to-ours.png   1961 five (Tupes & Christal printed mean loadings, items p01-p30) -> our four.
                              Link = Tucker congruence (congruence_1961_ours.tsv).
  fig-flow-ipip-to-ours.png   IPIP-50 Big Five -> our four. Link = r between agents (agent means, 21 agents;
                              r_ipip_ours.tsv, level = between).
Grammar kept: sources left, our four right in % order (variance.tsv), a line for every |value| >= .30, width = |value|
(13 pt per unit, both figures), value on the line, names on the marks, no legend, white ground, one title line.
Changed 12-08: positive = blue solid, negative = red dashed (dash kept so sign survives grayscale);
a line whose 95% interval crosses 0 is mixed 68% toward white; left names in ink. Left order = fewest crossings.
Writes PNG + -400px.png and prints every text on the canvas."""
import csv, itertools, os, colorsys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import to_rgb, to_hex
from PIL import Image
from names import TRAIT_NAME, IPIP_SHOW

for _f in ("Lato-Regular", "Lato-Bold"):
    font_manager.fontManager.addfont("/usr/share/fonts/truetype/lato/%s.ttf" % _f)
HERE = os.path.dirname(os.path.abspath(__file__))
RUN = "WORKDIR/village-then-1208/runs/main-20261208T203627Z"
TR = ["F1", "F2", "F3", "F4"]
rd = lambda p: list(csv.DictReader(open(p), delimiter="\t"))

VAR = {r["factor"]: float(r["share_of_item_variance"]) for r in rd(os.path.join(RUN, "s2_all", "variance.tsv"))
       if r["item_set"] == "all36" and r["k"] == "4" and r["method"] == "main"}
RORD = sorted(TR, key=lambda f: -VAR[f])
assert RORD == TR, RORD

POS, NEG, INK, WHITE = "#2C6FB7", "#C2492B", "#000000", "#FFFFFF"   # s4_figs.py POS / NEG
fade = lambda c: to_hex(0.32 * np.array(to_rgb(c)) + 0.68)


def text_color(c, target=4.5):
    lum = lambda rgb: sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                          for w, v in zip((.2126, .7152, .0722), rgb))
    h, l, s_ = colorsys.rgb_to_hls(*to_rgb(c))
    while 1.05 / (lum(colorsys.hls_to_rgb(h, l, s_)) + .05) < target and l > .05:
        l -= .01
    return to_hex(colorsys.hls_to_rgb(h, l, s_))


plt.rcParams.update({"font.family": "Lato", "text.color": INK})
DPI, H = 120, 6.4
LFS, RFS, WFS, NFS = 19, 21, 18, 16
THR, LW, PT = 0.30, 13.0, 1 / 72
TOP, BOT = 5.05, 0.55
LEFTS = ["Surgency", "Agreeableness", "Dependability", "Emotional Stability", "Culture",
         "Extraversion", "Conscientiousness", "Openness"]
_f = plt.figure(dpi=DPI); _r = _f.canvas.get_renderer()
tw = lambda s, fs, bold=False: _f.text(0, 0, s, fontsize=fs, fontweight="bold" if bold else "normal"
                                       ).get_window_extent(renderer=_r).width / DPI
TITLES = ["Village Cattell-36: Where the 1961 five land in our four",
          "Village Cattell-36: Where the IPIP-50 five land in our four"]
LW_ = max(tw(s, LFS) for s in LEFTS); RW_ = max(tw(TRAIT_NAME[f], RFS, True) for f in TR)
TW_ = max(tw(s, 22) for s in TITLES)
plt.close(_f)
XL = 0.25 + LW_ + 0.12; XR = XL + 3.1; W = max(XR + 0.12 + RW_ + 0.25, 0.25 + TW_ + 0.3)   # both figures one width


def crossings(E, li, ri):
    ee = [(li[c], ri[o], abs(w)) for c, o, w, s in E]
    n = cw = 0
    for i in range(len(ee)):
        for j in range(i + 1, len(ee)):
            if (ee[i][0] - ee[j][0]) * (ee[i][1] - ee[j][1]) < 0:
                n += 1; cw += ee[i][2] * ee[j][2]
    return n, cw


def draw(LEFT, SHOW, vals, sig, title, ntext, out):
    """vals[left][trait] = value; sig[left][trait] = 95% interval excludes 0."""
    E = [(c, o, vals[c][o], sig[c][o]) for c in LEFT for o in TR if abs(vals[c][o]) >= THR]
    ri = {o: i for i, o in enumerate(RORD)}
    best = None
    for perm in itertools.permutations(LEFT):
        li = {c: i for i, c in enumerate(perm)}
        n_, cw = crossings(E, li, ri)
        # tie-break: each left name near its strongest trait's row
        pull = sum(abs(li[c] / 4 - ri[max(TR, key=lambda o: abs(vals[c][o]))] / 3) for c in LEFT)
        key = (n_, round(cw, 6), round(pull, 6), perm)
        if best is None or key < best: best = key
    LORD = list(best[3])
    yl = {c: TOP - i * (TOP - BOT) / 4 for i, c in enumerate(LORD)}
    yr = {o: TOP - i * (TOP - BOT) / 3 for i, o in enumerate(RORD)}

    def ports(node_edges, other_y):
        es_ = sorted(node_edges, key=lambda e: -other_y(e))
        widths = [abs(e[2]) * LW * PT for e in es_]
        y0 = sum(widths) / 2; o_ = {}
        for e, w in zip(es_, widths):
            o_[(e[0], e[1])] = y0 - w / 2; y0 -= w
        return o_

    pl, pr = {}, {}
    for c in LEFT: pl.update(ports([e for e in E if e[0] == c], lambda e: yr[e[1]]))
    for o in TR: pr.update(ports([e for e in E if e[1] == o], lambda e: yl[e[0]]))

    def curve(c, o, t):
        y0 = yl[c] + pl[(c, o)]; y1 = yr[o] + pr[(c, o)]
        s = t * t * (3 - 2 * t)
        return XL + t * (XR - XL), y0 + s * (y1 - y0)

    fig = plt.figure(figsize=(W, H), dpi=DPI, facecolor=WHITE)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    T = np.linspace(0, 1, 200)
    col = lambda w, s: (POS if w > 0 else NEG) if s else fade(POS if w > 0 else NEG)
    for c, o, w, s in sorted(E, key=lambda e: abs(e[2])):
        x, y = curve(c, o, T)
        ls = "-"
        if w < 0:
            Lpt = np.hypot(np.diff(x), np.diff(y)).sum() * 72
            dpt, gpt = 1.1 * abs(w) * LW, 0.7 * abs(w) * LW
            nper = max(1, round((Lpt - dpt) / (dpt + gpt)))
            k = Lpt / (nper * (dpt + gpt) + dpt)
            ls = (0, (1.1 * k, 0.7 * k))
        ax.plot(x, y, color=col(w, s), lw=abs(w) * LW, ls=ls, solid_capstyle="butt", dash_capstyle="butt",
                solid_joinstyle="round", zorder=2)
    BW, BH = 0.60, 0.34
    CAND = np.linspace(0.18, 0.82, 33)
    dense = {(c, o): np.c_[curve(c, o, T)] for c, o, w, s in E}
    placed = []
    for c, o, w, s in sorted(E, key=lambda e: -abs(e[2])):
        best_t, best_sc = None, -1e9
        for t in CAND:
            px, py = curve(c, o, t); sc = 1e9
            for qx, qy in placed: sc = min(sc, max(abs(px - qx) / BW, abs(py - qy) / BH))
            for kk, P in dense.items():
                if kk == (c, o): continue
                dd = np.min(np.maximum(np.abs(P[:, 0] - px) / (BW / 2), np.abs(P[:, 1] - py) / (BH / 2)))
                sc = min(sc, 1.0 + dd)
            sc -= 0.15 * abs(t - 0.5)
            if sc > best_sc: best_sc, best_t = sc, t
        px, py = curve(c, o, best_t); placed.append((px, py))
        lab = ("+" if w > 0 else "−") + ("%.2f" % abs(w))[1:]
        tc = text_color(POS if w > 0 else NEG)
        ax.text(px, py, lab, fontsize=WFS, ha="center", va="center", color=tc if s else text_color(fade(tc), 3.0),
                zorder=5, bbox=dict(boxstyle="round,pad=0.18", fc=WHITE, ec="none"))
    for c in LORD:
        ax.text(XL - 0.12, yl[c], SHOW.get(c, c), fontsize=LFS, ha="right", va="center", color=INK)
    for o in RORD:
        ax.text(XR + 0.12, yr[o], TRAIT_NAME[o], fontsize=RFS, ha="left", va="center", fontweight="bold", color=INK)
        ax.text(XR + 0.12, yr[o] - 0.36, "%.0f%%" % (100 * VAR[o]), fontsize=NFS, ha="left", va="center", color=INK)
    ax.text(0.25, H - 0.38, title, fontsize=22, ha="left", va="center")
    ax.text((XL + XR) / 2, 0.12, ntext, fontsize=NFS, ha="center", va="center")
    fig.canvas.draw()
    for t in ax.texts:
        bb = t.get_window_extent()
        assert bb.x0 >= 0 and bb.y0 >= 0 and bb.x1 <= fig.bbox.width and bb.y1 <= fig.bbox.height, t.get_text()
    p = os.path.join(HERE, out)
    fig.savefig(p, facecolor=WHITE, dpi=DPI); plt.close(fig)
    im = Image.open(p)
    im.resize((400, round(400 * im.height / im.width)), Image.LANCZOS).save(p.replace(".png", "-400px.png"))
    print("\n%s %s\n left order %s, crossings %d\n texts: %s" % (p, im.size, LORD, best[0], [t.get_text() for t in ax.texts]))
    print(" lines:", [(c, o, round(w, 2), "full" if s else "FADED") for c, o, w, s in E])


# ---------------------------------------------------------------- 1961: congruence
TC5 = ["Surgency", "Agreeableness", "Dependability", "Emotional Stability", "Culture"]
cg = rd(os.path.join(HERE, "congruence_1961_ours.tsv"))
v1 = {c: {r["trait"]: float(r["phi"]) for r in cg if r["factor_1961"] == c} for c in TC5}
s1 = {c: {r["trait"]: r["ci_excludes_0"] == "1" for r in cg if r["factor_1961"] == c} for c in TC5}
n1 = {r["n_items_p01_p30"] for r in cg}; assert n1 == {"30"}
draw(TC5, {}, v1, s1, "Village Cattell-36: Where the 1961 five land in our four", "n = 30 word pairs",
     "fig-flow-1961-to-ours.png")

# ---------------------------------------------------------------- IPIP: agent-level standardized betas (main)
FIVE = ["Extraversion", "Agreeableness", "Conscientiousness", "Emotional Stability", "Intellect/Imagination"]
bt = rd(os.path.join(HERE, "beta_ipip_ours.tsv"))
v2 = {c: {r["trait"]: float(r["beta_agent_level"]) for r in bt if r["ipip"] == c} for c in FIVE}
s2 = {c: {r["trait"]: r["ci_excludes_0"] == "1" for r in bt if r["ipip"] == c} for c in FIVE}
na = {r["n_agents"] for r in bt}; nl = {r["n_logs"] for r in bt}; assert len(na) == 1 and len(nl) == 1
NTXT = "n = %s agents (%s logs)" % (na.pop(), nl.pop())
draw(FIVE, IPIP_SHOW, v2, s2, TITLES[1], NTXT, "fig-flow-ipip-to-ours.png")

# ALTERNATE (not on the page): plain r between agents; 17 of 20 links clear .30 because the agent means of our
# four traits correlate .43-.65, so this one reads as a mat. Kept so the choice can be checked.
ri_ = [r for r in rd(os.path.join(HERE, "r_ipip_ours.tsv")) if r["level"] == "between"]
v3 = {c: {r["trait"]: float(r["r"]) for r in ri_ if r["left"] == c} for c in FIVE}
s3 = {c: {r["trait"]: r["ci_excludes_0"] == "1" for r in ri_ if r["left"] == c} for c in FIVE}
draw(FIVE, IPIP_SHOW, v3, s3, TITLES[1], NTXT, "alt-fig-flow-ipip-to-ours-r-between.png")
