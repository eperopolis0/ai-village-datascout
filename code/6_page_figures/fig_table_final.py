"""Loadings table for the final data (k = 4), in the doc's style: drawing code copied unchanged from
the earlier draft script fig_table_k.py; only the data block changed. Loadings:
run main-20261208T203627Z s2_all/loadings_k4_all36_main.tsv (35 items; p31 dropped by the run for no data). Each row sits
in the block of its largest |loading|, flipped so that loading is positive; label = the pole it points to (bold) and
"(vs. the other pole)". Cell filled when |loading| >= .30 (the doc's salience cut). Columns biggest % first.
Env: GR8_TSH, GR8_TSV (scale), GR8_TOUT (output), ROWS (optional "a:b" slice of the ordered rows, for a split table)."""
import os, sys, csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb, to_hex
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
sys.path.insert(0, os.path.join("WORKDIR/village-doc-page-1207", "round4"))
import figstyle as S  # noqa: E402
SH = float(os.environ.get("GR8_TSH", 1.0))
SV = float(os.environ.get("GR8_TSV", 1.0))
OUTPATH = os.environ["GR8_TOUT"]
K = C.K
rows = []
for r in csv.DictReader(open(os.path.join(C.RUN, "s2_all", "loadings_k4_all36_main.tsv")), delimiter="\t"):
    L = np.array([float(r[f]) for f in C.FKEYS])
    g = int(np.argmax(np.abs(L)))
    flip = L[g] < 0
    v = -L if flip else L
    lft, rgt = r["left_pole_1"], r["right_pole_7"]
    hi, lo = (lft, rgt) if flip else (rgt, lft)
    rows.append(dict(pid=r["item"], g=g, v=v, hi=hi, lo=lo))
COLIDX = list(range(K))
COLS = list(C.NAMES)
order = sorted(rows, key=lambda r: (COLIDX.index(r["g"]), -r["v"][r["g"]]))
assert len(order) == 35, len(order)
if os.environ.get("ROWS"):
    a, b = (int(x) for x in os.environ["ROWS"].split(":")); order = order[a:b]
TRAIT_TXT, OPP_TXT = "#3A3A3A", "#9A3B3B"
THRESH, CLIP = 0.30, 1.0


def fmt(v):
    s = f"{v:.2f}"
    if s in ("0.00", "-0.00"):
        return "0.00"
    return s.replace("-", "−")


# ---- geometry, independently scaled (SH: horizontal, SV: vertical) -- base values = figstyle.py's, unchanged -----
FS_HEAD, FS_LABEL, FS_NUM = 6.8 * SH, 6.5 * SH, 6.5 * SH
CELLW = float(os.environ.get("CELLW", 0.595)) * SH
ROWH = 0.155 * SV
GROUPGAP = 0.08 * SV
HEADH = 0.24 * SV
LABELGAP = 0.08 * SH
PADL, PADR = 0.02 * SH, 0.03 * SH
CELL_EDGE = 0.9 * min(SH, SV)
CAP = 0.7165
# Title added 2026-12-08: "Factor Loadings", same font/size/color/weight/left-alignment and the
# same title band height as the traitmap title (fig_traitmap_final.py: TITLE_FS 7.8, INK, no weight, TITLEH 0.24in,
# as actually rendered with TM_TITLEH=0.24). Everything below shifts down by TITLEH only; nothing else moves.
TITLE = "Factor Loadings"
TITLEH = 0.24
TITLE_FS = 7.8


def baseline(y_top, fs, h=ROWH): return y_top + h / 2 + CAP * fs / 72 / 2


def headers(ax, x0, names, y0=0.0):
    for c, nm in enumerate(names):
        ax.text(x0 + (c + 0.5) * CELLW, baseline(y0, FS_HEAD, HEADH), nm, ha="center", va="baseline",
                fontsize=FS_HEAD, weight="bold", color=S.INK)


def slot_width(fig, template):
    r = fig.canvas.get_renderer(); t = fig.text(0, 0, template, fontsize=FS_NUM)
    w = t.get_window_extent(renderer=r).width / fig.dpi; t.remove(); return w


def text_width(fig, s, fs, weight="normal"):
    r = fig.canvas.get_renderer(); t = fig.text(0, 0, s, fontsize=fs, weight=weight)
    w = t.get_window_extent(renderer=r).width / fig.dpi; t.remove(); return w


