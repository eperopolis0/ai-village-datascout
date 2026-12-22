#!/usr/bin/env bash
# MAIN: every job of $TAG (main-$TAG.txt = all jobs, pilot logs included): Cattell-36 + IPIP-50, 14 peers,
# 600 logs (every qualifying room) + 30-log retest.
# ONE sweep, TWO ledgers at the same commit, one for Cattell and one for IPIP. Each has a spending limit and a lower
# soft stop (the --spend-cap and --soft-stop flags below). IPIP calls start right after their log's
# Cattell call (prompt cache). Workers/per-provider = the switches in common.sh (default 8, moonshot 4).
# Runs day and night: --curfew-start 0 --curfew-end 0 is the sweep's own switch for that
# (start >= end = no curfew, sweep.in_curfew). Resume after any stop = run this
# script again (OK jobs are skipped; settled ok/truncated replies replay from the ledger).
# Gate: refuses unless GO-MAIN exists (written after the pilot check, an outside model review and the author's approval).
#   bash CAMPAIGN_DIR/fire_main.sh
set -uo pipefail
source CAMPAIGN_DIR/common.sh
[ -e $C/GO-MAIN ] || { echo "REFUSED: $C/GO-MAIN missing (pilot check + outside review + author's approval first)"; exit 9; }
# 12-07 ledger init: open both ledgers once, serially, before 8 workers race on a new file (database is locked at
# PRAGMA journal_mode=WAL). Same caps as the sweep flags below; idempotent on resume. See init_ledgers.py.
nice -n 19 $(dirname $SWEEP)/python $C/init_ledgers.py $C/main-cattell-ledger.sqlite 2000 $C/main-ipip-ledger.sqlite 1600 \
  || { echo "REFUSED: ledger init failed"; exit 9; }
echo "$(date -u +%FT%TZ) MAIN start/resume"
nice -n 19 $SWEEP $COMMON --only-jobs $C/frozen/main-$TAG.txt --workers $WORKERS --workers-max $WORKERS_MAX \
  --max-per-provider "$PER_PROVIDER" --state $C/main-state.jsonl \
  --spend-ledger $C/main-cattell-ledger.sqlite --spend-cap 2000 --soft-stop 1950 \
  --ipip-spend-ledger $C/main-ipip-ledger.sqlite --ipip-spend-cap 1600 --ipip-soft-stop 1550 \
  --curfew-start 0 --curfew-end 0
rc=$?; echo "$(date -u +%FT%TZ) MAIN rc $rc"
exit $rc
