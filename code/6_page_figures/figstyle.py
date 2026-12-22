"""ONE drawing style for the two page figures: figure 1 = loading table (fig_loadings.py), figure 2 = model-by-trait
map (figs_v5.py). Both scripts take every font, size, color and cell rule from here, so the two cannot drift apart.

Scale: both figures are drawn at their PRINTED size (1 figure inch = 1 inch on the Letter page). build_page.py sets
each figure's page width from the PNG (pixels / DPI), so the sizes below are the sizes on the printed page.

Cells: a significant cell is filled; a not-significant cell stays white and its number is drawn in the color its fill
would have had, made just dark enough to read (FAINT_TARGET contrast on white).
  Figure 1 "significant" = |loading| >= 0.30 (the table's salience cut).
  Figure 2 "significant" = the 95% AR(1)-corrected t-interval excludes 0 (traitmap-v5.tsv <trait>_excl0).
Diverging scale: blue (+) / red (-), the RdBu ends #2166AC / #B2182B, each mixed toward white by |value| / CLIP.
RdBu blue is close to Google blue #14599F (CIE76 5); this is accepted: labels are text, cells are fills.
Each end's darkest mix is set so black text on it keeps 7:1 contrast (both ends reach the same lightness).
CLIP is the only per-figure choice, because the quantities differ: loadings run 0..1 (CLIP 1.0), scores in
factor-score units, 0 = the average log (CLIP 1.5)."""
import colorsys, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
from matplotlib.colors import to_rgb
import matplotlib.pyplot as plt

# Lato: read from $LATO_DIR (default: the Debian/Ubuntu fonts-lato folder). If the files are not there and no Lato is
# installed where matplotlib can find it, matplotlib falls back to another font (with a warning): the figures still
# draw, but text widths, and so the figure sizes, differ from results/.
LATO_DIR = os.environ.get("LATO_DIR", "/usr/share/fonts/truetype/lato")
for _f in ("Lato-Regular", "Lato-Bold"):
    _p = os.path.join(LATO_DIR, _f + ".ttf")
    if os.path.exists(_p):
        font_manager.fontManager.addfont(_p)
    elif not any(_e.name == "Lato" for _e in font_manager.fontManager.ttflist):
        print(f"note: {_p} not found and no Lato installed; set LATO_DIR to the folder with Lato's .ttf files",
              file=sys.stderr)
plt.rcParams.update({"font.family": "Lato", "text.color": "#000000"})

DPI = 400                 # PNG resolution; page width in inches = PNG width / DPI
FS_HEAD = 6.8             # column headers, Lato Bold, horizontal, capitalized
FS_LABEL = 6.5            # row labels, Lato Bold (the table's "(vs. ...)" pole: Lato Regular, same size)
FS_NUM = 6.5              # cell numbers, Lato Regular
CELLW = 0.595             # cell width, in (both figures + 0.16 in gap fit the 7.5 in text width)
ROWH = 0.155              # cell height, in
GROUPGAP = 0.08           # white space between row groups (traits on figure 1, labs on figure 2), in
HEADH = 0.24              # header band, in
LABELGAP = 0.08           # right edge of the row labels to the first cell, in
PADL, PADR = 0.02, 0.03   # figure margins, in
CELL_EDGE = 0.9           # white line between filled cells, pt
CAP = 0.7165              # Lato cap height / em: puts every row's text on one baseline, centered in the row

INK, WHITE = "#000000", "#FFFFFF"
POS, NEG = "#2166AC", "#B2182B"   # RdBu blue end (+), RdBu red end (-)
FLOOR = 0.05              # mix at |value| = 0
BLACK_ON_FILL = 7.0       # darkest fill still gives black text this contrast
FAINT_TARGET = 2.5        # not-significant numbers: at least this contrast on white


def lum(c):
    def ch(x): return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = to_rgb(c); return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def on_white(c): return 1.05 / (lum(c) + 0.05)
def black_on(c): return (lum(c) + 0.05) / 0.05


def mix(anchor, k):
    a = np.array(to_rgb(anchor)); return tuple(1 - k * (1 - a))


