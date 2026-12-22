#!/usr/bin/env python3
"""Village Era-1 MAIN rater run: transcript builder. $0, no API calls. 2026-12-03. NOT FIRED.

Builds every cell the main run can rate, UNCAPPED (no 3,000-char per-message clip) and UNCUT (no 6k budget cut):
  era1   the 599 eligible Era-1 agent-days (FTL excluded), the set an earlier sizing script (uncapped.py) defines
         (eligible = agent posted >= 10 msgs in ONE room on one UTC day inside a shared-goal window; Era 1 =
         2026-04-02 14:50 .. 2026-07-06 15:59). 21 agents.
  gem25  all Gemini 2.5 Pro eligible days across eras E0..E3 (gemini25pro.py rule:
         every (agent, window) with >= 10 msgs in one room on one day; E2 uses the agent's own job window). 341 days.
Room = the room where the agent posted most that UTC day (tie: more total msgs that room-day, then name) -- the
smoke's rule (build_transcripts.py) and uncapped.py's. Nudges dropped.

Builder body = the smoke runner's build_transcripts.build() (anon.mentioned, anon.build_labels, anon.redact,
anon.scrub, sb.fmt, speaker labels), copied, with ONE change: the per-message cap is a parameter (None = no cap) and the
6k select() is not applied (every message kept, joined as sb._assemble joins them). Checked below: with cap = 3,000 and
the smoke's own source rows (chat.tsv), the 40 smoke cells rebuild byte-identical to transcripts/A-full/<cell>.txt. This
run reads the HF pull instead (the census source); its text differs from chat.tsv only by chat.tsv's escaping artifacts
(listed in the output). --reuse: keep existing cells/*.lines.json (same data sha256) and recompute only the manifest.

Data: data/chat_messages.jsonl.gz = byte copy (sha256 printed) of the HF pull scale.py / uncapped.py / gemini25pro.py
read, copied here so the run does not depend on a temporary folder.

Cell id = <agent-slug>_<YYYY-MM-DD>_<room-slug>  (agent, day and room-day all in the id; room-day id = <day>_<room-slug>).
Outputs: cells/<cell>.txt (transcript body), cells/<cell>.lines.json (the message list, for oldest-first trimming),
manifest.json (per-cell metadata + set membership + smoke mapping), stdout -> build_main.out.
"""
import collections, difflib, gzip, hashlib, importlib.util, json, os, re, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHAT_FULL = os.path.join(HERE, "data", "chat_messages.jsonl.gz")
JOBS = ("WORKDIR/ai-village-personality-20261201/for-audit/cattell-mirror/analysis/"
        "village-jobs-raters-2026-12-02/village-jobs.tsv")
VX = os.path.join(HERE, "data")   # byte copies of meta-1127/main-village agents.jsonl.gz, chat_rooms.jsonl.gz
PAN = HERE                        # cattell-panel scripts: byte copies in vendor/ (VENDOR.txt)
S1 = "WORKDIR/village-stage1-runner-1203"
sys.path.insert(0, os.path.join(PAN, "vendor"))
import anon  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anon_main as AM  # noqa: E402  (extension: pre/post passes around anon.scrub; anon.py itself not edited)
from common import AG as AG_TSV, ROOMS as ROOMS_TSV  # noqa: E402
spec = importlib.util.spec_from_file_location("sb", os.path.join(PAN, "vendor", "01_sample_build.py"))
sb = importlib.util.module_from_spec(spec); spec.loader.exec_module(sb)
OUT = os.path.join(HERE, "cells")
V1 = os.path.join(HERE, "cells_v1")   # first build, smoke anonymizer only (kept; --reuse starts from it)
NREB = [0]
FTL = {"Fine-Tuned Leader", "[Temporary] Fine-tuned Leader"}
GEM25 = "Gemini 2.5 Pro"
# the 10 Era-1 agents that also judge (seat -> agent name); the rest of the 21 are rated only
JUDGE_AGENT = {"opus45": "Claude Opus 4.5", "opus48": "Claude Opus 4.8", "haiku45": "Claude Haiku 4.5",
               "gpt52": "GPT-5.2", "gpt54": "GPT-5.4", "gpt55": "GPT-5.5", "gem31pro": "Gemini 3.1 Pro",
               "gem35flash": "Gemini 3.5 Flash", "dsv32": "DeepSeek-V3.2", "kimi26": "Kimi K2.6"}
