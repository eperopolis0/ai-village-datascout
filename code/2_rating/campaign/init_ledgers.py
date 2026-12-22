#!/usr/bin/env python3
"""Open each spend ledger ONCE, serially, through the app's own code path (reps_experiment.spend.Ledger, as the
workers' ledger_for does), so WAL mode, schema and the persisted cap exist before any worker starts. Without it, several
workers racing on a NEW ledger can hit `database is locked` at PRAGMA journal_mode=WAL (e2e 12-07 run1: a Cattell job
failed rc 3 and its IPIP follower ran without its leader). Idempotent: an existing ledger keeps its rows; the cap only
goes down (same rule as every worker open, which passes the same cap). Run with the app's env python.
Usage: python init_ledgers.py LEDGER CAP [LEDGER CAP ...]"""
import json, sys
from reps_experiment import spend
a = sys.argv[1:]
if not a or len(a) % 2:
    raise SystemExit(__doc__)
for path, cap in zip(a[::2], a[1::2]):
    led = spend.Ledger(path, float(cap))
    (mode,) = led._conn().execute("PRAGMA journal_mode").fetchone()
    if mode != "wal":
        raise SystemExit(f"ledger {path}: journal_mode={mode}, want wal")
    print(json.dumps({"ledger": path, "journal_mode": mode, "cap_usd": led.cap_usd, "committed_usd": led.committed(),
                      "halt": led.halted()}))
