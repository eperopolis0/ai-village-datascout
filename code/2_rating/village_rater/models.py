from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator
from reps_events import CapturedLine, CustomEvent, LLMCall, Log, ProducerPython, Result, RunEnd, RunStart, Status

SHA256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Params(BaseModel):
    """One Village rater job: one judge rates one cell once (plus run_main's redraws). Every field is identity:
    the prompt is rebuilt from the cell file and must hash to prompt_sha256, or the run refuses before any call."""
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    job_id: Annotated[str, Field(min_length=1)]          # run_main cid, e.g. main:<cell>:<seat>:default:full:anchored
    model: Annotated[str, Field(min_length=1)]           # openrouter/<slug>, or mock/<name>
    provider_pin: Annotated[str, Field(min_length=1)]    # run_main SEAT pin; the REPS pin file must say the same
    instrument: Literal["cattell30", "ipip50", "tc36", "tc36lit", "tc36def"]
    fmt: Literal["plain", "anchored", "B1", "B2"]        # cattell30: plain|anchored; ipip50: B1|B2
    cells_dir: Annotated[str, Field(min_length=1)]
    cell: Annotated[str, Field(min_length=1)]
    cell_sha256: SHA256                                   # sha256 of <cells_dir>/<cell>.lines.json, the bytes read
    cut: Annotated[int, Field(ge=0)]
    layout_seed: Annotated[str, Field(min_length=1)]     # cattell30: f"{SEED}:{cell}:{seat}"; ipip50: fixed label form
    prompt_sha256: SHA256
    max_tokens: Annotated[int, Field(ge=1)]               # first draw (run_main mt0)
    max_tokens_rerun: Annotated[int, Field(ge=1)]         # after finish_reason "length" (run_main mt_top)
    extra_draws: Annotated[int, Field(ge=0, le=5)]
    cache: Literal["none", "ephemeral"] = "none"          # "ephemeral": Anthropic cache breakpoint after the log prefix

    @model_validator(mode="after")
    def coherent(self):
        if (self.instrument in ("cattell30", "tc36", "tc36lit", "tc36def")) != (self.fmt in ("plain", "anchored")):
            raise ValueError("cattell30 takes fmt plain|anchored; ipip50 takes B1|B2")
        if self.instrument in ("tc36", "tc36lit", "tc36def") and self.fmt != "anchored":
            raise ValueError("tc36 is anchored only")
        if self.cache != "none" and not self.provider_pin == "anthropic" and not self.model.startswith("mock/"):
            raise ValueError("cache breakpoints are for the anthropic pin only")
        if self.instrument == "ipip50" and self.cut:
            raise ValueError("ipip50 is never cut")
        if self.max_tokens_rerun < self.max_tokens:
            raise ValueError("max_tokens_rerun must be >= max_tokens")
        if "/" in self.cell or self.cell.startswith("."):
            raise ValueError("cell must be a bare cell id")
        return self


class Observation(CustomEvent[dict[str, JsonValue]]):
    kind: Literal["village_rater.observation"] = "village_rater.observation"


type Payload = Annotated[
    RunStart | RunEnd | LLMCall | Observation | Result | Status | Log | CapturedLine | ProducerPython,
    Field(discriminator="type"),
]
