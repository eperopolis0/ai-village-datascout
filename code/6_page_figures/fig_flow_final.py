"""Flow figures for the final data, in the doc's style (drawing code copied from
the earlier draft script fig_flow_k.py, unchanged: line width = |w| x 6 pt, dashed = negative,
|w| >= .30 drawn, construct colors fixed, right side biggest % first, no n on the canvas).
Numbers come from 4_names_and_1961_flow/flows_numbers.py (final data, k = 4):
  FIG = 1961: Tucker congruence, 1961 loadings vs our k = 4 loadings, word pairs p01-p30 (congruence_1961_ours.tsv)
  FIG = ipip: agent-level betas, each IPIP-50 scale regressed on our four (21 agents, 600 logs) (beta_ipip_ours.tsv)
Usage: FIG=1961|ipip python3 fig_flow_final.py"""
import csv, colorsys, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
for _f in ("Lato-Regular", "Lato-Bold"):
    font_manager.fontManager.addfont("/usr/share/fonts/truetype/lato/%s.ttf" % _f)
from matplotlib.colors import to_rgb, to_hex
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

FIG = os.environ["FIG"]
K = C.K
RKEY = C.NAMES
if FIG == "1961":
    rows = list(csv.DictReader(open(os.path.join(C.FLOWS, "congruence_1961_ours.tsv")), delimiter="\t"))
    LEFT, COLS, SHOW = C.ORDER1961, C.C1961, {}
    get = lambda r: (r["factor_1961"], r["trait"], float(r["phi"]))
    assert all(r["n_items_p01_p30"] == "30" for r in rows)
    TITLE, OUT = "OCEAN → WISE", "fig-flow-1961-final.png"
    # The modern Big Five name under each 1961 label, smaller and greyer;
    # "low Neuroticism", not "-Neuroticism" (a dash could read as a minus).
    # Agreeableness has the same name in both, so it gets no sub-line.
    SUB = {"Surgency": "(Extraversion)", "Dependability": "(Conscientiousness)",
           "Emotional Stability": "(low Neuroticism)", "Culture": "(Openness)"}
else:
    rows = list(csv.DictReader(open(os.path.join(C.FLOWS, "beta_ipip_ours.tsv")), delimiter="\t"))
    LEFT, COLS, SHOW = C.ORDERIPIP, C.CIPIP, C.IPIP_SHOW
    SUB = {}
    get = lambda r: (r["ipip"], r["trait"], float(r["beta_agent_level"]))
    assert all(r["n_agents"] == "21" and r["n_logs"] == "600" for r in rows)
    TITLE, OUT = "OCEAN → WISE", "fig-flow-ipip-final.png"
B = np.full((5, K), np.nan)
for r in rows:
    l, t, w = get(r)
    B[LEFT.index(l), C.FKEYS.index(t)] = w
assert not np.isnan(B).any()
print(FIG, "matrix (rows %s, cols %s)" % (LEFT, RKEY)); print(np.round(B, 2))

VAR = C.VAR
RORD = list(RKEY)                       # already biggest % first
THR = 0.30
ri = {o: i for i, o in enumerate(RORD)}


def text_color(c, target=4.5):
    lum = lambda rgb: sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                          for w, v in zip((.2126, .7152, .0722), rgb))
    h, l, s_ = colorsys.rgb_to_hls(*to_rgb(c))
    while 1.05 / (lum(colorsys.hls_to_rgb(h, l, s_)) + .05) < target and l > .05:
        l -= .01
    return to_hex(colorsys.hls_to_rgb(h, l, s_))


SPAN = float(os.environ.get("FLOW_SPAN", "1.25"))
INK, WHITE = "#000000", "#FFFFFF"
plt.rcParams.update({"font.family": "Lato", "text.color": INK})
DPI, H = 400, float(os.environ.get("FL_H", 2.0))
LFS, RFS, WFS = 8.3, 8.8, 7.5
PFS, TFS = 7.5, 7.8
SFS = 6.6   # the Big Five name under each 1961 label
_f = plt.figure(dpi=DPI); _r = _f.canvas.get_renderer()
tw = lambda s, fs, bold=False: _f.text(0, 0, s, fontsize=fs, fontweight="bold" if bold else "normal"
                                       ).get_window_extent(renderer=_r).width / DPI
# same canvas width for both flows (widest left label of either set), so they stack flush in the doc
LW_ = max(tw(s, LFS) for s in C.ORDER1961 + [C.IPIP_SHOW.get(x, x) for x in C.ORDERIPIP])
RW_ = max(tw(s, RFS, True) for s in RKEY)
plt.close(_f)
XL = 0.04 + LW_ + 0.06
XR = XL + SPAN
W = XR + 0.06 + RW_ + 0.04
TOP, BOT = H - float(os.environ.get("FL_TOPPAD", 0.48)), 0.28
LW, PT = 6.0, 1 / 72