def cell(ax, x, y, s, v, v_shown, sig, clip, slot):
    if sig:
        ax.add_patch(plt.Rectangle((x, y), CELLW, ROWH, facecolor=S.fill(v, v_shown, clip), edgecolor=S.WHITE,
                                   linewidth=CELL_EDGE))
        tc = S.INK
    else:
        tc = S.faint(v, v_shown, clip)
    ax.text(x + CELLW / 2 + slot / 2, baseline(y, FS_NUM), s, ha="right", va="baseline", fontsize=FS_NUM, color=tc)
    return tc


# ---- layout (inches on the printed page) --------------------------------------------------------------------
rowpos, y = [], TITLEH + HEADH
for i, r in enumerate(order):
    rowpos.append(y); y += ROWH
    nxt = order[i + 1] if i + 1 < len(order) else None
    if nxt is not None and nxt["g"] != r["g"]:
        y += GROUPGAP
H = y + 0.02 * SV
_fig0 = plt.figure(dpi=S.DPI)
PAR = {r["lo"]: " (vs. %s)" % r["lo"] for r in order}
TW = {r["hi"]: text_width(_fig0, r["hi"], FS_LABEL, "bold") for r in order}
PW = {r["lo"]: text_width(_fig0, PAR[r["lo"]], FS_LABEL) for r in order}
SLOT = slot_width(_fig0, "−0.00")
plt.close(_fig0)
X0 = PADL + max(TW[r["hi"]] + PW[r["lo"]] for r in order) + LABELGAP
W = X0 + K * CELLW + PADR

fig = plt.figure(figsize=(W, H), dpi=S.DPI, facecolor=S.WHITE)
ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off"); ax.set_xlim(0, W); ax.set_ylim(H, 0)
ax.text(X0 + K * CELLW / 2, baseline(0, TITLE_FS, TITLEH), TITLE, ha="center", va="baseline", fontsize=TITLE_FS,
        color=S.INK)
headers(ax, X0, COLS, TITLEH)
texts = [TITLE] + list(COLS)
n_num = n_fill = 0
cells_out = []
for y, r in zip(rowpos, order):
    yb = baseline(y, FS_LABEL)
    ax.text(X0 - LABELGAP - PW[r["lo"]], yb, r["hi"], ha="right", va="baseline", fontsize=FS_LABEL,
            color=TRAIT_TXT, weight="bold")
    ax.text(X0 - LABELGAP, yb, PAR[r["lo"]], ha="right", va="baseline", fontsize=FS_LABEL, color=OPP_TXT)
    texts += [r["hi"], r["lo"]]
    for c, j in enumerate(COLIDX):
        x = r["v"][j]; s_ = fmt(x)
        strong = abs(round(x, 2)) >= THRESH - 1e-9
        tc = cell(ax, X0 + c * CELLW, y, s_, x, round(x, 2), strong, CLIP, SLOT)
        n_fill += strong; n_num += 1
        cells_out.append((r["hi"], COLS[c], s_, "filled" if strong else "white", to_hex(tc)))
        texts.append(s_)

fig.canvas.draw()
for t in ax.texts:
    bb = t.get_window_extent()
    assert bb.x0 >= -1 and bb.y0 >= -1 and bb.x1 <= fig.bbox.width + 1 and bb.y1 <= fig.bbox.height + 1, t.get_text()
fsz = sorted({round(t.get_fontsize(), 2) for t in ax.texts})
fig.savefig(OUTPATH, dpi=S.DPI, facecolor=S.WHITE); plt.close(fig)
from PIL import Image
im = Image.open(OUTPATH)
im.resize((400, round(400 * im.height / im.width)), Image.LANCZOS).save(OUTPATH.replace(".png", "-400px.png"))
print("TABLE r8 saved", im.size, "= %.3f x %.3f in at 400 dpi; SH=%.4f SV=%.4f; font sizes %s (min label/num pt = "
      "%.2f); cells %d, filled %d, white %d" % (im.size[0] / 400, im.size[1] / 400, SH, SV, fsz,
                                                  min(FS_LABEL, FS_NUM), n_num, n_fill, n_num - n_fill))
