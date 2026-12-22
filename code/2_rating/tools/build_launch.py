#!/usr/bin/env python3
"""Build launch/provider-pins.json and launch/rates-openrouter.json for the 18 Village judges. $0, no network.

Pins: run_main.SEAT's pin for each judge (order [pin], fallbacks off; data_collection deny is sent by the adapter).
Rates (the budget guard's reservation bound, as the BBB rates file): over every endpoint the pin matches (tag == pin
or tag starting with pin + "/"), prompt = max(prompt, input_cache_write, input_cache_write_1h), completion =
max(completion, internal_reasoning), both also >= run_main.TIER's long-prompt price; max_completion_tokens = the
smallest endpoint limit, route_max_output_tokens = the largest. A judge with no endpoint file falls back to the
OpenRouter /models row (model level: no per-endpoint tiers) and is marked so.

Endpoint files are read from --endpoints DIR (repeatable; later dirs win), default the two snapshots run_main uses
(2026-12-03). The pin file is written with verified=false unless --verified is given: the sweep refuses to fire on
an unverified pin file. Refresh = fetch GET /api/v1/models/<slug>/endpoints (free, no key) for the 18 slugs into a
new dir, rerun with --endpoints NEWDIR --verified, and review the diff.
"""
import argparse, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runmain_bridge as B  # noqa: E402

SEATS18 = ["opus55", "sol62", "neon4", "grok47", "opus45", "opus48", "haiku45", "gpt52", "gpt54", "gpt55", "gem31pro",
           "gem35flash", "dsv32", "kimi26", "opus46", "opus47", "sonnet46", "gpt51"]


def f(x):
    return float(x) if x not in (None, "") else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cell-source", required=True)
    ap.add_argument("--endpoints", action="append", default=None)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--verified", action="store_true", help="the endpoint files are a fresh fetch, reviewed")
    a = ap.parse_args()
    cfg, RM, P = B.load(a.cell_source)
    dirs = a.endpoints or [os.path.join(RM.S1, "endpoints"), os.path.join(RM.SMOKE, "endpoints")]
    models = {x["id"]: x for x in json.load(open(RM.ORMODELS))["data"]}
    pins, rates, basis = {}, [], {}
    for seat in SEATS18:
        _, slug, pin, lab, pin_usd, pout_usd = RM.SEAT[seat]
        eps, src = None, None
        for d in dirs:
            p = os.path.join(d, slug.replace("/", "_") + ".json")
            if os.path.exists(p):
                eps, src = json.load(open(p))["data"]["endpoints"], p
        tier = RM.TIER.get(seat)
        if eps is not None:
            hit = [e for e in eps if e.get("tag") == pin or (e.get("tag") or "").startswith(pin + "/")]
            if not hit:
                raise SystemExit(f"{seat} {slug}: no endpoint matches pin {pin!r} in {src}")
            prompt = max(max(f(e["pricing"].get("prompt")), f(e["pricing"].get("input_cache_write")),
                             f(e["pricing"].get("input_cache_write_1h"))) for e in hit)
            comp = max(max(f(e["pricing"].get("completion")), f(e["pricing"].get("internal_reasoning"))) for e in hit)
            lim = [e.get("max_completion_tokens") for e in hit]
            if any(x is None for x in lim):
                raise SystemExit(f"{seat}: an endpoint lists no max_completion_tokens; cannot bound")
            served = sorted({e["provider_name"] for e in hit})
            row = {"id": slug, "seat": seat, "pinned": pin, "basis": f"endpoints {src}",
                   "matched": [{"tag": e["tag"], "provider_name": e["provider_name"], **{k: e["pricing"].get(k) for k in
                               ("prompt", "completion", "input_cache_write", "input_cache_write_1h", "internal_reasoning")},
                                "max_completion_tokens": e.get("max_completion_tokens"),
                                "context_length": e.get("context_length")} for e in hit],
                   "max_completion_tokens": min(lim), "route_max_output_tokens": max(lim)}
        else:
            m = models[slug]; pr = m["pricing"]
            prompt = max(f(pr.get("prompt")), f(pr.get("input_cache_write")), f(pr.get("input_cache_write_1h")))
            comp = max(f(pr.get("completion")), f(pr.get("internal_reasoning")))
            lim = (m.get("top_provider") or {}).get("max_completion_tokens")
            served = [{"anthropic": "Anthropic", "openai": "OpenAI"}[pin]]
            row = {"id": slug, "seat": seat, "pinned": pin,
                   "basis": f"MODEL LEVEL ONLY ({RM.ORMODELS}); no endpoint file: tiers and per-endpoint limits unknown",
                   "max_completion_tokens": lim, "route_max_output_tokens": lim}
        if tier:
            prompt, comp = max(prompt, tier[1] / 1e6), max(comp, tier[2] / 1e6)
        row["pricing"] = {"prompt": repr(prompt), "completion": repr(comp)}
        row["standard_pricing"] = {"prompt": repr(pin_usd / 1e6), "completion": repr(pout_usd / 1e6)}
        rates.append(row)
        pins[slug] = {"order": [pin], "served": served, "label": served[0], "seat": seat}
        basis[seat] = row["basis"]
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    note = ("Village rater judges (run-14's 14 + opus46, opus47, sonnet46, gpt51). Pins = run_main.SEAT. Built by "
            f"tools/build_launch.py at {now} from {dirs} (no network).")
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump({"verified": bool(a.verified), "slugs_checked": bool(a.verified), "built_at": now, "note": note,
               "verified_basis": None if not a.verified else "endpoint files given with --verified",
               "pins": pins}, open(os.path.join(a.out_dir, "provider-pins.json"), "w"), indent=1)
    json.dump({"built_at": now, "note": note + " pricing = worst case per token over matched endpoints and "
               "run_main.TIER (reservation bound only; settlement uses usage.cost).", "data": rates},
              open(os.path.join(a.out_dir, "rates-openrouter.json"), "w"), indent=1)
    for r in rates:
        print(f"{r['seat']:10} {r['id']:32} pin {r['pinned']:16} prompt {float(r['pricing']['prompt']) * 1e6:6.2f} "
              f"compl {float(r['pricing']['completion']) * 1e6:6.2f} $/M  max_out {r['max_completion_tokens']}"
              f"..{r['route_max_output_tokens']}  {'MODEL-LEVEL' if r['basis'].startswith('MODEL') else ''}")


if __name__ == "__main__":
    main()