# setup plan section 2, per-agent eligible Era-1 days (asserted)
CARD_N = {"DeepSeek-V3.2": 66, "GPT-5.2": 62, "GPT-5.4": 59, "Claude Opus 4.5": 54, "Claude Haiku 4.5": 51,
          "Gemini 3.1 Pro": 49, "GPT-5.5": 40, "Claude Opus 4.6": 34, "Claude Opus 4.7": 33, "Claude Sonnet 4.6": 30,
          "Gemini 3.5 Flash": 26, "Claude Opus 4.8": 21, "Claude Sonnet 4.5": 19, "GPT-5.1": 17, "Kimi K2.6": 16,
          "Claude Fable 5": 6, "Gemini 2.5 Pro": 5, "Claude Sonnet 5": 4, "GPT-5": 4, "DeepSeek-V4-Pro": 2, "GLM-5.2": 1}
LAB_OF = [("Claude", "Anthropic"), ("GPT", "OpenAI"), ("Gemini", "Google"), ("DeepSeek", "DeepSeek"),
          ("Kimi", "Moonshot"), ("GLM", "Zhipu"), ("Grok", "xAI"), ("o3", "OpenAI"), ("o4", "OpenAI")]


def P(*a):
    print(*a); sys.stdout.flush()


def lab_of(name):
    for p, l in LAB_OF:
        if name.startswith(p): return l
    return "other"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# ------------------------------------------------------------------ names / rooms / windows / eras (= uncapped.py)
agents_j = [json.loads(l) for l in gzip.open(VX + "/agents.jsonl.gz", "rt")]
AID = {a["id"]: a["name"] for a in agents_j}; AID.update(AG_TSV)
ROOMS = {json.loads(l)["id"]: json.loads(l)["name"] for l in gzip.open(VX + "/chat_rooms.jsonl.gz", "rt")}
ROOMS.update(ROOMS_TSV)
jobs = [l.rstrip("\n").split("\t") for l in open(JOBS)]
H = jobs[0]; jobs = [dict(zip(H, r)) for r in jobs[1:]]
VG = sorted({(r["job_start"], r["job_end"], r["job"]) for r in jobs if r["col_kind"] == "vg"})
AGWIN = collections.defaultdict(list)
for r in jobs:
    if r["col_kind"] in ("job", "nojob"):
        AGWIN[r["agent"]].append((r["held_from"], r["held_to"], ("nojob: " if r["col_kind"] == "nojob" else "job: ") + r["job"]))
ERAS = [("E0", "2025-04-02 12:00", "2026-04-02 14:50"), ("E1", "2026-04-02 14:50", "2026-07-06 15:59"),
        ("E2", "2026-07-06 15:59", "2026-11-09 16:59"), ("E3", "2026-11-09 16:59", "2026-11-27 23:59")]


def era_of(t16):
    for e, s, x in ERAS:
        if s <= t16 < x: return e
    return None


def window_of(agent, t16):
    for s, e, n in VG:
        if s <= t16 < e: return ("vg", s, n)
    for s, e, n in AGWIN.get(agent, []):
        if s <= t16 < e: return ("ag", s, n)
    return None


def load_full():
    rows = []
    for l in gzip.open(CHAT_FULL, "rt"):
        r = json.loads(l)
        if r["speaker_type"] == "agent":
            who = AID.get(r["agent_speaker_id"], r["agent_speaker_id"])
        else:
            if r.get("has_been_approved") is False: continue
            who = "HUMAN"
        rows.append((r["created_at"], ROOMS.get(r["room_id"], r["room_id"]), r["speaker_type"], who, r["content"] or ""))
    rows.sort(); return rows


