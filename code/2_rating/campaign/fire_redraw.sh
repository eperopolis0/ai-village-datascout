#!/usr/bin/env bash
# REDRAW: re-send the failed jobs ONCE at the end, same commit, inside the same spending limits.
# STANDALONE: run it yourself, once, after the main sweep has ended:
#   bash CAMPAIGN_DIR/fire_redraw.sh
# Optional arg: the main's log (default $C/village-36-main.out, the saved output of the main run). The script
# reads the LAST "MAIN rc N" line and the LAST sweep summary JSON in it.
# Why a new seed: a resume at the same seed replays every settled ok/truncated reply from the ledger by call key
# (spend.py claim, ~365-368), so a job that ended LENGTH, UNREADABLE or EMPTY gets the SAME replies at $0, never a new
# draw. The call key scope is "<condition>:<run seed>" (runner cli.py:137 spend_env); the run seed enters nothing
# else (the app sends no seed; the layout seed is a job param). The main runs at the sweep default --seed 1; this runs
# the not-OK jobs at --seed 2 = new call keys = one new draw each (with the app's usual extra draws and 3 HTTP attempts
# per key). Same two main ledgers, spending limits and soft stops as fire_main.sh (a ledger's limit only goes
# down, so never pass a lower one here by mistake).
# Its own state file (main-redraw-state.jsonl); its job ids and job list are written once by redraw_plan.py.
# Skips (prints why, exits with the main rc) when the main did not end its list: main rc other than 0/3, no summary,
# or "stopped" set (soft stop, cap, curfew, halt). Refuses (9) while a sweep holds a ledger lock or the log shows a
# start after the last rc. Nothing left = exit 0. Else exit = the redraw sweep's rc (0 = every re-sent job OK).
# Resume = run it again (same plan, same seed; jobs OK in the redraw are skipped).
# Export: export_main.sh merges (merge_redraw.py): a job's redraw rows are used only when its main run was not OK.
# Mock e2e only: REDRAW_TEST_DIR=<scratch dir> swaps ledgers/state/data dir/pins for that dir (e2e_redraw_mock.py).
set -uo pipefail
source CAMPAIGN_DIR/common.sh
REDRAW_SEED=2
PY=$(dirname $SWEEP)/python
if [ -n "${REDRAW_TEST_DIR:-}" ]; then
  D=$REDRAW_TEST_DIR
  [ -e $D/pins-verified-TEST-ONLY.json ] && [ "${XDG_CONFIG_HOME:-}" = "$D/config" ] || { echo "REFUSED: REDRAW_TEST_DIR is for the mock e2e only"; exit 9; }
  COMMON=${COMMON/--provider-pins $E\/launch\/provider-pins.json/--provider-pins $D/pins-verified-TEST-ONLY.json}
  COMMON=${COMMON/--data-dir $C\/data/--data-dir $D/data}
  case "$COMMON" in *"--data-dir $D/data "*"--provider-pins $D/pins-verified-TEST-ONLY.json"*) ;; *) echo "REFUSED: test swap failed"; exit 9;; esac
else
  D=$C
  [ -e $C/GO-MAIN ] || { echo "REFUSED: $C/GO-MAIN missing"; exit 9; }
fi
MAIN_LOG=${1:-$D/village-36-main.out}
for L in $D/main-cattell-ledger.sqlite $D/main-ipip-ledger.sqlite; do
  flock -n $L.driver.lock true || { echo "REFUSED: a sweep still holds $L.driver.lock (main running?)"; exit 9; }
done
read -r MAIN_RC STOPPED < <($PY -c 'import json,re,sys
lines = open(sys.argv[1], errors="replace").read().splitlines()
rc = [i for i, l in enumerate(lines) if re.search(r" MAIN rc \d+$", l)]
st = [i for i, l in enumerate(lines) if l.endswith(" MAIN start/resume")]
if not rc or (st and st[-1] > rc[-1]): print("none main-not-ended"); sys.exit()
summ = None
for l in lines[(st[-1] if st else 0):rc[-1]]:
    try: x = json.loads(l)
    except ValueError: continue
    if isinstance(x, dict) and "stopped" in x: summ = x
code = lines[rc[-1]].split()[-1]
print(code, "no-summary" if summ is None else "null" if summ["stopped"] is None else json.dumps(summ["stopped"]))' "$MAIN_LOG")
echo "REDRAW: main log $MAIN_LOG: last main rc $MAIN_RC, stopped: $STOPPED"
[ "$MAIN_RC" = none ] && { echo "REFUSED: the log shows no main rc after its last start (main not ended)"; exit 9; }
if [ "$MAIN_RC" != 0 ] && [ "$MAIN_RC" != 3 ]; then echo "REDRAW skipped: main rc $MAIN_RC (refusal, stop or crash)"; exit $MAIN_RC; fi
if [ "$STOPPED" != null ]; then echo "REDRAW skipped: the main sweep stopped before its end: $STOPPED"; exit $MAIN_RC; fi
nice -n 19 $PY $C/redraw_plan.py $J $JSHA $D/main-state.jsonl $D/main-redraw-only.txt $D/main-redraw-jobs.json \
  || { echo "REFUSED: redraw plan failed"; exit 9; }
[ -s $D/main-redraw-only.txt ] || { echo "REDRAW: every main job OK; nothing to re-send"; exit 0; }
RJ=$D/main-redraw-jobs.json; RJSHA=$(sha256sum $RJ | cut -d' ' -f1)
RCOMMON=${COMMON/--jobs $J --jobs-sha256 $JSHA/--jobs $RJ --jobs-sha256 $RJSHA}
case "$RCOMMON" in *"--jobs $RJ --jobs-sha256 $RJSHA"*) ;; *) echo "REFUSED: redraw job list swap failed"; exit 9;; esac
echo "$(date -u +%FT%TZ) REDRAW start/resume: $(wc -l < $D/main-redraw-only.txt) jobs, seed $REDRAW_SEED"
nice -n 19 $SWEEP $RCOMMON --seed $REDRAW_SEED --only-jobs $D/main-redraw-only.txt --workers $WORKERS --workers-max $WORKERS_MAX \
  --max-per-provider "$PER_PROVIDER" --state $D/main-redraw-state.jsonl \
  --spend-ledger $D/main-cattell-ledger.sqlite --spend-cap 2000 --soft-stop 1950 \
  --ipip-spend-ledger $D/main-ipip-ledger.sqlite --ipip-spend-cap 1600 --ipip-soft-stop 1550 \
  --curfew-start 0 --curfew-end 0
rc=$?; echo "$(date -u +%FT%TZ) REDRAW rc $rc"
exit $rc