def draw(LEFT, SHOW, B, title, out):
    LORD = LEFT
    COL = dict(COLS)
    TXT = {c: text_color(v) for c, v in COL.items()}
    E = [(LEFT[k], RKEY[j], B[k, j]) for k in range(5) for j in range(K) if abs(B[k, j]) >= THR]
    yl = {c: TOP - i * (TOP - BOT) / 4 for i, c in enumerate(LORD)}
    yr = {o: TOP - i * (TOP - BOT) / (K - 1) for i, o in enumerate(RORD)}

    def ports(node_edges, other_y):
        es_ = sorted(node_edges, key=lambda e: -other_y(e))
        widths = [abs(e[2]) * LW * PT for e in es_]
        y0 = sum(widths) / 2; o_ = {}
        for e, w in zip(es_, widths):
            o_[(e[0], e[1])] = y0 - w / 2; y0 -= w
        return o_

    pl, pr = {}, {}
    for c in LEFT: pl.update(ports([e for e in E if e[0] == c], lambda e: yr[e[1]]))
    for o in RKEY: pr.update(ports([e for e in E if e[1] == o], lambda e: yl[e[0]]))

    def curve(c, o, t):
        y0 = yl[c] + pl[(c, o)]; y1 = yr[o] + pr[(c, o)]
        s = t * t * (3 - 2 * t)
        return XL + t * (XR - XL), y0 + s * (y1 - y0)

    fig = plt.figure(figsize=(W, H), dpi=DPI, facecolor=WHITE)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    T = np.linspace(0, 1, 200)
    for c, o, w in sorted(E, key=lambda e: abs(e[2])):
        x, y = curve(c, o, T)
        ls = "-"
        if w < 0:
            Lpt = np.hypot(np.diff(x), np.diff(y)).sum() * 72
            dpt, gpt = 1.1 * abs(w) * LW, 0.7 * abs(w) * LW
            nper = max(1, round((Lpt - dpt) / (dpt + gpt)))
            k = Lpt / (nper * (dpt + gpt) + dpt)
            ls = (0, (1.1 * k, 0.7 * k))
        ax.plot(x, y, color=COL[c], lw=abs(w) * LW, ls=ls, solid_capstyle="butt", dash_capstyle="butt",
                solid_joinstyle="round", zorder=2)
    BW, BH = 0.27, 0.15
    CAND = np.linspace(0.18, 0.82, 33)
    dense = {(c, o): np.c_[curve(c, o, T)] for c, o, w in E}
    placed = []
    for c, o, w in sorted(E, key=lambda e: -abs(e[2])):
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
        s = ("+" if w > 0 else "−") + ("%.2f" % abs(w))[1:]
        ax.text(px, py, s, fontsize=WFS, ha="center", va="center", color=TXT[c], zorder=5,
                bbox=dict(boxstyle="round,pad=0.12", fc=WHITE, ec="none"))
    for c in LORD:
        ax.text(XL - 0.06, yl[c], SHOW.get(c, c), fontsize=LFS, ha="right", va="center", color=TXT[c])
        if c in SUB:   # smaller grey line in the label's color family (half way to grey, kept at 4.5:1 contrast)
            g = to_hex([(a + b) / 2 for a, b in zip(to_rgb(TXT[c]), to_rgb("#6E6E6E"))])
            ax.text(XL - 0.06, yl[c] - 0.135, SUB[c], fontsize=SFS, ha="right", va="center", color=text_color(g))
    for o in RORD:
        ax.text(XR + 0.06, yr[o], o, fontsize=RFS, ha="left", va="center", fontweight="bold", color=INK)
        ax.text(XR + 0.06, yr[o] - 0.155, C.PCT[o], fontsize=PFS, ha="left", va="center", color=INK)
    # title centered on the flow band, not on the canvas
    ax.text((XL + XR) / 2, H - 0.13, title, fontsize=TFS, ha="center", va="center")
    fig.canvas.draw()
    for t in ax.texts:
        bb = t.get_window_extent()
        assert bb.x0 >= 0 and bb.y0 >= 0 and bb.x1 <= fig.bbox.width and bb.y1 <= fig.bbox.height, t.get_text()
    p = os.path.join(C.HERE, out)
    fig.savefig(p, facecolor=WHITE, dpi=DPI); plt.close(fig)
    im = Image.open(p)
    im.resize((400, round(400 * im.height / im.width)), Image.LANCZOS).save(p.replace(".png", "-400px.png"))
    print("\n%s %s; texts: %s" % (p, im.size, [t.get_text() for t in ax.texts]))
    print("lines drawn:", [(c, o, round(w, 2)) for c, o, w in E])


draw(LEFT, SHOW, B, TITLE, OUT)