# ------------------------------------------------------------------ builder (= build_transcripts.build, cap param, no select)
def build(msgs, a, cap=None, ext=False, day=None, first_seen=None):
    """-> (lines, info). body = '\\n\\n'.join(lines) (= sb._assemble over every line: no omitted markers).
    ext=False: the smoke's anonymizer exactly (parity check). ext=True: anon_main pre/post passes (the main run)."""
    participants = []
    for r in msgs:
        if r[2] == "agent" and r[3] not in participants: participants.append(r[3])
    alltext = "\n".join(r[4] for r in msgs)
    ment = anon.mentioned(alltext) - set(participants)
    lab = anon.build_labels(a, participants, ment)
    present = set(participants) | ment
    if ext: present |= AM.present_extra(alltext)
    creds = collections.Counter(); lines = []; is_t = []; capped = 0; over = 0
    for ts, _, stt, who, txt in msgs:
        txt = anon.redact(txt, creds)
        if len(txt) > sb.MSG_CAP: over += 1
        if cap is not None and len(txt) > cap: txt = txt[:cap] + " [... message truncated]"; capped += 1
        spk = "Organiser" if who == "HUMAN" else lab[who]
        sc = AM.scrub_line(txt, lab, present, day, first_seen) if ext else anon.scrub(txt, lab, present)
        lines.append(sb.fmt(ts, spk, sc)); is_t.append(who == a)
    leaks = [h for l in lines for h in anon.leak_hits(l)]
    return lines, {"labels": lab, "msgs": len(lines), "target_msgs": sum(is_t), "is_target": is_t,
                   "msgs_over_3000": over, "msgs_capped": capped, "credentials_redacted": sum(creds.values()),
                   "residual_identity_hits": len(leaks), "residual_examples": [c for w, c in leaks][:5]}


def info_only(msgs, a, lines, is_t):
    """--reuse: the manifest fields of build() WITHOUT re-running anon.scrub (the slow step); lines come from the
    cells/<cell>.lines.json written by an earlier full build of the same data (sha256 checked by the caller)."""
    participants = []
    for r in msgs:
        if r[2] == "agent" and r[3] not in participants: participants.append(r[3])
    ment = anon.mentioned("\n".join(r[4] for r in msgs)) - set(participants)
    lab = anon.build_labels(a, participants, ment)
    creds = collections.Counter(); over = 0
    for r in msgs:
        if len(anon.redact(r[4], creds)) > sb.MSG_CAP: over += 1
    assert len(lines) == len(msgs) and sum(is_t) == sum(r[3] == a for r in msgs)
    leaks = [h for l in lines for h in anon.leak_hits(l)]
    return {"labels": lab, "msgs": len(lines), "target_msgs": sum(is_t), "msgs_over_3000": over, "msgs_capped": 0,
            "credentials_redacted": sum(creds.values()), "residual_identity_hits": len(leaks),
            "residual_examples": [c for w, c in leaks][:5]}


