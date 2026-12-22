#!/usr/bin/env python3
"""fix8 re-scan (2026-12-06). Read-only on every cell dir. $0. Runs the fix8 census detectors
(fix8_census_1206/census.py, unchanged) on a staged cell dir.
  FIX8_CELLS=<dir> FIX8_MANIFEST=<json> CENSUS_SCRATCH=<private dir> nice -n 19 python3 fix8_rescan.py
Steps: (1) aligned cache of <dir> against the raw room-day messages (same as fix8_census_1206/load.py, cell dir as a
parameter); (2) alignment of mask tokens (same as align.py, plus the fix8 neutral tokens [product] and [credential], so
lines holding them still align); (3) census.py classes 1-5 -> <scratch>/census_post.tsv (private: raw-derived text);
(4) a scrubbed, separator-clean copy -> fix8_1206/census_post_fix8.tsv."""
import collections, gzip, json, os, pickle, re, signal, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PROJ = os.path.dirname(HERE); CEN = os.path.join(PROJ, "fix8_census_1206")
sys.path.insert(0, os.path.join(PROJ, "vendor")); sys.path.insert(0, HERE)
from common import AG as AG_TSV, ROOMS as ROOMS_TSV  # noqa
import secret_scrub as S  # noqa
CELLS = os.environ["FIX8_CELLS"]; MAN = os.environ["FIX8_MANIFEST"]; SP = os.environ["CENSUS_SCRATCH"]
NUDGE = 'This is an automated nudge'
os.makedirs(SP, exist_ok=True)


def build_cache():
    D = os.path.join(PROJ, "data")
    AID = {json.loads(l)["id"]: json.loads(l)["name"] for l in gzip.open(D + "/agents.jsonl.gz", "rt")}; AID.update(AG_TSV)
    ROOMS = {json.loads(l)["id"]: json.loads(l)["name"] for l in gzip.open(D + "/chat_rooms.jsonl.gz", "rt")}; ROOMS.update(ROOMS_TSV)
    rows = []
    for l in gzip.open(D + "/chat_messages.jsonl.gz", "rt"):
        r = json.loads(l)
        if r["speaker_type"] == "agent": who = AID.get(r["agent_speaker_id"], r["agent_speaker_id"])
        else:
            if r.get("has_been_approved") is False: continue
            who = "HUMAN"
        rows.append((r["created_at"], ROOMS.get(r["room_id"], r["room_id"]), r["speaker_type"], who, r["content"] or ""))
    rows.sort()
    rrd = collections.defaultdict(list)
    for r in rows:
        if r[3] == "HUMAN" and NUDGE in r[4]: continue
        rrd[(r[1], r[0][:10])].append(r)
    man = json.load(open(MAN))["cells"]; cells = {}
    for c, v in man.items():
        LJ = json.load(open(os.path.join(CELLS, c + ".lines.json")))
        raw = rrd[(v["room"], v["day"])]
        assert len(raw) == len(LJ["lines"]), c
        cells[c] = {"meta": v, "lines": LJ["lines"], "is_target": LJ["is_target"], "raw": [(r[3], r[4]) for r in raw]}
    pickle.dump(cells, open(os.path.join(SP, "cache.pkl"), "wb"))
    return cells


class TO(Exception): pass


def _h(*a): raise TO()


def align(cells):
    PFX = re.compile(r'^\[\d\d:\d\d\] ([^:]+?): ', re.S)
    MT = re.compile(r'\[model\]|\[lab\]|\[product\]|\[credential\]|Agent [A-Z]{1,2}(?![A-Za-z])|agent-[a-z]{1,2}(?![a-z])|model|\[REDACTED[^\]]*\]')
    signal.signal(signal.SIGALRM, _h)
    out = []; fail = []
    for c, v in cells.items():
        for i, (l, (who, raw)) in enumerate(zip(v["lines"], v["raw"])):
            m = PFX.match(l); spk = m.group(1); body = l[m.end():]
            if body == raw: continue
            toks = list(MT.finditer(body))
            if not toks: fail.append((c, i, "notok")); continue
            chunks = []; prev = 0
            for t in toks: chunks.append(body[prev:t.start()]); prev = t.end()
            chunks.append(body[prev:])
            pat = "^" + "(.*?)".join(re.escape(x) for x in chunks) + "$"
            try:
                signal.alarm(5); mm = re.match(pat, raw, re.S); signal.alarm(0)
            except TO:
                fail.append((c, i, "timeout")); continue
            except RecursionError:
                signal.alarm(0); fail.append((c, i, "recursion")); continue
            if not mm: fail.append((c, i, "nomatch")); continue
            for k, t in enumerate(toks):
                orig = mm.group(k + 1)
                if orig == t.group(0): continue
                L = re.search(r'[A-Za-z0-9_]*$', body[:t.start()]).group(0)
                R = re.match(r'[A-Za-z0-9_]*', body[t.end():]).group(0)
                out.append((c, i, spk, L + orig + R, L + t.group(0) + R, t.start() - len(L), t.group(0), orig))
    pickle.dump(out, open(os.path.join(SP, "diffs.pkl"), "wb")); pickle.dump(fail, open(os.path.join(SP, "diff_fail.pkl"), "wb"))
    print("replacements", len(out), "unaligned lines", len(fail), dict(collections.Counter(f[2] for f in fail)), flush=True)


if __name__ == "__main__":
    cells = build_cache(); print("cache", len(cells), flush=True)
    align(cells)
    priv = os.path.join(SP, "census_post.tsv")
    env = dict(os.environ, CENSUS_OUT=priv)
    r = subprocess.run(["nice", "-n", "19", sys.executable, os.path.join(CEN, "census.py"), "1", "2", "3", "4", "5"], env=env,
                       capture_output=True, text=True)
    print(r.stdout.strip(), r.stderr.strip()[-500:])
    # scrubbed, separator-clean copy for the shared folder (match/orig/excerpt scrubbed; orig of a [credential] diff never kept)
    BAD = re.compile('[\t\n\r\u2028\u2029\x0b\x0c\x1c\x1d\x1e\x85]')
    phys = open(priv, encoding="utf-8").read().split("\n")
    out = [phys[0]]; rows = []; acc = None
    for p_ in phys[1:]:   # a raw newline inside a field splits a row: re-join until 15 fields
        acc = p_ if acc is None else acc + " " + p_
        if acc.count("\t") >= 14: rows.append(acc); acc = None
    assert acc in (None, ""), "unterminated row"
    # known secret values (credential spans + harvest over cells/, minus reviewed FPs) are masked wherever they appear
    import fix8_creds as FC, fix8_build as B  # noqa
    vals = set()
    M0 = json.load(open(os.path.join(PROJ, "manifest.json")))["cells"]
    for c in M0:
        for l in json.load(open(os.path.join(PROJ, "cells", c + ".lines.json")))["lines"]:
            vals |= {l[s:e] for s, e, d in FC.find(l, B.cred_skip)} | {v for v in S.harvest(l) if B.sha(v)[:10] not in B.CRED_FP}
    KRX = S.known_rx(vals)
    for r_ in rows:
        f = r_.split("\t"); assert len(f) == 15
        f = [BAD.sub(" ", S.mask_known(S.scrub(x), KRX)) if j in (11, 12, 14) else BAD.sub(" ", x) for j, x in enumerate(f)]
        out.append("\t".join(f))
    dst = os.environ.get("FIX8_CENSUS_SHARED", os.path.join(HERE, "census_post_fix8.tsv"))
    with open(dst, "w", encoding="utf-8") as fh: fh.write("\n".join(out) + "\n")
    print("rows", len(out) - 1, "->", dst)
