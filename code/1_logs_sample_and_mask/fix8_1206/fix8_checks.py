#!/usr/bin/env python3
"""fix8 12-06 checks. Read-only on cells/, manifest.json and both staging dirs. $0. Prints counts only.
  nice -n 19 python3 fix8_checks.py default   -> checks A-H on cells_fix8_staging/ (needs fix8_rescan.py output)
  nice -n 19 python3 fix8_checks.py preflight -> check H only (needs fix8_rekey.py output)
Each check prints what it EXAMINED and what it found, and ends PASS or FAIL. Every check can fail: the same detector run
on cells/ (pre) finds > 0 where the check needs 0 (printed beside it)."""
import collections, csv, hashlib, json, os, pickle, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fix8_creds as FC  # noqa: E402
import fix8_build as B  # noqa: E402
import secret_scrub as S  # noqa: E402
PRIV = os.environ.get("FIX8_PRIV_ROOT", "PRIVATE_SCRATCH")
ST = f"{HERE}/cells_fix8_staging"
csv.field_size_limit(10 ** 9)
RESULTS = []
# Places (room-day, line) that were read by hand: "cred_fp" = a credential hit that is not one, "word_fp" = an ordinary word,
# "alias_real" = an ordinary word the masker had wrongly replaced.
# WITHHELD: the places that ran are not in this repo (they point into access-gated chat). To supply them, set
# FIX8_PLACES_FILE to a local file kept OUTSIDE the repo, one place per line: kind, room_day, line_idx, split by tabs.
# If it is not set, all three sets are empty: on the real logs, F1 and F3 would count the first two kinds as real hits, and
# F2 would fail because it needs alias_real > 0 before the fix.
PLACES = {"cred_fp": set(), "word_fp": set(), "alias_real": set()}
if os.environ.get("FIX8_PLACES_FILE"):
    with open(os.environ["FIX8_PLACES_FILE"], encoding="utf-8") as _fh:
        for _l in _fh:
            if _l.strip():
                _k, _rd, _li = _l.rstrip("\n").split("\t")[:3]; PLACES[_k].add((_rd, _li))


def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def verdict(name, ok, msg):
    RESULTS.append((name, ok)); print(f"{name}: {'PASS' if ok else 'FAIL'} -- {msg}", flush=True)


def load_dir(d, ids):
    return {k: json.load(open(f"{d}/{k}.lines.json")) for k in ids}


