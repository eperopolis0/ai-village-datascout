#!/usr/bin/env python3
"""fix8 12-06 STAGE ONLY. $0, no model calls. Never touches cells/ or manifest.json.

  nice -n 19 python3 fix8_build.py      -> fix8_1206/cells_fix8_staging/ (all 935 cells) + ledger + staged manifest

Scope: hide names, leave content alone. That means: redact credentials; undo masker damage
(restore the source words); mask short forms / bare versions that ARE model names. No content edits (class 4 dropped), no new
placeholders (products restored, not replaced), no TYPO, no KIMI_DROP.

Edits, each one logged in fix8_edits_1206.tsv with line offsets in the CURRENT cells/ line; per line, edits must not
overlap; applied right to left; every 'before' is asserted against cells/ (sha256 in the ledger).
  C1 credentials (all 935): fix8_creds.find() spans minus reviewed false-positive VALUES (CRED_FP, a withheld list),
     plus every whole-token re-occurrence of a redacted value anywhere, plus '"<pw>" and (also) "<pw2>"' tails
     -> "[credential]". Ledger 'before' shows first 4 chars + length and the sha256 only.
  C2 masker scars (census alignment, private pre/diffs.pkl), all 935: glued_ordinary and glued_product -> the source
     letters the masker cut (octopus, Canopus, Geminids, ngrok, sonnets, video4, ... ChatGPT, GPTQ, GPTBot, ClaudeBot);
     alias_ordinary_word: one ordinary word the masker had replaced (a withheld rule, see RULES). Gem25-only alias
     candidates were never read: left.
  C2H one two-word phrase the masker had replaced -> the source words, every cell (a withheld rule, see RULES).
  C3 short forms / bare versions that are model names (Era-1 lines from census class 3): targeted RULES below (withheld).
"""
import argparse, collections, csv, hashlib, json, os, pickle, re, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fix8_creds as FC  # noqa: E402
import secret_scrub as S  # noqa: E402
PRIV = os.environ.get("FIX8_PRIV", "PRIVATE_SCRATCH/pre")
ST = f"{HERE}/cells_fix8_staging"
MANIFEST_SHA = "9c44d5921296c99a"
PFX = re.compile(r'^\[\d\d:\d\d\] ([^:]+?): ')
LBL = r'(?:Agent [A-Z]{1,2}|agent-[a-z]{1,2}|\[model\])'


def wait_load(limit=8.0):
    while float(open("/proc/loadavg").read().split()[0]) > limit:
        print("load > 8, waiting 30 s", flush=True); time.sleep(30)


SEPS = re.compile('[\t\r\u2028\u2029\x0b\x0c\x1c\x1d\x1e\x85]')


def clean(x):
    """TSV field: no tabs or line separators (newline shown as the glyph)."""
    return SEPS.sub(" ", str(x)).replace("\n", "⏎")


def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


# ---------------------------------------------------------------- C1: reviewed false-positive credential VALUES
# WITHHELD: the 15 values that were read and passed as not credentials are not in this repo (they come from private logs).
# To supply such a list, set CRED_FP_FILE to a local file kept OUTSIDE the repo: one value per line, first 10 characters
# of its sha256; anything after a space is a note. If it is not set, the set is empty and nothing is passed.
CRED_FP = set()
if os.environ.get("CRED_FP_FILE"):
    with open(os.environ["CRED_FP_FILE"]) as _fh:
        CRED_FP = {_l.split()[0] for _l in _fh if _l.strip()}


def cred_skip(l, s, e, k): return sha(l[s:e])[:10] in CRED_FP


# ---------------------------------------------------------------- C3/C4/C2H targeted rules
# (tag, cls, sub, room_day, line_idx, regex, replacement, referent) ; replacement may use {lab} = label of referent in this
# cell, or "[model]" when the referent has no label in the cell. Every rule must match in every cell of its room-day
# (asserted), except in cells where an earlier pass already masked the spot: then the 9th field ('already' regex) must
# match there instead (asserted).
# WITHHELD: the 27 rules that ran are not in this repo, because they quote chat from an access-gated dataset and give the
# place of each quote. The table is empty here, so this step runs but makes none of those 27 targeted edits.
RULES = []

# ---------------------------------------------------------------- C2 classification (copied from census.py c2)
ORDINARY = {"octopus", "Octopus", "AvailableOctopus", "bearsharktopus", "Bearsharktopus", "BEARSHARKTOPUS", "bearsharktopusdev",
            "Canopus", "Geminids", "activeTopUsers", "ngrok", "sonnets", "Sonnets", "Ollama", "LocalLLaMA", "DecisiveLlama",
            "NavalLlama", "Philanthropic", "Hakimi", "Claudette", "opuses", "video4", "demo4", "CO4", "GPT4TS"}