def _maxk(anchor):
    k = 1.0
    while black_on(mix(anchor, k)) < BLACK_ON_FILL: k -= 0.001
    return k
MAXK = {POS: _maxk(POS), NEG: _maxk(NEG)}


def text_color(c, target=4.5):
    """lab color darkened (HLS lightness) until it reads on white at `target`"""
    r, g, b = to_rgb(c); h, l, s = colorsys.rgb_to_hls(r, g, b)
    while on_white(colorsys.hls_to_rgb(h, l, s)) < target and l > 0.05: l -= 0.01
    return colorsys.hls_to_rgb(h, l, s)


def _anchor(v_shown): return POS if v_shown >= 0 else NEG     # a value shown as 0 counts as +


def _k(v, clip, anchor): return MAXK[anchor] * (FLOOR + (1 - FLOOR) * min(abs(v), clip) / clip)


def fill(v, v_shown, clip):
    a = _anchor(v_shown); return mix(a, _k(v, clip, a))


def faint(v, v_shown, clip):
    """the color the fill would have had, stepped toward its anchor until it reads at FAINT_TARGET"""
    a = _anchor(v_shown); k = _k(v, clip, a)
    while on_white(mix(a, k)) < FAINT_TARGET: k += 0.005
    return mix(a, k)


def cap(name): return name[:1].upper() + name[1:]


def baseline(y_top, fs, h=ROWH):
    """baseline that centers capitals/digits of size fs in a band [y_top, y_top + h] (y grows downward)"""
    return y_top + h / 2 + CAP * fs / 72 / 2


def new_figure(W, H):
    fig = plt.figure(figsize=(W, H), dpi=DPI, facecolor=WHITE)
    ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off"); ax.set_xlim(0, W); ax.set_ylim(H, 0)
    return fig, ax


def headers(ax, x0, names):
    for c, nm in enumerate(names):
        ax.text(x0 + (c + 0.5) * CELLW, baseline(0, FS_HEAD, HEADH), nm, ha="center", va="baseline",
                fontsize=FS_HEAD, weight="bold", color=INK)


def slot_width(fig, template):
    """width (in) of the widest number form, e.g. '−0.00'; numbers are right-aligned to this slot, centered in
    the cell, so decimal points line up down a column (Lato digits, + and − share one width)"""
    r = fig.canvas.get_renderer(); t = fig.text(0, 0, template, fontsize=FS_NUM)
    w = t.get_window_extent(renderer=r).width / fig.dpi; t.remove(); return w


def cell(ax, x, y, s, v, v_shown, sig, clip, slot):
    """one cell: filled + black number if sig; else white + number in the would-be fill color.
    Returns the text color used."""
    if sig:
        ax.add_patch(plt.Rectangle((x, y), CELLW, ROWH, facecolor=fill(v, v_shown, clip), edgecolor=WHITE,
                                   linewidth=CELL_EDGE))
        tc = INK
    else:
        tc = faint(v, v_shown, clip)
    ax.text(x + CELLW / 2 + slot / 2, baseline(y, FS_NUM), s, ha="right", va="baseline", fontsize=FS_NUM, color=tc)
    return tc


def text_width(fig, s, fs, weight="normal"):
    r = fig.canvas.get_renderer(); t = fig.text(0, 0, s, fontsize=fs, weight=weight)
    w = t.get_window_extent(renderer=r).width / fig.dpi; t.remove(); return w


def save(fig, path, small=False):
    fig.savefig(path, dpi=DPI, facecolor=WHITE); plt.close(fig)
    from PIL import Image
    im = Image.open(path)
    if small:
        im.resize((400, round(400 * im.height / im.width)), Image.LANCZOS).save(path.replace(".png", "-400px.png"))
    return im.size


def describe():
    out = []
    for nm, a in (("+ blue", POS), ("- red", NEG)):
        d = mix(a, MAXK[a])
        out.append("%s %s: darkest fill #%02X%02X%02X (black on it %.2f:1)" % ((nm, a) + tuple(round(255 * x) for x in d)
                                                                             + (black_on(d),)))
    return "; ".join(out)