def struct_checks(stdir, staged_manifest, base_dir, base_manifest_path, ledger_rows, changed_file, label):
    """A (lines vs ledger), B (.txt == lines), C (hashes + staged manifest), D (cells/ + manifest.json untouched)."""
    MB = json.load(open(base_manifest_path))["cells"]; MS = json.load(open(staged_manifest))["cells"]; ids = sorted(MB)
    base = load_dir(base_dir, ids); stg = load_dir(stdir, ids)
    # A: ledger
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in ledger_rows: by[r["cell_id"]][int(r["line_idx"])].append(r)
    n_lines = n_edit_lines = n_ident = n_edits = 0; bad = []
    for k in ids:
        o, n = base[k], stg[k]
        if {x: o[x] for x in o if x != "lines"} != {x: n[x] for x in n if x != "lines"}: bad.append((k, "non-line fields")); continue
        if len(o["lines"]) != len(n["lines"]): bad.append((k, "line count")); continue
        for i, (a, b) in enumerate(zip(o["lines"], n["lines"])):
            n_lines += 1
            es = by[k].get(i)
            if not es:
                if a == b: n_ident += 1
                else: bad.append((k, i, "changed line not in ledger"))
                continue
            n_edit_lines += 1; t = a
            for e in sorted(es, key=lambda e: int(e["start"]), reverse=True):
                s0, e0 = int(e["start"]), int(e["end"]); n_edits += 1
                if sha(a[s0:e0]) != e["before_sha256"]: bad.append((k, i, "before sha")); break
                t = t[:s0] + e["after"].replace("⏎", "\n") + t[e0:]
            if t != b: bad.append((k, i, "replay != staged line"))
    ledger_lines = sum(len(v) for v in by.values())
    verdict(f"A[{label}] ledger", not bad and n_edit_lines == ledger_lines,
            f"examined {n_lines} lines in {len(ids)} cells; ledger: {n_edits} edits on {ledger_lines} lines; replay == staged on "
            f"{n_edit_lines - len([b for b in bad if len(b) == 3])} of {n_edit_lines}; unedited lines byte-identical to base: "
            f"{n_ident} of {n_lines - n_edit_lines}; problems {len(bad)} {bad[:5]}")
    # B: .txt == joined lines
    badb = [k for k in ids if open(f"{stdir}/{k}.txt", encoding="utf-8").read() != "\n\n".join(stg[k]["lines"])]
    verdict(f"B[{label}] txt==lines", not badb, f"examined {len(ids)} cells; .txt != joined .lines.json: {len(badb)} {badb[:5]}")
    # C: hashes and staged manifest
    hs = {k: sha(open(f"{stdir}/{k}.txt", "rb").read()) for k in ids}
    badc = [k for k in ids if hs[k] != MS[k]["sha256"]]
    changed = sorted(k for k in ids if hs[k] != MB[k]["sha256"])
    listed = sorted(l.strip() for l in open(changed_file) if l.strip())
    in_ledger = sorted({r["cell_id"] for r in ledger_rows})   # not sorted(by): by[k] lookups above add every cell
    unchanged_same = all(MS[k] == MB[k] for k in ids if k not in changed)
    chars_ok = all(MS[k]["chars"] == len(open(f"{stdir}/{k}.txt", encoding="utf-8").read()) for k in changed)
    verdict(f"C[{label}] hashes", not badc and changed == listed == in_ledger and unchanged_same and chars_ok and len(MS) == 935,
            f"examined {len(ids)} staged cells: sha256 == staged manifest {len(ids) - len(badc)}/{len(ids)}; cells differing from base "
            f"{len(changed)}; == changed list ({len(listed)}) and == ledger cells ({len(in_ledger)}): {changed == listed == in_ledger}; "
            f"unchanged cells' manifest entries identical to base: {unchanged_same}; chars recomputed: {chars_ok}")
    return changed


def untouched():
    M = json.load(open(f"{SRC}/manifest.json"))["cells"]
    ok_m = sha(open(f"{SRC}/manifest.json", "rb").read()).startswith(B.MANIFEST_SHA)
    bad = [k for k, v in M.items() if sha(open(f"{SRC}/cells/{k}.txt", "rb").read()) != v["sha256"]]
    verdict("D untouched", ok_m and not bad, f"manifest.json sha256 still {B.MANIFEST_SHA}…: {ok_m}; cells/ hashes == manifest.json: "
            f"{len(M) - len(bad)}/{len(M)}")


