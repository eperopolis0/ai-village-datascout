"""Agent x trait table, final data, in the doc's style: drawing code copied unchanged from
the earlier draft script fig_traitmap_k.py; only the data block changed (see below)."""

import csv, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import to_hex

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, OUT)
import common as C  # noqa: E402
R4 = os.path.join("WORKDIR/village-doc-page-1207", "round4")
sys.path.insert(0, R4)
LATO_DIR = "/usr/share/fonts/truetype/lato"
for f in ("Lato-Light", "Lato-Regular", "Lato-Bold", "Lato-Heavy"):
    if os.path.exists(os.path.join(LATO_DIR, f + ".ttf")):
        font_manager.fontManager.addfont(os.path.join(LATO_DIR, f + ".ttf"))
INK, SURF = "#000000", "#FFFFFF"
plt.rcParams.update({"font.family": "Lato", "font.size": 7.5})
import figstyle as S  # noqa: E402

# FINAL data: columns = our four, biggest % first, names from 4_names_and_1961_flow/names.py (via common.py).
K = C.K
TRAITS = list(C.NAMES)
NAMES = {t: t for t in TRAITS}
E = lambda k, d: float(os.environ.get(k, d))
S.FS_HEAD, S.FS_LABEL, S.FS_NUM = E("TM_FSH", 7.8), E("TM_FSL", 7.5), E("TM_FSN", 7.5)
S.CELLW, S.ROWH, S.HEADH, S.GROUPGAP = E("TM_CELLW", 0.70), E("TM_ROWH", 0.16), E("TM_HEADH", 0.25), E("TM_GAP", 0.07)
S.LABELGAP, S.PADL, S.PADR = E("TM_LABELGAP", S.LABELGAP), E("TM_PADL", S.PADL), E("TM_PADR", S.PADR)

LAB_COLOR = {"Anthropic": "#D97757", "OpenAI": "#10A37F", "xAI": "#A581D9", "Google": "#14599F", "Meta": "#0866FF",
             "DeepSeek": "#4D6BFE", "Moonshot": "#1783FF", "Zhipu": "#2D2D2D"}
LAB_ORDER = ["Anthropic", "OpenAI", "xAI", "Google", "Meta", "DeepSeek", "Moonshot", "Zhipu"]
ORDER = {
    "Anthropic": ["Claude Fable 5", "Claude Opus 4.8", "Claude Opus 4.7", "Claude Opus 4.6", "Claude Opus 4.5",
                  "Claude Sonnet 5", "Claude Sonnet 4.6", "Claude Sonnet 4.5", "Claude Haiku 4.5"],
    "OpenAI": ["GPT-5.5", "GPT-5.4", "GPT-5.2", "GPT-5.1", "GPT-5"],
    "Google": ["Gemini 3.5 Flash", "Gemini 3.1 Pro", "Gemini 2.5 Pro"],
    "DeepSeek": ["DeepSeek-V4-Pro", "DeepSeek-V3.2"], "Moonshot": ["Kimi K2.6"], "Zhipu": ["GLM-5.2"],
}
# "*" = the agent's model also served as a peer judge: the 14 seats in s1/arrays.npz, each mapped to the agent it
# rated as "self" (selfm). Shown as "*Opus 4.8 (21)", without "Claude".
_A = np.load(os.path.join(C.RUN, "s1", "arrays.npz"), allow_pickle=True)
JUDGE_AGENTS = {str(x) for j in range(len(_A["seats"])) for x in set(_A["agent_of"][_A["selfm"][:, j]])}
assert len(JUDGE_AGENTS) == 14, JUDGE_AGENTS
STAR = lambda m: ("*" if m in JUDGE_AGENTS else "") + m.removeprefix("Claude ")
# agent means of the factor scores + pooled AR(1)-corrected 95% intervals (the doc's interval, peers_k.py) from
# run main-20261208T203627Z s2_all/agentmap_k4_all36_main.tsv. Filled = that interval excludes 0; no interval
# (1-2 logs) = not filled.
TM = {}
for r in csv.DictReader(open(os.path.join(C.RUN, "s2_all", "agentmap_k4_all36_main.tsv")), delimiter="\t"):
    d = {"n_logs": r["n_logs"]}
    for f, t in zip(C.FKEYS, TRAITS):
        d[t] = r[f]; d[t + "_excl0"] = "1" if r[f + "_ar1_excl0"] == "1" else "0"
    TM[r["agent"]] = d
