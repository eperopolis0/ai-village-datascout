#!/usr/bin/env bash
# VILLAGE "THEN" CHAIN: one command rebuilds the Village-36 analysis, every figure and the text from ONE export.
# $0: reads the export only. No API calls, no network, no writes outside OUT. nice 19, at most 2 workers.
#
#   bash regen_all.sh EXPORT_DIR [OUT_DIR] [LABEL]      full rebuild (LABEL: main | main+resend | pilot | ...; auto if omitted)
#   bash regen_all.sh EXPORT_DIR OUT_DIR LABEL --figs-only   redraw figures + manifest only (after names-k4/k5.txt are added)
#   bash regen_all.sh --selftest [OUT_DIR]              synthetic export with KNOWN answers -> full chain -> checks (must pass,
#                                                       and its negative controls must fail)
#   bash regen_all.sh --check OUT_DIR EXPORT_DIR        freshness: exit 1 if OUT was built from different export bytes
#
# EXPORT_DIR: export_main.sh output (reads EXPORT_DIR/merged/{cattell,ipip}/raw.jsonl) or a plain export dir
#   ({cattell,ipip}/raw.jsonl, e.g. the pilot). After the main run: export_main.sh writes
#   CAMPAIGN_DIR/main-export; after the re-send, run export_main.sh again (same dir,
#   now merged) and run this again with LABEL main+resend into a NEW OUT dir.
# Steps: s1 matrix -> (s2 factor -> s3 side analyses -> s4 figures) x {all judges, without Haiku 4.5} -> s5 text ->
#   manifest.tsv (every output: status, data version, input sha256, script + sha256, output sha256, time) + MANUAL rows.
# Knobs: BOOT (room-day bootstrap draws, default 500), PA_ITER (default 500), K_LIST (default "4 5"), MAP_CI (boot|ar1),
#   MAXLOAD (wait while 1-min load > it, default 8), WORKERS (default 2).
# Q numbers in comments and output are items of the written analysis plan (not included). What each step applies: code/s*_*.py headers.
set -uo pipefail
if [ "${VILLAGE_THEN_NICED:-0}" != 1 ]; then export VILLAGE_THEN_NICED=1; exec nice -n 19 bash "$0" "$@"; fi
HERE=$(cd "$(dirname "$0")" && pwd); CODE=$HERE/code
C=CAMPAIGN_DIR
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 MPLBACKEND=Agg
MAXLOAD=${MAXLOAD:-8}; WORKERS=${WORKERS:-2}; [ "$WORKERS" -gt 2 ] && WORKERS=2
waitload() { while awk -v m="$MAXLOAD" '{exit !($1 > m)}' /proc/loadavg; do echo "   (load $(cut -d' ' -f1 /proc/loadavg) > $MAXLOAD, waiting 30 s)"; sleep 30; done; }
stamp() { date -u +%Y%m%dT%H%M%SZ; }

if [ "${1:-}" = --check ]; then exec python3 "$CODE/manifest.py" --check "$2" "$3"; fi

SELFTEST=0; FIGSONLY=0
if [ "${1:-}" = --selftest ]; then
  SELFTEST=1; OUT=${2:-$HERE/runs/selftest-$(stamp)}; EX=$OUT/_synth_export; LABEL=synthetic-selftest
  mkdir -p "$OUT"; python3 "$CODE/synth_export.py" "$EX" || exit 9
else
  EX=$(realpath "${1:?usage: regen_all.sh EXPORT_DIR [OUT_DIR] [LABEL]}")
  LABEL=${3:-}
  [ "${4:-}" = --figs-only ] && FIGSONLY=1
  if [ -z "$LABEL" ]; then
    LABEL=$(python3 - "$EX" <<'PY'
import json, os, sys
ex = sys.argv[1]; m = os.path.join(ex, "merged", "merge.json")
if not os.path.exists(m): print("plain-export"); sys.exit()
j = json.load(open(m))
print("synthetic" if j.get("synthetic") else "main+resend" if any(j.get(i, {}).get("jobs_from_redraw", 0) for i in ("cattell", "ipip"))
      else "main")
PY
)
  fi
  OUT=${2:-$HERE/runs/${LABEL//+/-}-$(stamp)}
  # never read a half-written export: if it lives in the campaign dir, the main (and any re-send) must have ended
  case "$EX" in $C/*)
    L=$C/village-36-main.out
    last=$(grep -E ' MAIN start/resume$| MAIN rc [0-9]+$' "$L" | tail -1)
    case "$last" in *" MAIN rc "*) ;; *) echo "REFUSED: $L shows no 'MAIN rc' after its last start (main still running?)"; exit 9;; esac
    lr=$(grep -hE 'REDRAW start/resume|REDRAW rc [0-9]+$' "$L" $C/*redraw*.out 2>/dev/null | tail -1)
    case "$lr" in *"start/resume"*) echo "REFUSED: a re-send started and shows no 'REDRAW rc' yet"; exit 9;; esac ;;
  esac
fi
mkdir -p "$OUT/status"; chmod g+rwX "$OUT" 2>/dev/null
OUT=$(realpath "$OUT")   # absolute: the script cd's into $CODE below, so a relative OUT would break
LOG=$OUT/regen.log
exec > >(tee -a "$LOG") 2>&1
echo "$(date -u +%FT%TZ) regen_all: EXPORT=$EX OUT=$OUT LABEL=$LABEL BOOT=${BOOT:-500} code sha $(cat "$CODE"/*.py "$HERE/regen_all.sh" | sha256sum | cut -c1-12)"
fail=0
run() { local name=$1 rc; shift; waitload; echo "== $name"; python3 "$@" || { rc=$?; echo "!! $name FAILED (rc $rc)"; fail=1; }; }
cd "$CODE"
if [ $FIGSONLY = 0 ]; then
  run "s1 matrix" s1_matrix.py "$EX" "$OUT"
  # s2 -> s3 -> s4 per judge set; the two judge sets run side by side (2 workers)
  # (wait on explicit pids: a bare `wait` also waits for the tee process substitution and never returns)
  pids=()
  for JS in all nohaiku; do
    ( run "s2 factor $JS" s2_factor.py "$OUT" $JS && run "s3 side $JS" s3_side.py "$OUT" $JS && run "s4 figs $JS" s4_figs.py "$OUT" $JS ) > "$OUT/status/run-$JS.log" 2>&1 &
    pids+=($!)
    [ "$WORKERS" -lt 2 ] && wait $!
  done
  for p in "${pids[@]}"; do wait "$p"; done
  cat "$OUT/status/run-all.log" "$OUT/status/run-nohaiku.log"
  grep -q "^!! " "$OUT/status/run-all.log" "$OUT/status/run-nohaiku.log" && fail=1
  run "s5 text" s5_text.py "$OUT" "$LABEL"
else
  for JS in all nohaiku; do run "s4 figs $JS" s4_figs.py "$OUT" $JS; done
fi
run "manifest" manifest.py "$OUT" "$EX" "$LABEL"
if [ $SELFTEST = 1 ]; then run "selftest checks" check_synth.py "$OUT" "$EX/truth.npz"; fi
chmod -R g+rwX "$OUT" 2>/dev/null
echo "$(date -u +%FT%TZ) regen_all done: OUT=$OUT fail=$fail"
echo "   statuses: $(cut -f2 "$OUT/manifest.tsv" | tail -n +2 | sort | uniq -c | tr -s ' ' | tr '\n' ';')"
exit $fail