def cred_checks():
    M = json.load(open(f"{SRC}/manifest.json"))["cells"]; ids = sorted(M)
    base = load_dir(f"{SRC}/cells", ids); stg = load_dir(ST, ids)
    pre = collections.Counter(); post = collections.Counter(); vals = set()
    for k in ids:
        for l in base[k]["lines"]:
            for s, e, d in FC.find(l, B.cred_skip): pre[d] += 1; vals.add(l[s:e])
        for l in stg[k]["lines"]:
            for s, e, d in FC.find(l, B.cred_skip): post[d] += 1
    vals = {v for v in vals if len(v) >= 6}
    rx = re.compile("|".join(re.escape(v) for v in sorted(vals, key=len, reverse=True)))
    occ_pre = sum(len(rx.findall("\n".join(base[k]["lines"]))) for k in ids)
    # E2 exceptions, read in context: (cell, value sha10) -> reason. Substring hits only; whole-token uses are redacted.
    # WITHHELD: the one entry that ran is not in this repo (it points into an access-gated chat log). It was a public demo
    # default, not a secret. With the set empty, this check would count that one occurrence as a failure on the real logs.
    E2_OK = {}
    occ_post = 0; occ_ok = 0
    for k in ids:
        for m in rx.finditer("\n".join(stg[k]["lines"])):
            if (k, sha(m.group(0))[:10]) in E2_OK: occ_ok += 1
            else: occ_post += 1
    verdict("E1 credential detectors on staging", sum(post.values()) == 0 and sum(pre.values()) > 0,
            f"examined {len(ids)} cells; detector spans (minus {len(B.CRED_FP)} reviewed FP values): cells/ {sum(pre.values())} "
            f"{dict(pre)}; staging {sum(post.values())} {dict(post)}")
    verdict("E2 redacted values anywhere in staging", occ_post == 0 and occ_pre > 0,
            f"{len(vals)} distinct redacted values (len >= 6): substring occurrences cells/ {occ_pre}, staging {occ_post} "
            f"(+{occ_ok} listed exception: {list(E2_OK.values())})")
    # E3: no harvested secret in any file fix8 wrote to the shared folder (cell dirs excluded: checked above)
    sec = set()
    for k in ids:
        for l in base[k]["lines"]: sec |= S.harvest(l)
    import census_scrub as CS
    sec = {v for v in sec if sha(v) not in CS.FP_SHA and sha(v)[:10] not in B.CRED_FP} | vals
    rxs = re.compile("|".join(re.escape(v) for v in sorted(sec, key=len, reverse=True)))
    files = []; hits = 0
    for root, dirs, fs in os.walk(HERE):
        dirs[:] = [d for d in dirs if not d.startswith("cells_") and d != "__pycache__"]
        for f in fs:
            p = os.path.join(root, f)
            t = open(p, encoding="utf-8", errors="replace").read(); n = len(rxs.findall(t)) + len(rxs.findall(t.replace("⏎", "\n")))
            files.append(f); hits += n
    for p in (f"{SRC}/fix8_census_1206/census.tsv", f"{SRC}/fix8_census_1206/README.txt", f"{SRC}/fix8_census_1206/summary.txt"):
        t = open(p, encoding="utf-8").read(); hits += len(rxs.findall(t)); files.append(os.path.relpath(p, SRC))
    verdict("E3 secrets in written files", hits == 0, f"{len(sec)} secret values (harvested + redacted); examined {len(files)} files "
            f"in fix8_1206/ (cell dirs excluded) + census README/summary/tsv; hits {hits}")


