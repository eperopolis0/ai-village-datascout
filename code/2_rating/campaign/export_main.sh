#!/usr/bin/env bash
# $0, reads only: export the main sweep AND the redraw, merged per job (merge_redraw.py: redraw rows only for jobs
# whose main run was not OK). Analysis reads OUT/merged/{cattell,ipip}/raw.jsonl. OUT = $C/main-export (default).
#   bash CAMPAIGN_DIR/export_main.sh [OUT]
# Mock e2e only: REDRAW_TEST_DIR=<scratch dir> reads that dir's state files and ledgers.
set -uo pipefail
source CAMPAIGN_DIR/common.sh
D=${REDRAW_TEST_DIR:-$C}; OUT=${1:-$D/main-export}
nice -n 19 $(dirname $SWEEP)/python $C/merge_redraw.py $(dirname $SWEEP)/village-rater-export $J $JSHA \
  $D/main-state.jsonl $D/main-redraw-state.jsonl $OUT $D/main-cattell-ledger.sqlite $D/main-ipip-ledger.sqlite $REV \
  village-36-reps-1207-main
