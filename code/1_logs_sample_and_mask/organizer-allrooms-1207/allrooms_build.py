#!/usr/bin/env python3
"""Rate EVERY
qualifying room of an Era-1 agent-day, not only the busiest. $0, no calls. 2026-12-07.

Reuses build_main.py unchanged (imported; its main() is NOT called, so cells/, manifest.json and first_seen.tsv are
not written). Replays main()'s data pass, then:
  old rule (build_main.py:209-210): per Era-1 agent-day, the room where the agent posted most that UTC day
  new rule: every (agent, day, room) with >= sb.MIN_MSGS agent messages in that room-day inside an E1 shared-goal
            window (the same EL list main() builds; FTL excluded) -- i.e. drop the busiest-room pick.
Checks: old set == manifest era1 cells (599); old set is a subset of the new set; prints the new cells.
Builds each new cell with build_main.build(ext=True) (anon.py + anon_main.py, as main() does for a fresh cell) into
OUT_STAGE (this folder), plus a parity rebuild of every existing era1 cell on the same day(s) for comparison.
"""
import collections, hashlib, json, os, sys
HERE = "WORKDIR/village-era1-main-1203"
sys.path.insert(0, HERE)
os.chdir(HERE)
import build_main as BM  # noqa: E402

W = os.path.dirname(os.path.abspath(__file__))
OUT_STAGE = os.path.join(W, "stage-base")
os.makedirs(OUT_STAGE, exist_ok=True)
sb, anon = BM.sb, BM.anon

sha = hashlib.sha256(open(BM.CHAT_FULL, "rb").read()).hexdigest()
print("data", BM.CHAT_FULL, "sha256", sha)
full = BM.load_full()
rows_room_day = collections.defaultdict(list); room_day_total = collections.Counter()
per = collections.defaultdict(collections.Counter); per_day_room = collections.defaultdict(collections.Counter)
for r in full:
    ts, room, stt, who, _ = r
    if stt == "agent":
        d = ts[:10]; per_day_room[(who, d)][room] += 1
        w = BM.window_of(who, ts[:16])
        if w is not None: per[(who, w)][(room, d)] += 1
    if who == "HUMAN" and sb.NUDGE in r[4]: continue
    rows_room_day[(room, ts[:10])].append(r); room_day_total[(room, ts[:10])] += 1
FIRST = {}
for r in full:
    if r[2] == "agent" and r[3] not in FIRST: FIRST[r[3]] = r[0][:10]
fs = dict(l.rstrip("\n").split("\t") for l in open(os.path.join(HERE, "first_seen.tsv")))
assert FIRST == fs, "first_seen differs from first_seen.tsv"
print("first_seen == first_seen.tsv: PASS", len(FIRST))
del full
EL = [(a, w, d, room) for (a, w), c in per.items() for (room, d), n in c.items() if n >= sb.MIN_MSGS]
e1 = sorted({(a, d) for a, w, d, r in EL if w[0] == "vg" and BM.era_of(w[1]) == "E1" and a not in BM.FTL})
assert len(e1) == 599
new_set = sorted({(a, d, room) for a, w, d, room in EL if w[0] == "vg" and BM.era_of(w[1]) == "E1" and a not in BM.FTL})
old_set = []
for a, d in e1:
    rc = per_day_room[(a, d)]
    room = sorted(rc, key=lambda x: (-rc[x], -room_day_total[(x, d)], x))[0]
    old_set.append((a, d, room))
man = json.load(open(os.path.join(HERE, "manifest.json")))["cells"]
man_e1 = {c for c, v in man.items() if "era1" in v["sets"]}
cid = lambda a, d, room: f"{BM.slug(a)}_{d}_{BM.slug(room)}"
old_ids = {cid(*k) for k in old_set}
print(f"old rule (busiest room): {len(old_set)} cells; == manifest era1 cells ({len(man_e1)}): {old_ids == man_e1}")
assert old_ids == man_e1
print(f"old set subset of new set: {set(old_set) <= set(new_set)}")
assert set(old_set) <= set(new_set)
added = sorted(set(new_set) - set(old_set))
print(f"new rule (every qualifying room): {len(new_set)} cells; added {len(added)}")
rd_old = {f"{d}_{BM.slug(r)}" for a, d, r in old_set}; rd_new = {f"{d}_{BM.slug(r)}" for a, d, r in new_set}
print(f"room-days: old {len(rd_old)} new {len(rd_new)}")
out = {"data_sha256": sha, "n_old": len(old_set), "n_new": len(new_set), "room_days_old": len(rd_old),
       "room_days_new": len(rd_new), "added": []}
for a, d, room in added:
    c = cid(a, d, room); msgs = rows_room_day[(room, d)]
    n_agent_room = per_day_room[(a, d)][room]
    lines, info = BM.build(msgs, a, cap=None, ext=True, day=d, first_seen=FIRST)
    body = "\n\n".join(lines)
    assert body == sb._assemble(lines, list(range(len(lines))))
    open(os.path.join(OUT_STAGE, c + ".txt"), "w").write(body)
    json.dump({"lines": lines, "is_target": info.pop("is_target")}, open(os.path.join(OUT_STAGE, c + ".lines.json"), "w"))
    rec = {"cell": c, "agent": a, "agent_lab": BM.lab_of(a), "day": d, "room": room, "room_day": f"{d}_{BM.slug(room)}",
           "era": "E1", "sets": ["era1"] + (["gem25"] if a == BM.GEM25 else []), "judge10": a in BM.JUDGE_AGENT.values(),
           "target_msgs_day_room": n_agent_room, "agent_rooms_that_day": dict(per_day_room[(a, d)]),
           "busiest_room_cell": cid(a, d, sorted(per_day_room[(a, d)], key=lambda x: (-per_day_room[(a, d)][x], -room_day_total[(x, d)], x))[0]),
           "room_day_is_new": f"{d}_{BM.slug(room)}" not in rd_old,
           "chars": len(body), "est_tokens_3p5": round(len(body) / sb.CHARS_PER_TOKEN),
           "sha256_base": hashlib.sha256(body.encode()).hexdigest(), **info}
    out["added"].append(rec)
    print(json.dumps({k: v for k, v in rec.items() if k != "labels"}))
# parity: rebuild the existing era1 cells of the same day(s) with the same call; compare to cells/ (current, fix1-8)
# and cells_v1/ (first build)
par = []
days = {d for a, d, r in added}
for a, d, room in old_set:
    if d not in days: continue
    c = cid(a, d, room)
    lines, _ = BM.build(rows_room_day[(room, d)], a, cap=None, ext=True, day=d, first_seen=FIRST)
    cur = json.load(open(os.path.join(HERE, "cells", c + ".lines.json")))["lines"]
    ndiff = sum(x != y for x, y in zip(lines, cur)) + abs(len(lines) - len(cur))
    par.append({"cell": c, "lines": len(lines), "lines_differ_vs_current_cells": ndiff})
    print("parity", par[-1])
out["parity_same_day"] = par
json.dump(out, open(os.path.join(W, "allrooms_build.json"), "w"), indent=1)
print("wrote", os.path.join(W, "allrooms_build.json"))