PRODUCT = {"ChatGPT", "chatgpt", "chatGPT", "AutoGPT", "autogpt", "GPTQ", "gptme", "GPTBot", "ClaudeBot", "DevOpsGPT", "nanoGPT",
           "SliceGPT", "ShortGPT", "MetaGPT", "AgentGPT", "HuggingGPT", "HuatuoGPT", "TimeGPT", "AnomalyGPT", "PrismGPT",
           "TaramandalGPT", "QuitGPT", "claudeai", "gpt4telegrambot", "SpaceXAI"}


def classify_glued(nw, tok, orig):
    k = nw.find(tok)
    Lm = re.search(r'[A-Za-z]*$', nw[:k]).group(0); Rm = re.match(r'[A-Za-z]*', nw[k + len(tok):]).group(0)
    if not (Lm or Rm): return None, Lm, Rm, k
    if not (re.fullmatch(r'[A-Za-z]+', orig) or re.fullmatch(r'[oO]\d|\d[oO]', orig)): return None, Lm, Rm, k
    word = Lm + orig + Rm
    if word in ORDINARY or (orig in ("o4", "O4") and not re.search(r'(?i)gpt|o4-?mini', word)): return "glued_ordinary", Lm, Rm, k
    if word in PRODUCT: return "glued_product", Lm, Rm, k
    return "glued_agent_ref", Lm, Rm, k


