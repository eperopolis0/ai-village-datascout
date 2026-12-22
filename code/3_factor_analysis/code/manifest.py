#!/usr/bin/env python3
"""Write OUT/manifest.tsv: one row per output file the chain wrote, plus one row per MANUAL output
(code/manual.tsv, an optional list of hand-made outputs: columns output, what_a_human_or_agent_must_do; not in this repo).
Columns: output, status, data_version, input_sha256 (sha256 of '<cattell raw sha>:<ipip raw sha>'), script,
script_sha256, output_sha256, bytes, built_utc, note. Status comes from OUT/status/*.tsv (OK, THIN, DRAFT,
SKIPPED_NO_DATA, FAILED...); a file with no status row is OK (a by-product of a step that reported OK).
FRESHNESS CHECK: python3 manifest.py --check OUT EXPORT_DIR  -> exit 1 if the export's raw files no longer match the
input_sha256 the outputs were built from (= every output in OUT is stale)."""
import csv, datetime, glob, hashlib, os, sys
import vlib as V

HERE = os.path.dirname(os.path.abspath(__file__))
STEP = {"s1": "s1_matrix.py", "s2_": "s2_factor.py", "s3_": "s3_side.py", "figs_": "s4_figs.py", "text": "s5_text.py",
        "internal": "s5_text.py"}


def input_sha(ex):
    f = V.export_files(ex)
    return hashlib.sha256(f"{V.sha256(f['cattell'])}:{V.sha256(f['ipip'])}".encode()).hexdigest()


if sys.argv[1] == "--check":
    OUT, EX = sys.argv[2], sys.argv[3]
    rows = list(csv.DictReader(open(os.path.join(OUT, "manifest.tsv")), delimiter="\t"))
    built = {r["input_sha256"] for r in rows if r["input_sha256"]}
    now = input_sha(EX)
    print(f"export now {now[:12]}; outputs built from {sorted(x[:12] for x in built)}")
    sys.exit(0 if built == {now} else 1)

OUT, EX, LABEL = sys.argv[1], sys.argv[2], sys.argv[3]
ins = input_sha(EX)
stat = {}          # (output dir, file name) -> (status, note); status/<step>.tsv names its step
DIR_OF = lambda step: ("figs_" + step[3:]) if step.startswith("s4_") else step
thin = False
for p in glob.glob(os.path.join(OUT, "status", "*.tsv")):
    step = os.path.basename(p)[:-4]
    for r in csv.DictReader(open(p), delimiter="\t"):
        name = os.path.basename(r["output"].split()[0])
        d = ("text" if not name.startswith("q2") else "internal") if step == "s5" else DIR_OF(step)
        if r["output"].startswith("internal/"): d = "internal"
        stat[(d, name)] = (r["status"], r["note"])
        thin |= (step == "s1" and r["status"] == "THIN")
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
rows = []
for root, _, fs in os.walk(OUT):
    rel = os.path.relpath(root, OUT)
    if rel.startswith("status") or rel.startswith("_"): continue
    top = rel.split(os.sep)[0]
    script = next((v for k, v in STEP.items() if top == k or (k.endswith("_") and top.startswith(k))), "")
    if not script: continue
    for f in sorted(fs):
        p = os.path.join(root, f); s, note = stat.get((top, f), ("OK", ""))
        if f.endswith("-400px.png"): s, note = stat.get((top, f.replace("-400px", "")), (s, note)); note = "400 px check copy"
        if s == "OK" and thin: s = "OK_ON_THIN_DATA"
        rows.append((os.path.relpath(p, OUT), s, LABEL, ins, f"code/{script}", V.sha256(os.path.join(HERE, script)),
                     V.sha256(p), os.path.getsize(p), now, note))
# step-level rows that wrote no file (FAILED_THIN etc.)
written = {(r[0].split(os.sep)[0], os.path.basename(r[0])) for r in rows}
for (d, k), (s, note) in sorted(stat.items()):
    if (d, k) not in written and s not in ("OK", "DRAFT"):
        rows.append((f"{d}/{k}", s, LABEL, ins, "", "", "", "", now, note))
MAN = os.path.join(HERE, "manual.tsv")
for r in (csv.DictReader(open(MAN), delimiter="\t") if os.path.exists(MAN) else []):
    rows.append((r["output"], "MANUAL", LABEL, ins, "", "", "", "", now, r["what_a_human_or_agent_must_do"]))
V.write_tsv(os.path.join(OUT, "manifest.tsv"), ["output", "status", "data_version", "input_sha256", "script",
                                                "script_sha256", "output_sha256", "bytes", "built_utc", "note"], rows)
c = {}
for r in rows: c[r[1]] = c.get(r[1], 0) + 1
print(f"manifest: {len(rows)} rows " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
