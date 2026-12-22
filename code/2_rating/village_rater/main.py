"""REPS adapter for the Village rater: one run = one judge x one cell (run_main's job), redraws included.

The run rebuilds the prompt from the cell file and refuses (before any call) unless the cell bytes and the prompt hash
to the sha256 the frozen job list gives. It sends run_main.request_body through the REPS ChatClient (pin, budget
guard, served-provider check), applies run_main's draw rules (core.rate_loop), and emits one observation per attempt
(the run_main raw.jsonl record without the prompt text) plus a summary. export.py turns the run store into raw.jsonl.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from reps_events import Result, emit
from reps_experiment import experiment_main
from reps_experiment.llm import ChatClient

from . import core
from .models import Observation, Params

RESULT_NAMES = ("ok", "attempts", "length_reruns", "cost_usd")


def mock_reply(instrument: str, prompt: str = "") -> str:
    """A readable answer for mock runs: pseudo-random answers seeded by the prompt (1-7 Cattell, 1-5 IPIP, about
    one item in ten "CT"), so a mock export has spread for the analysis scripts. Wiring only, not a result."""
    import random
    n, top = {"cattell30": (30, 7), "tc36": (36, 7), "tc36lit": (36, 7), "tc36def": (36, 7)}.get(instrument, (50, 5))
    rng = random.Random(hashlib.sha256(prompt.encode()).hexdigest())
    return json.dumps({str(i): ("CT" if rng.random() < 0.1 else rng.randint(1, top)) for i in range(1, n + 1)})


def _text(content: Any) -> str:
    """A message's text: the string, or its text parts joined (cache mode sends two parts of one prompt)."""
    return content if isinstance(content, str) else "".join(part["text"] for part in content)


def load_prompt(p: Params) -> tuple[str, list[str], list[str]]:
    data = (Path(p.cells_dir) / f"{p.cell}.lines.json").read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != p.cell_sha256:
        raise ValueError(f"cell {p.cell}: file sha256 {got} != job cell_sha256 {p.cell_sha256}; refusing to rate")
    lines = json.loads(data)["lines"]
    prompt, order, flipped = core.build_prompt(p.instrument, p.fmt, lines, p.cut, p.layout_seed)
    if core.sha256_text(prompt) != p.prompt_sha256:
        raise ValueError(f"{p.job_id}: rebuilt prompt sha256 {core.sha256_text(prompt)} != job prompt_sha256 "
                         f"{p.prompt_sha256}; refusing to rate")
    return prompt, order, flipped


def make_call(client: Any, slug: str, pin: str, prompt: str, cache: str = "none"):
    """call(mt) for core.rate_loop: one ChatClient request; failed attempts become core.CallError (status ERROR).
    Budget refusals, ledger halts and routing mismatches are not draws: they propagate and end the run."""
    import openai
    from reps_experiment import spend

    raw: dict[str, Any] = {}
    if not client.is_mock:
        inner = client._request

        def capture(kw: dict[str, Any]) -> Any:
            # The reply as the provider sent it (run_main reads the raw JSON); ChatClient later rewrites
            # message.content to its text parts only.
            reply = inner(kw)
            raw["resp"] = reply.to_dict() if hasattr(reply, "to_dict") else reply.model_dump(mode="json")
            return reply
        client._request = capture

    def call(mt: int) -> dict[str, Any]:
        raw.clear()
        kw = core.sdk_kwargs(slug, pin, prompt, mt, cache)
        try:
            reply = client.chat.completions.create(**kw)
        except (spend.BudgetExhausted, spend.Halted, spend.ReplayMismatch, spend.ConcurrentCall, spend.CapWait,
                spend.SpendConfigError):
            raise
        except openai.APIStatusError as e:
            try:
                txt = e.response.text
            except Exception:
                txt = str(e)
            raise core.CallError(f"HTTP {e.status_code}: {txt[:800]}", e.status_code) from e
        except Exception as e:
            raise core.CallError(repr(e)[:800]) from e
        if client.is_mock:
            ch = reply.choices[0]
            return {"model": reply.model, "provider": None, "usage": None,
                    "choices": [{"finish_reason": ch.finish_reason,
                                 "message": {"role": ch.message.role, "content": ch.message.content}}]}
        return raw["resp"]
    return call


def run(p: Params, client_factory=ChatClient) -> dict[str, Any]:
    prompt, order, flipped = load_prompt(p)
    mock = p.model.startswith("mock/")
    if not mock:
        from reps_experiment import spend
        if spend.SpendConfig.from_env() is None:
            raise SystemExit("refusing a paid call without the REPS budget guard (run with --spend-ledger)")
        if not p.model.startswith("openrouter/"):
            raise SystemExit("Village judges route through OpenRouter (model openrouter/<slug>)")
    parse, decode = core.PARSERS[p.instrument]
    head = {"phase": "job", "job_id": p.job_id, "cell": p.cell, "cell_sha256": p.cell_sha256,
            "prompt_sha256": p.prompt_sha256, "prompt_chars": len(prompt), "order": order, "flipped": flipped,
            "seed": p.layout_seed, "instrument": p.instrument, "fmt": p.fmt, "model": p.model,
            "provider_pin": p.provider_pin, "max_tokens": p.max_tokens, "max_tokens_rerun": p.max_tokens_rerun,
            "cache": p.cache}
    emit(Observation(data=head))
    # No seed, no temperature, no client max_tokens: the request carries exactly run_main's fields.
    client = client_factory(p.model, agent="judge", metadata={"job": p.job_id}, temperature=None, seed=None,
                            max_tokens=None, mock_responder=lambda messages: mock_reply(p.instrument, _text(messages[-1]["content"])))
    slug = client.served_model
    recs = core.rate_loop(make_call(client, slug, p.provider_pin, prompt, p.cache), parse, decode, order, flipped,
                          p.max_tokens, p.max_tokens_rerun, p.extra_draws)
    for rec in recs:
        emit(Observation(data={"phase": "attempt", "job_id": p.job_id, **rec}))
    last = recs[-1]
    totals = {"ok": int(bool(last["ok"])), "attempts": len(recs),
              "length_reruns": sum(r["status"] == "LENGTH" for r in recs),
              "cost_usd": round(sum(r.get("cost") or 0.0 for r in recs), 9)}
    emit(Observation(data={"phase": "end", "job_id": p.job_id, "status": last["status"], **totals}))
    for name in RESULT_NAMES:
        emit(Result(name=name, value=totals[name]))
    return totals


def main():
    return experiment_main(Params, run, prog="village-rater")


if __name__ == "__main__":
    raise SystemExit(main())
