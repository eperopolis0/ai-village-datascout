#!/usr/bin/env python3
"""TEST FIXTURE ONLY (never data): write a SYNTHETIC export in the export_main.sh layout (OUT/merged/{cattell,ipip}/
raw.jsonl + merge.json) with a KNOWN answer, so the chain's factor code can be checked at full size ($0, no API).
  python3 synth_export.py OUT [SEED]
Truth: 5 latent traits = the 1961 groups. Each of the 36 Cattell items loads 0.7 on its 1961 group (p31-p36 too);
IPIP Big Five = the same 5 traits (Surgency=E, Agreeableness=A, Dependability=C, Emotional Stability=ES,
Culture=Intellect). 21 agents with fixed trait means, 600 logs in 124 room-days, 14 judges with own bias and noise,
self-ratings biased +1, Haiku given a +1.5 position-free lean, CT 5% (60% on p31, p32, p35), retest 30 logs x 14
judges = main + small noise, 20 jobs not OK in main and re-sent OK. Every row carries "synthetic": true.
truth.npz holds the true loadings for the check in regen_all.sh."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlib as V

OUT = sys.argv[1]; rng = np.random.default_rng(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
AGENTS = sorted(set(V.SEAT_AGENT.values()) | {"Claude Fable 5", "Claude Sonnet 4.5", "GPT-5", "Gemini 2.5 Pro",
                                              "DeepSeek-V4-Pro", "GLM-5.2", "Claude Sonnet 5"})[:21]
LAB = {a: ("Anthropic" if a.startswith("Claude") else "OpenAI" if a.startswith("GPT") else "Google" if a.startswith("Gemini")
           else "DeepSeek" if a.startswith("DeepSeek") else "Moonshot" if a.startswith("Kimi") else "Zhipu") for a in AGENTS}
amean = rng.normal(0, 0.8, (len(AGENTS), 5))
LT = V.key_target(V.PID) * 0.7                                     # 36 x 5 true loadings
cells, rows_c, rows_i = [], [], []
rds = [f"2026-06-{(d % 28) + 1:02d}_room{d // 28}" for d in range(124)]
for c in range(600):
    rd = rds[c % 124] if c < 124 else rds[rng.integers(124)]
    a = AGENTS[c % len(AGENTS)]
    cells.append((f"syn-{c:03d}_{rd}", a, rd))
jb = {s: (rng.normal(0, 0.3), 0.5 + rng.random() * 0.4) for s in V.SEATS}
jb["haiku45"] = (1.5, 0.9)
notok = set(rng.choice(600 * 14, 20, replace=False).tolist())


def rate(cell_i, seat, f, retest):
    cid_, a, rd = cells[cell_i]
    tr = f
    out_c, out_i = {}, {}
    bias, noise = jb[seat]; selfb = 1.0 if V.SEAT_AGENT[seat] == a else 0.0
    for k, p in enumerate(V.PID):
        ctp = 0.6 if p in ("p31", "p32", "p35") else 0.05
        if rng.random() < ctp: out_c[p] = None; continue
        v = 4 + 1.2 * (LT[k] @ tr) + bias + selfb + rng.normal(0, noise + (0.1 if retest else 0))
        out_c[p] = int(np.clip(np.rint(v), 1, 7))
    for it in V.IID:
        if rng.random() < 0.05: out_i[it] = None; continue
        f_ = V.BIG5.index(V.IP_FACTOR[it])
        v = 3 + V.IP_KEY[it] * 0.8 * tr[f_] + 0.5 * bias + rng.normal(0, noise)
        out_i[it] = int(np.clip(np.rint(v), 1, 5))
    return out_c, out_i


def rec(inst, cell_i, seat, sc, ok, retest, attempt, redraw=False):
    cid_, a, rd = cells[cell_i]
    ph = ("tc36def" if inst == "cattell" else "ipip") + ("-retest" if retest else "")
    r = dict(cid=f"{ph}:{cid_}:{seat}", phase=ph, cell=cid_, agent=a, agent_lab=LAB[a], room_day=rd, day=rd[:10],
             seat=seat, judge_lab=V.SEAT_LAB[seat], ok=ok, status="OK" if ok else "UNREADABLE", attempt=attempt,
             scores=sc if ok else None, synthetic=True)
    if redraw: r["redraw"] = True
    return r


RET = set(rng.choice(600, 30, replace=False).tolist())
for c in range(600):
    f = amean[AGENTS.index(cells[c][1])] + rng.normal(0, 0.7, 5)
    for j, s in enumerate(V.SEATS):
        sc_c, sc_i = rate(c, s, f, False)
        if c * 14 + j in notok:
            rows_c.append(rec("cattell", c, s, None, False, False, 0)); rows_i.append(rec("ipip", c, s, None, False, False, 0))
            rows_c.append(rec("cattell", c, s, sc_c, True, False, 0, True)); rows_i.append(rec("ipip", c, s, sc_i, True, False, 0, True))
        else:
            rows_c.append(rec("cattell", c, s, sc_c, True, False, 0)); rows_i.append(rec("ipip", c, s, sc_i, True, False, 0))
        if c in RET:
            rc_, ri_ = rate(c, s, f, True)
            rows_c.append(rec("cattell", c, s, rc_, True, True, 0)); rows_i.append(rec("ipip", c, s, ri_, True, True, 0))
for inst, rows in (("cattell", rows_c), ("ipip", rows_i)):
    d = os.path.join(OUT, "merged", inst); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "raw.jsonl"), "w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
json.dump({"synthetic": True, "cattell": {"rows": len(rows_c), "jobs_from_redraw": 20},
           "ipip": {"rows": len(rows_i), "jobs_from_redraw": 20}}, open(os.path.join(OUT, "merged", "merge.json"), "w"))
np.savez(os.path.join(OUT, "truth.npz"), L=LT, agents=np.array(AGENTS), amean=amean)
print(f"synthetic export: {len(rows_c)} Cattell + {len(rows_i)} IPIP rows -> {OUT}")