# ---------------------------------------------------------------- census re-scan classification
def read_census(p):
    rows = list(csv.reader(open(p, encoding="utf-8", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE))
    H = rows[0]; return [dict(zip(H, r)) for r in rows[1:]]


PRODUCT_WORDS = None   # (cell, line_idx) -> words fix8 restored as product names (ledger sub glued_product)


def product_words():
    global PRODUCT_WORDS
    if PRODUCT_WORDS is None:
        PRODUCT_WORDS = collections.defaultdict(set)
        for r in csv.DictReader(open(f"{HERE}/fix8_edits_1206.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
            if r["sub"] == "glued_product" and r["note"].startswith("restore "):
                PRODUCT_WORDS[(r["cell_id"], r["line_idx"])].add(r["note"][8:])
    return PRODUCT_WORDS


def real_kind(r):
    """-> 'real' | 'fp:<reason>' | 'left:<reason>' for classes 1, 3, 4 (census README reading, Era-1)."""
    c, sub, m = r["class"], r["sub"], r["match"]
    if c == "1":
        if sub == "kw_candidate" and (r["room_day"], r["line_idx"]) in PLACES["cred_fp"]: return "fp:not a credential (census FP)"
        return "real"
    if c == "3":
        if sub == "google_word": return "fp:Google Docs/Forms/accounts (census: counted only)"
        if sub == "family_slug" and m.lower() == "codex": return "left:codex tool (Codex CLI/backend); not in fix8 brief"
        if sub == "family_word" and m in ("HAIKU",): return "fp:the poem form (census FP)"
        if sub == "family_word" and m == "Codex": return "left:Codex CLI (tool) / The Codex (a book)"
        if sub in ("family_word", "family_slug") and any(m in w for w in product_words().get((r["cell"], r["line_idx"]), ())):
            return "left:product name restored as the source had it (ChatGPT/GPTQ/GPTBot/ClaudeBot)"
        if sub == "slug_ver" and m == "G52": return "fp:game number (census FP)"
        if sub == "family_slug" and m == "fable" and (r["room_day"], r["line_idx"]) in PLACES["word_fp"]:
            return "fp:ordinary word restored by fix8"
        if sub == "self_ver" and m == "as 5.4": return "fp:section number (census FP)"
        if sub == "glued_agent_ref": return "fp"
        return "real"
    if c == "4":
        if sub == "cjk_text": return "left:CJK text (census: weak alone); not in fix8 brief"
        if sub == "origin_lab": return "fp:generic 'my architecture/context window' (census FP)"
        if sub in ("name_self", "origin_lang"): return "left:content, not a name (out of scope)"
        return "real"
    return "n/a"


def census_checks():
    pre = read_census(f"{SRC}/fix8_census_1206/census.tsv"); post = read_census(f"{HERE}/census_post_fix8.tsv")
    for cls in ("1", "3", "4"):
        for scope in ("era1", "all"):
            def cnt(rows):
                c = collections.Counter()
                for r in rows:
                    if r["class"] != cls or (scope == "era1" and r["era1"] != "1"): continue
                    c[real_kind(r)] += 1
                return c
            a, b = cnt(pre), cnt(post)
            gate = cls != "4" and (scope == "era1" or cls == "1")   # class 4: report only (no content edits, scope 12-06)
            ok = (b["real"] == 0 and a["real"] > 0) if gate else True
            subs_post = collections.Counter(r["sub"] for r in post if r["class"] == cls and (scope == "all" or r["era1"] == "1") and real_kind(r) == "real")
            verdict(f"F{cls}[{scope}] census class {cls} real hits" + ("" if gate else (" (report only: content left by scope)" if cls == "4" else " (report only: gem25 hits never read)")), ok,
                    f"pre {a['real']} -> post {b['real']} {dict(subs_post)}; non-real kept: " +
                    "; ".join(f"{k} {a[k]}->{b[k]}" for k in sorted(set(a) | set(b)) if k != "real"))
    # class 2
    def c2(rows, scope):
        c = collections.Counter()
        for r in rows:
            if r["class"] != "2" or (scope == "era1" and r["era1"] != "1"): continue
            sub = r["sub"]
            if sub == "alias_ordinary_word":
                key = (r["room_day"], r["line_idx"])
                sub = "alias_real" if key in PLACES["alias_real"] else (
                    "alias_fp_names" if r["era1"] == "1" else "alias_gem25_unread")
            c[sub] += 1
        return c
    for scope in ("era1", "all"):
        a, b = c2(pre, scope), c2(post, scope)
        need = ("glued_ordinary", "glued_product", "alias_real")
        ok = all(b[k] == 0 for k in need) and all(a[k] > 0 for k in need)
        verdict(f"F2[{scope}] class-2 scars", ok, "; ".join(f"{k} {a[k]}->{b[k]}" for k in sorted(set(a) | set(b))))
    # alignment coverage: lines unaligned after fix8 but aligned before must be fix8-edited lines, and every pre scar on
    # them must sit under a fix8 edit
    fpre = {(c, i) for c, i, _ in pickle.load(open(f"{PRIV}/pre/diff_fail.pkl", "rb"))}
    fpost = {(c, i) for c, i, _ in pickle.load(open(f"{PRIV}/post/diff_fail.pkl", "rb"))}
    led = collections.defaultdict(list)
    for r in csv.DictReader(open(f"{HERE}/fix8_edits_1206.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
        led[(r["cell_id"], int(r["line_idx"]))].append((int(r["start"]), int(r["end"])))
    new = fpost - fpre; not_edited = [x for x in new if x not in led]
    diffs = pickle.load(open(f"{PRIV}/pre/diffs.pkl", "rb")); PFX = re.compile(r'^\[\d\d:\d\d\] ([^:]+?): ')
    cache = pickle.load(open(f"{PRIV}/pre/cache.pkl", "rb"))
    uncovered = 0; scars_on_new = 0
    for c, i, spk, ow, nw, pos, tok, orig in diffs:
        if (c, i) not in new or tok.startswith("[REDACTED"): continue
        sub = B.classify_glued(nw, tok, orig)[0]
        if sub not in ("glued_ordinary", "glued_product"): continue
        scars_on_new += 1
        ts = PFX.match(cache[c]["lines"][i]).end() + pos + nw.find(tok)
        if not any(s <= ts < e for s, e in led[(c, i)]): uncovered += 1
    verdict("G alignment coverage", not not_edited and uncovered == 0,
            f"unaligned lines pre {len(fpre)}, post {len(fpost)}; newly unaligned {len(new)} (all fix8-edited: {not not_edited}); "
            f"newly aligned {len(fpre - fpost)}; glued scars on newly unaligned lines {scars_on_new}, not under a fix8 edit {uncovered}")


def preflight_checks():
    M = json.load(open(f"{HERE}/manifest_fix8_staging.json"))["cells"]
    code = ("import sys,json; sys.path.insert(0,%r); import leak_scan as L; "
            "M=json.load(open(%r))['cells']; E=sorted(k for k,v in M.items() if 'era1' in v['sets']); "
            "n,h,ex=L.preflight(E, cells_dir=%r, manifest=%r, reviewed=%s); print('RESULT', %r, len(E), n, json.dumps(h, sort_keys=True))")
    env = dict(os.environ); env.pop("LEAK_REVIEWED", None); procs = []
    for tag, rv in (("DEFAULT", "None"), ("REVIEWED", repr(f"{HERE}/leak_reviewed_fix8_1206.tsv"))):
        B.wait_load()
        procs.append((tag, subprocess.Popen(["nice", "-n", "19", sys.executable, "-c",
                                             code % (SRC, f"{HERE}/manifest_fix8_staging.json", ST, f"{HERE}/manifest_fix8_staging.json", rv, tag)],
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=SRC, env=env)))
    res = {}
    for tag, p in procs:
        out = p.communicate()[0]
        for l in out.splitlines():
            if l.startswith("RESULT"): _, t, n, nb, h = l.split(" ", 4); res[t] = (int(nb), json.loads(h))
    open(f"{HERE}/preflight_fix8_1206.out", "w").write(json.dumps(res, indent=1) + "\n")
    fix7 = {"DEFAULT": 413, "REVIEWED": 0}
    ok = res.get("REVIEWED", (None,))[0] == 0
    verdict("H leak preflight (fix7 check c) on staging", ok,
            f"Era-1 599: DEFAULT blocking {res.get('DEFAULT', (None,))[0]} {res.get('DEFAULT', (None, {}))[1]} (fix7 on cells/: "
            f"{fix7['DEFAULT']}); REVIEWED (leak_reviewed_fix8_1206.tsv = fix7 list re-keyed + restored-word FALSE) blocking "
            f"{res.get('REVIEWED', (None,))[0]} (fix7: 0) {res.get('REVIEWED', (None, {}))[1]}")
    r = subprocess.run([sys.executable, f"{SRC}/fix6_1206/scan_headers.py", ST], capture_output=True, text=True)
    first = (r.stdout.splitlines() or ["?"])[0]
    verdict("H2 header rescan on staging", first == "0 withX 0", f"scan_headers.py: {first}")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "default"
    B.wait_load()
    if which == "default":
        led = list(csv.DictReader(open(f"{HERE}/fix8_edits_1206.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
        struct_checks(ST, f"{HERE}/manifest_fix8_staging.json", f"{SRC}/cells", f"{SRC}/manifest.json", led,
                      f"{HERE}/changed_cells_fix8_1206.txt", "default")
        untouched(); cred_checks(); census_checks(); preflight_checks()
    elif which == "preflight":
        preflight_checks()
    print("ALL PASS" if all(ok for _, ok in RESULTS) else "SOME CHECK FAILED: " + ", ".join(n for n, ok in RESULTS if not ok))