def build(args):
    wait_load()
    assert sha(open(f"{SRC}/manifest.json", "rb").read()).startswith(MANIFEST_SHA), "manifest.json changed since the census"
    M = json.load(open(f"{SRC}/manifest.json"))["cells"]; assert len(M) == 935
    E1 = {k for k, v in M.items() if "era1" in v["sets"]}; assert len(E1) == 599
    LJ = {}
    for k, v in M.items():
        assert sha(open(f"{SRC}/cells/{k}.txt", "rb").read()) == v["sha256"], k
        LJ[k] = json.load(open(f"{SRC}/cells/{k}.lines.json"))
        assert open(f"{SRC}/cells/{k}.txt", encoding="utf-8").read() == "\n\n".join(LJ[k]["lines"]), k
    edits = collections.defaultdict(list)   # (cell, li) -> [dict]
    stats = collections.Counter()

    def add(c, li, s, e, after, cls, sub, rated, referent="", note=""):
        l = LJ[c]["lines"][li]
        edits[(c, li)].append(dict(cell=c, li=li, s=s, e=e, before=l[s:e], after=after, cls=cls, sub=sub, rated=int(rated),
                                   referent=referent, note=note))

    def spk(l): return PFX.match(l).group(1)

    # ---- C1 credentials
    redacted_vals = set()
    for c in M:
        for li, l in enumerate(LJ[c]["lines"]):
            for s, e, k in FC.find(l, cred_skip):
                redacted_vals.add(l[s:e])
    redacted_vals = {v for v in redacted_vals if len(v) >= 6}
    vrx = re.compile(r'(?<![A-Za-z0-9_])(?:' + "|".join(re.escape(v) for v in sorted(redacted_vals, key=len, reverse=True)) + r')(?![A-Za-z0-9_])')
    tail = re.compile(r'\[credential\]["\'`]\s*(?:,|and|or|and also)\s*["\'`]([^\s"\'`]{6,40})["\'`]')
    for c in M:
        for li, l in enumerate(LJ[c]["lines"]):
            sp = FC.find(l, cred_skip)
            sp += [(m.start(), m.end(), "value_repeat") for m in vrx.finditer(l)]
            sp = FC.merge(sp)
            # '"pw1" and also "pw2"' tails: run on the line with the first redactions applied, map offsets back
            if sp:
                tmp = l; shift = []
                for s, e, k in reversed(sp): tmp = tmp[:s] + "[credential]" + tmp[e:]
                for m in tail.finditer(tmp):
                    # offset map: count how the redactions before m.start(1) changed length
                    d = 0
                    for s, e, k in sp:
                        if s < m.start(1) - d: d += len("[credential]") - (e - s)
                    v = m.group(1)
                    if FC.S.looks_secret(v) and sha(v)[:10] not in CRED_FP:
                        s0 = m.start(1) - d; assert l[s0:s0 + len(v)] == v, (c, li)
                        shift.append((s0, s0 + len(v), "pw_tail"))
                sp = FC.merge(sp + shift)
            for s, e, k in sp:
                add(c, li, s, e, "[credential]", "C1", k, spk(l) == "Agent X", note="value " + S.mask_value(l[s:e]))
                stats[("C1", k)] += 1

    # ---- C2 masker scars from the census alignment (private cache: raw text)
    diffs = pickle.load(open(os.path.join(PRIV, "diffs.pkl"), "rb"))
    # map each diff to its exact token: align.py emits diffs in token order within a line, so walk the line's tokens
    # (same MT regex as align.py) with a pointer. nw.find(tok) is wrong when two tokens share one alphanumeric run.
    MT = re.compile(r'\[model\]|\[lab\]|Agent [A-Z]{1,2}(?![A-Za-z])|agent-[a-z]{1,2}(?![a-z])|model|\[REDACTED[^\]]*\]')
    by_line = collections.defaultdict(list)
    for d in diffs: by_line[(d[0], d[1])].append(d)
    tokpos = {}
    for (c, i), ds in by_line.items():
        l = LJ[c]["lines"][i]; b0 = PFX.match(l).end(); body = l[b0:]
        toks = [(t.start(), t.group(0), t.start() - len(re.search(r'[A-Za-z0-9_]*$', body[:t.start()]).group(0))) for t in MT.finditer(body)]
        j = 0
        for d in ds:
            while j < len(toks) and not (toks[j][1] == d[6] and toks[j][2] == d[5]): j += 1
            assert j < len(toks), (c, i, "diff not mapped to a token")
            tokpos[id(d)] = b0 + toks[j][0]; j += 1
    for d in diffs:
        c, i, sp_, ow, nw, pos, tok, orig = d
        if tok.startswith("[REDACTED"): continue
        sub, Lm, Rm, k = classify_glued(nw, tok, orig)
        if sub not in ("glued_ordinary", "glued_product"): continue
        l = LJ[c]["lines"][i]
        ts = tokpos[id(d)]; assert l[ts:ts + len(tok)] == tok, (c, i, "token")
        # letters glued on each side of THIS token, read from the line itself
        Lm = re.search(r'[A-Za-z]*$', l[:ts]).group(0); Rm = re.match(r'[A-Za-z]*', l[ts + len(tok):]).group(0)
        # both kinds: undo the masker (restore the source letters); no new placeholder
        add(c, i, ts, ts + len(tok), orig, "C2", sub, spk(l) == "Agent X", note="restore " + (Lm + orig + Rm)[:40])
        stats[("C2", sub)] += 1

    # ---- targeted rules
    rd_cells = collections.defaultdict(list)
    for k, v in M.items(): rd_cells[v["room_day"]].append(k)
    rule_counts = []
    for rule in RULES:
        tag, cls, sub, rd, li, rx, rep, ref = rule[:8]; already = rule[8] if len(rule) > 8 else None
        n_cells = 0; n_hits = 0; n_already = 0
        for c in sorted(rd_cells[rd]):
            l = LJ[c]["lines"][li]; lab = M[c]["labels"].get(ref) if ref else None
            hits = list(re.finditer(rx, l))
            if not hits:
                # allowed only where an earlier pass already masked this spot (the 'already' form must be present)
                assert already and re.search(already, l), ("rule did not match", tag, c, li)
                n_already += 1; continue
            n_cells += 1
            for m in hits:
                after = m.expand(rep) if "\\1" in rep else rep.replace("{lab}", lab or "[model]")
                rated = spk(l) == "Agent X" or (ref is not None and ref == M[c]["agent"]) or "Agent X" in m.group(0)
                add(c, li, m.start(), m.end(), after, cls, sub, rated, referent=ref or "", note=tag)
                n_hits += 1; stats[(cls, sub)] += 1
        rule_counts.append((tag, rd, li, n_cells, n_hits, n_already))

    # ---- resolve overlaps (credentials win), then apply
    if os.path.exists(ST): shutil.rmtree(ST)
    os.makedirs(ST)
    dropped = []; log = []; changed = set()
    for k in M:
        lines = list(LJ[k]["lines"])
        for li in range(len(lines)):
            es = edits.get((k, li))
            if not es: continue
            es = sorted(es, key=lambda e: (e["s"], 0 if e["cls"] == "C1" else 1))
            keep = []
            for e in es:
                if keep and e["s"] < keep[-1]["e"]:
                    if e["cls"] == "C1" and keep[-1]["cls"] != "C1": dropped.append(keep.pop())
                    elif e["before"] == keep[-1]["before"] and e["after"] == keep[-1]["after"]: continue   # duplicate
                    else: dropped.append(e); continue
                keep.append(e)
            ln = lines[li]
            for e in keep: assert ln[e["s"]:e["e"]] == e["before"]
            for e in reversed(keep): ln = ln[:e["s"]] + e["after"] + ln[e["e"]:]
            lines[li] = ln; log.extend(keep); changed.add(k)
        out = dict(LJ[k]); out["lines"] = lines
        with open(f"{ST}/{k}.lines.json", "w") as f: json.dump(out, f)
        with open(f"{ST}/{k}.txt", "w", encoding="utf-8") as f: f.write("\n\n".join(lines))
    # ledger: 'before' of a credential is never written; sha256 of every before is
    KRX = S.known_rx(redacted_vals)
    with open(f"{HERE}/fix8_edits_1206.tsv", "w") as f:
        f.write("cell_id\tline_idx\tstart\tend\tbefore\tbefore_sha256\tafter\tcontext_before\tclass\tsub\trated\treferent\tnote\n")
        for e in sorted(log, key=lambda e: (e["cell"], e["li"], e["s"])):
            l = LJ[e["cell"]]["lines"][e["li"]]
            bshow = S.mask_value(e["before"]) if e["cls"] == "C1" else S.mask_known(S.scrub(e["before"]), KRX)
            ctx = S.mask_known(S.scrub(l[max(0, e["s"] - 40):e["s"]]), KRX)
            f.write("\t".join(clean(x) for x in
                              (e["cell"], e["li"], e["s"], e["e"], bshow, sha(e["before"]), e["after"], ctx, e["cls"], e["sub"],
                               e["rated"], e["referent"], e["note"])) + "\n")
    with open(f"{HERE}/fix8_dropped_overlaps.tsv", "w") as f:
        f.write("cell_id\tline_idx\tstart\tend\tclass\tsub\tnote\n")
        for e in dropped: f.write(f"{e['cell']}\t{e['li']}\t{e['s']}\t{e['e']}\t{e['cls']}\t{e['sub']}\t{clean(S.mask_known(S.scrub(e['note']), KRX))}\n")
    open(f"{HERE}/changed_cells_fix8_1206.txt", "w").write("".join(c + "\n" for c in sorted(changed)))
    # staged manifest
    MM = json.load(open(f"{SRC}/manifest.json"))
    ncred = collections.Counter(e["cell"] for e in log if e["cls"] == "C1")
    for k in changed:
        b = open(f"{ST}/{k}.txt", "rb").read(); t = b.decode()
        v = MM["cells"][k]; v["sha256"] = sha(b); v["chars"] = len(t); v["est_tokens_3p5"] = round(len(t) / 3.5)
        v["credentials_redacted"] = v.get("credentials_redacted", 0) + ncred.get(k, 0)
    with open(f"{HERE}/manifest_fix8_staging.json", "w") as f: f.write(json.dumps(MM, indent=1))
    # summary
    with open(f"{HERE}/build_summary.txt", "w") as f:
        f.write(f"fix8 build {time.strftime('%Y-%m-%d %H:%M %Z')}: {len(log)} edits in {len({(e['cell'], e['li']) for e in log})} lines in "
                f"{len(changed)} cells (Era-1 {len(changed & E1)}, gem25-only {len(changed - E1)}); dropped overlaps {len(dropped)}\n")
        f.write(f"redacted distinct values (len>=6): {len(redacted_vals)}\n")
        byc = collections.defaultdict(lambda: [0, set(), set(), 0])
        for e in log:
            b = byc[(e["cls"], e["sub"])]; b[0] += 1; b[1].add(e["cell"]); b[2].add(e["cell"]) if e["cell"] in E1 else None; b[3] += e["rated"]
        f.write("class\tsub\tedits\tcells(all 935)\tcells(Era-1 599)\trated edits\n")
        for (cl, sb), (n, cs, ce, r) in sorted(byc.items()): f.write(f"{cl}\t{sb}\t{n}\t{len(cs)}\t{len(ce)}\t{r}\n")
        f.write("\nrule\troom_day\tline\tcells edited\thits\tcells already masked\n")
        for r in rule_counts: f.write("\t".join(map(str, r)) + "\n")
    print(open(f"{HERE}/build_summary.txt").read())


if __name__ == "__main__":
    build(None)