def main():
    reuse = "--reuse" in sys.argv
    sha = hashlib.sha256(open(CHAT_FULL, "rb").read()).hexdigest()
    P(f"BUILD (Village Era-1 main run), $0. data {CHAT_FULL} sha256 {sha}")
    full = load_full()
    P(f"HF chat rows kept {len(full)} ({full[0][0][:10]} .. {full[-1][0][:10]})")
    rows_room_day = collections.defaultdict(list); room_day_total = collections.Counter()
    per = collections.defaultdict(collections.Counter); per_day_room = collections.defaultdict(collections.Counter)
    for r in full:
        ts, room, stt, who, _ = r
        if stt == "agent":     # supply counts every agent msg (uncapped.py supply() runs on rows WITH nudges; nudges are human)
            d = ts[:10]; per_day_room[(who, d)][room] += 1
            w = window_of(who, ts[:16])
            if w is not None: per[(who, w)][(room, d)] += 1
        if who == "HUMAN" and sb.NUDGE in r[4]: continue
        rows_room_day[(room, ts[:10])].append(r); room_day_total[(room, ts[:10])] += 1
    first = {}
    for r in full:
        if r[2] == "agent" and r[3] not in first: first[r[3]] = r[0][:10]
    global FIRST
    FIRST = first
    with open(os.path.join(HERE, "first_seen.tsv"), "w") as fh:   # leak_scan.py's date gate reads this
        for n_, d_ in sorted(first.items()): fh.write(f"{n_}\t{d_}\n")
    del full
    EL = [(a, w, d, room) for (a, w), c in per.items() for (room, d), n in c.items() if n >= sb.MIN_MSGS]
    e1 = sorted({(a, d) for a, w, d, r in EL if w[0] == "vg" and era_of(w[1]) == "E1" and a not in FTL})
    g25 = {}
    for a, w, d, r in EL:
        if a == GEM25: g25[(a, d)] = era_of(w[1]) if w[0] == "vg" else "E2"
    P(f"Era-1 eligible agent-days (FTL excluded): {len(e1)} (uncapped.out: 599)")
    P(f"Gemini 2.5 Pro eligible days, all eras: {len(g25)} (gemini25pro.out: 341) by era "
      f"{dict(sorted(collections.Counter(g25.values()).items()))} (gemini25pro.out: E0 242, E1 5, E2 88, E3 6)")
    assert len(e1) == 599 and len(g25) == 341
    n_agent = collections.Counter(a for a, d in e1)
    assert dict(n_agent) == CARD_N, ("per-agent n differs from setup plan section 2", dict(n_agent))
    P(f"per-agent Era-1 n == setup plan section 2 list: PASS ({len(n_agent)} agents)")
    e1days_g25 = {k for k, e in g25.items() if e == "E1"}
    assert e1days_g25 == {k for k in e1 if k[0] == GEM25}, "gem25 E1 days != Era-1 set's Gemini 2.5 Pro days"

    os.makedirs(OUT, exist_ok=True)
    P(f"anonymizer: anon.py + anon_main.py extension; display names anon.py lacks: {len(AM.MISSING)}; first-seen days "
      f"for date-gated aliases: " + ", ".join(f"{n} {FIRST[n]}" for n in sorted({c for v in AM.ALIAS.values() for c in v}) if n in FIRST))
    man = {"built": "build_main.py", "data_sha256": sha, "msg_cap": None, "budget_cut": None,
           "cell_id": "<agent-slug>_<day>_<room-slug>; room_day = <day>_<room-slug>", "judge_agents": JUDGE_AGENT,
           "cells": {}}
    want = [(k, "era1") for k in e1] + [(k, "gem25") for k in sorted(g25) if g25[k] != "E1"]
    for i, ((a, d), setname) in enumerate(want):
        rc = per_day_room[(a, d)]
        room = sorted(rc, key=lambda x: (-rc[x], -room_day_total[(x, d)], x))[0]
        cell = f"{slug(a)}_{d}_{slug(room)}"
        lj = os.path.join(OUT, cell + ".lines.json"); v1 = os.path.join(V1, cell + ".lines.json")
        msgs = rows_room_day[(room, d)]
        if reuse and os.path.exists(v1):
            # incremental = identical to build(ext=True): a message whose raw text pre() leaves unchanged has the same
            # anon.scrub output as in v1, so only post() is applied to its v1 line; any other message is rebuilt whole.
            LJ = json.load(open(v1)); lines = LJ["lines"]
            info = info_only(msgs, a, lines, LJ["is_target"])
            lab = info["labels"]; alltext = "\n".join(r[4] for r in msgs)
            present = set(lab) | anon.mentioned(alltext) | AM.present_extra(alltext)
            new = []
            for (ts, _, stt, who, txt), line in zip(msgs, lines):
                t = anon.redact(txt, collections.Counter())
                if AM.pre(t) != t:
                    spk = "Organiser" if who == "HUMAN" else lab[who]
                    new.append(sb.fmt(ts, spk, AM.scrub_line(t, lab, present, d, FIRST))); NREB[0] += 1
                else:
                    new.append(AM.post(line, lab, present, d, FIRST))
            lines = new
            leaks = [h for l in lines for h in anon.leak_hits(l)]
            info["residual_identity_hits"] = len(leaks); info["residual_examples"] = [c for w, c in leaks][:5]
            body = "\n\n".join(lines)
            open(os.path.join(OUT, cell + ".txt"), "w").write(body)
            json.dump({"lines": lines, "is_target": LJ["is_target"]}, open(lj, "w"))
        else:
            lines, info = build(msgs, a, cap=None, ext=True, day=d, first_seen=FIRST)
            body = "\n\n".join(lines)
            open(os.path.join(OUT, cell + ".txt"), "w").write(body)
            json.dump({"lines": lines, "is_target": info.pop("is_target")}, open(lj, "w"))
        assert body == sb._assemble(lines, list(range(len(lines))))
        sets = ["era1"] if setname == "era1" else []
        if a == GEM25: sets.append("gem25")
        man["cells"][cell] = {"agent": a, "agent_lab": lab_of(a), "day": d, "room": room, "room_day": f"{d}_{slug(room)}",
                              "era": "E1" if setname == "era1" else g25[(a, d)], "sets": sets,
                              "judge10": a in JUDGE_AGENT.values(), "target_msgs_day_room": rc[room],
                              "chars": len(body), "est_tokens_3p5": round(len(body) / sb.CHARS_PER_TOKEN),
                              "sha256": hashlib.sha256(body.encode()).hexdigest(), **info}
        if i % 100 == 0: print(f"   [progress {i}/{len(want)}]", file=sys.stderr, flush=True)
    C = man["cells"]
    assert len(C) == len(want), "cell id collision"

    # ---- smoke mapping + byte checks.
    # (a) builder parity: this file's build() on the smoke's OWN source rows (common.load_chat -> chat.tsv, the rows
    #     build_transcripts.py read) with cap 3,000 must equal transcripts/A-full/<cell>.txt byte for byte.
    # (b) data source: the same build on the HF rows (this run's source) vs A-full; differences are listed by kind.
    key = json.load(open(os.path.join(S1, "transcripts", "key.json")))
    by_ad = {(v["agent"], v["day"]): c for c, v in C.items() if "era1" in v["sets"]}
    tsv = collections.defaultdict(list)
    for r in sb.load_chat(start=sb.START, end=sb.END):
        if r[3] == "HUMAN" and sb.NUDGE in r[4]: continue
        tsv[(r[1], r[0][:10])].append(r)
    fails = []; hf_same = 0; kinds = collections.Counter(); hf_msg_diff = 0; nmsg = 0
    for sc, v in sorted(key["cells"].items()):
        c = by_ad.get((v["target"], v["day"]))
        if c is None or C[c]["room"] != v["room"]: fails.append((sc, "not in 599 / room differs")); continue
        C[c]["smoke_cell"] = sc
        smoke_txt = open(os.path.join(S1, "transcripts", "A-full", sc + ".txt")).read()
        lt, _ = build(tsv[(v["room"], v["day"])], v["target"], cap=sb.MSG_CAP)
        if "\n\n".join(lt) != smoke_txt: fails.append((sc, "chat.tsv capped rebuild != A-full"))
        hrows = rows_room_day[(v["room"], v["day"])]; trows = tsv[(v["room"], v["day"])]
        if [r[:4] for r in hrows] != [r[:4] for r in trows]: fails.append((sc, "HF rows != chat.tsv rows (ts/room/speaker)"))
        lh, _ = build(hrows, v["target"], cap=sb.MSG_CAP)
        hf_same += "\n\n".join(lh) == smoke_txt; nmsg += len(hrows)
        for x, y in zip(hrows, trows):
            if x[4] == y[4]: continue
            hf_msg_diff += 1
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x[4], y[4], autojunk=False).get_opcodes():
                if op != "equal": kinds[f"{op} HF {x[4][i1:i2][:12]!r} -> chat.tsv {y[4][j1:j2][:12]!r}"] += 1
    P(f"smoke 40 cells: all in the 599 with the same room and the same messages (ts, room, speaker): "
      f"{'PASS' if not [f for f in fails if 'rows' in f[1] or 'room' in f[1]] else 'FAIL'}")
    P(f"builder parity (this build() on the smoke's chat.tsv rows, cap 3,000 == A-full byte for byte): "
      f"{40 - sum('A-full' in f[1] for f in fails)}/40 {'PASS' if not fails else 'FAIL ' + str(fails)}")
    P(f"data source: HF rows (this run) give the A-full text byte for byte on {hf_same}/40 smoke cells; "
      f"{hf_msg_diff} of {nmsg} messages in those 40 room-days differ between HF and the smoke's chat.tsv, all by these "
      f"edit kinds (HF -> chat.tsv): " + "; ".join(f"{k} x{n}" for k, n in kinds.most_common()))
    P("   (chat.tsv's unesc() turns literal backslash-n into a newline and keeps doubled backslashes; the HF pull is the"
      " unescaped original, so this run's text is the more faithful one)")
    if fails: raise SystemExit("smoke byte check failed")

    # ---- counts
    e1c = {c: v for c, v in C.items() if "era1" in v["sets"]}
    gc = {c: v for c, v in C.items() if "gem25" in v["sets"]}
    P(f"\ncells built: {len(C)} = era1 {len(e1c)} + gem25 non-E1 {len(C) - len(e1c)}; gem25 set {len(gc)} "
      f"(its 5 E1 days are era1 cells)")
    rd = collections.Counter(v["room_day"] for v in e1c.values())
    rd10 = collections.Counter(v["room_day"] for v in e1c.values() if v["judge10"])
    P(f"Era-1 room-days: all21 {len(rd)} (setup plan: 123); judge10 {len(rd10)}; cells per room-day median "
      f"{st.median(rd.values())} max {max(rd.values())}")
    P(f"gem25 room-days: {len({v['room_day'] for v in gc.values()})}")
    P("\nEra-1 cells per agent (judge10 marked *), with room-days:")
    for a, n in sorted(n_agent.items(), key=lambda x: (-x[1], x[0])):
        P(f"   {'*' if a in JUDGE_AGENT.values() else ' '} {a:18} {n:3}  room-days {len({v['room_day'] for v in e1c.values() if v['agent'] == a}):3}")
    P(f"   judge10 total {sum(1 for v in e1c.values() if v['judge10'])}; all21 total {len(e1c)}")
    for name, S in (("era1", e1c), ("gem25", gc)):
        tok = [v["est_tokens_3p5"] for v in S.values()]
        P(f"{name}: chars/3.5 tokens median {st.median(tok):,.0f} mean {st.mean(tok):,.0f} max {max(tok):,}; msgs >3,000 "
          f"chars kept whole {sum(v['msgs_over_3000'] for v in S.values())} in {sum(1 for v in S.values() if v['msgs_over_3000'])} "
          f"cells; credentials redacted {sum(v['credentials_redacted'] for v in S.values())}; residual identity hits "
          f"{sum(v['residual_identity_hits'] for v in S.values())} in {sum(1 for v in S.values() if v['residual_identity_hits'])} cells")
    by_era = collections.defaultdict(list)
    for v in gc.values(): by_era[v["era"]].append(v["residual_identity_hits"])
    P("gem25 residual identity hits by era: " + ", ".join(f"{e} {sum(x)} in {sum(1 for y in x if y)}/{len(x)} cells" for e, x in sorted(by_era.items())))
    ex = [x for v in gc.values() if v["era"] == "E0" for x in v["residual_examples"]][:8]
    if ex: P("   E0 examples: " + " | ".join(ex))
    json.dump(man, open(os.path.join(HERE, "manifest.json"), "w"), indent=1)
    P(f"messages rebuilt whole by the extension (pre() matched; the rest got post() on their v1 line): {NREB[0]}")
    P(f"\nwrote manifest.json ({len(C)} cells) and cells/")


if __name__ == "__main__":
    main()