assert sorted(sum(ORDER.values(), [])) == sorted(TM), set(TM) ^ set(sum(ORDER.values(), []))
CLIP = 1.5
TITLEH = E("TM_TITLEH", 0.26)
TITLE = "Village Traits"
rowsR, y = [], TITLEH + S.HEADH
for lab in LAB_ORDER:
    if lab not in ORDER: continue
    if rowsR: y += S.GROUPGAP
    for m in ORDER[lab]:
        r = TM[m]
        v = np.array([float(r[t]) for t in TRAITS]); ex = np.array([r[t + "_excl0"] == "1" for t in TRAITS])
        rowsR.append((y, m, lab, v, ex, int(r["n_logs"]))); y += S.ROWH
N_LOGS, N_AGENTS = sum(int(TM[m]["n_logs"]) for m in TM), len(TM)
assert (N_LOGS, N_AGENTS) == (600, 21), (N_LOGS, N_AGENTS)
NTEXT = f"n = {N_LOGS} logs, {N_AGENTS} agents"
NO_N = os.environ.get("TM_NO_N") == "1"   # 1 = leave n out of the figure (the page text gives it)
NBAND = 0.0 if NO_N else E("TM_NBAND", 0.22)
H_MAP = y + NBAND + 0.02


def minus(s): return s.replace("-", "−")


def fmt1(v):
    s = f"{v:.2f}"
    return "0.00" if s in ("0.00", "-0.00") else minus(s)


def heatmap(out, names):
    _m, _ = S.new_figure(1, 1)
    # bold name + regular " (n)"
    nw = {m: S.text_width(_m, f" ({r[-1]})", S.FS_LABEL, "normal") for _, m, *r in rowsR}
    namew = max(S.text_width(_m, STAR(m), S.FS_LABEL, "bold") + nw[m] for _, m, *r in rowsR)
    slot = S.slot_width(_m, "−0.00")
    S.plt.close(_m)
    X0 = S.PADL + namew + S.LABELGAP
    W = X0 + K * S.CELLW + S.PADR
    fig, ax = S.new_figure(W, H_MAP)
    ax.text(X0 + K * S.CELLW / 2, S.baseline(0, S.FS_HEAD, TITLEH), TITLE, ha="center", va="baseline",
            fontsize=S.FS_HEAD, color=INK)
    for c, nm in enumerate([S.cap(names[t]) for t in TRAITS]):
        ax.text(X0 + (c + 0.5) * S.CELLW, TITLEH + S.baseline(0, S.FS_HEAD, S.HEADH), nm, ha="center",
                va="baseline", fontsize=S.FS_HEAD, weight="bold", color=INK)
    cells, nosig, texts = [], [], [TITLE] + [S.cap(names[t]) for t in TRAITS] + ([] if NO_N else [NTEXT])
    if not NO_N: ax.text(X0 + K * S.CELLW, S.baseline(H_MAP - 0.02 - NBAND, S.FS_NUM, NBAND), NTEXT, ha="right", va="baseline",
            fontsize=S.FS_NUM, color=INK)
    for yy, m, lab, v, ex, n in rowsR:
        for j in range(K):
            s = fmt1(v[j])
            tc = S.cell(ax, X0 + j * S.CELLW, yy, s, v[j], float(s.replace("−", "-")), bool(ex[j]), CLIP, slot)
            cells.append((m, TRAITS[j], s, "filled" if ex[j] else "white", to_hex(tc)))
            texts.append(s)
            if not ex[j]: nosig.append((m, TRAITS[j]))
        ax.text(X0 - S.LABELGAP, S.baseline(yy, S.FS_LABEL), f" ({n})", ha="right", va="baseline", fontsize=S.FS_LABEL,
                weight="normal", color=S.text_color(LAB_COLOR[lab]))
        ax.text(X0 - S.LABELGAP - nw[m], S.baseline(yy, S.FS_LABEL), STAR(m), ha="right", va="baseline",
                fontsize=S.FS_LABEL, weight="bold", color=S.text_color(LAB_COLOR[lab]))
        texts.append(f"{STAR(m)} ({n})")
    fig.canvas.draw()
    for t in ax.texts:
        bb = t.get_window_extent()
        assert bb.x0 >= -1 and bb.y0 >= -1 and bb.x1 <= fig.bbox.width + 1 and bb.y1 <= fig.bbox.height + 1, t.get_text()
    size = S.save(fig, os.path.join(OUT, f"{out}.png"), small=True)
    return nosig, cells, size, texts


if __name__ == "__main__":
    OUTNAME = os.environ.get("TM_OUT", "fig-traitmap-r9")
    nosig, cells, size, texts = heatmap(OUTNAME, NAMES)
    print("v9 traitmap:", size, "= %.3f x %.3f in; not-significant cells %d of %d" %
          (size[0] / 400, size[1] / 400, len(nosig), len(rowsR) * K))
    print("TEXT ON CANVAS:", texts)
