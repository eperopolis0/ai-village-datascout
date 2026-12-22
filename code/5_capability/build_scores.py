"""Build scores.tsv: one row per (agent, benchmark) with value, source variant, URL and date read.
Sources (read 2026-12-08; the LMArena and Epoch copies are in sources/, the AA one is not):
  AA = Artificial Analysis model pages https://artificialanalysis.ai/models/<slug>, fields progressIndex (Progress Index v1,
       IRT estimate of general capability, comparable across index versions), hle (Humanity's Last Exam, 0-1),
       terminalbenchHard (Terminal-Bench Hard, 0-1). NOT INCLUDED: AA's terms do not allow republishing its data.
       To rerun, read the fields from the model pages yourself and save sources/aa_model_pages_extract_20261208.json as
       {"<AA variant name in MAP>": {"release": "<slug in MAP>", "progressIndex": .., "hle": .., "terminalbenchHard": ..,
       "releaseDate": "YYYY-MM-DD"}}. Scores on the live pages may have changed since 2026-12-08.
  LMA = LMArena text leaderboard, overall category, HF dataset lmarena-ai/leaderboard-dataset commit 64c90b1,
       text/latest parquet, leaderboard_publish_date 2026-11-22. Copy: sources/lmarena_text_overall_2026-11-22.tsv.
Variant rule (fixed before any correlation was computed): the highest reasoning-effort variant each source lists for
the model (Max > Xhigh > High > Reasoning/Thinking > unlabeled). The Village's own effort settings are not recorded here.
DeepSeek-V4-Pro: Village logs are 2026-07-02/03, before the 0813 release -> AA "0424", LMArena plain "DeepSeek-V4-Pro".
Agent trait means: run main-20261208T203627Z s2_all/agentmap_k4_all36_main.tsv (the Doc's agent table source)."""
import csv, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
RUN = "WORKDIR/village-then-1208/runs/main-20261208T203627Z"
DATE = "2026-12-08"
AA_FILE = os.path.join(HERE, "sources", "aa_model_pages_extract_20261208.json")
if not os.path.exists(AA_FILE):
    raise SystemExit("Missing " + AA_FILE + ": Artificial Analysis data is not included; see the note at the top of this file.")
AA = json.load(open(AA_FILE))
LMA = {r["model_name"]: r for r in csv.DictReader(open(os.path.join(HERE, "sources", "lmarena_text_overall_2026-11-22.tsv")), delimiter="\t")}
LMA_URL = ("https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/blob/64c90b10290ee75663109b4d4e5cecea5b1c0fed/"
           "text/latest-00000-of-00001.parquet (category=overall, publish 2026-11-22)")

# agent (Doc name) -> (AA slug, AA variant name, LMArena model_name)
MAP = {
    "Claude Fable 5":    ("claude-fable-5", "Claude Fable 5 (Max, Opus 4.8 Fallback)", "Claude Fable 5 (High)"),
    "Claude Opus 4.8":   ("claude-opus-4-8", "Claude Opus 4.8 (Max)", "Claude Opus 4.8 (High)"),
    "Claude Opus 4.7":   ("claude-opus-4-7", "Claude Opus 4.7 (Max)", "Claude Opus 4.7 (High)"),
    "Claude Opus 4.6":   ("claude-opus-4-6", "Claude Opus 4.6 (Max)", "Claude Opus 4.6 (High)"),
    "Claude Opus 4.5":   ("claude-opus-4-5", "Claude Opus 4.5 (Reasoning)", "Claude Opus 4.5 (High, 32K, 20251101)"),
    "Claude Sonnet 5":   ("claude-sonnet-5", "Claude Sonnet 5 (Max)", "Claude Sonnet 5 (High)"),
    "Claude Sonnet 4.6": ("claude-sonnet-4-6", "Claude Sonnet 4.6 (Max)", "Claude Sonnet 4.6"),
    "Claude Sonnet 4.5": ("claude-4-5-sonnet", "Claude 4.5 Sonnet (Reasoning)", "Claude Sonnet 4.5 (High, 32K, 20250929)"),
    "Claude Haiku 4.5":  ("claude-4-5-haiku", "Claude 4.5 Haiku (Reasoning)", "Claude Haiku 4.5 (20251001)"),
    "GPT-5.5":           ("gpt-5-5", "GPT-5.5 (Xhigh)", "GPT-5.5 (High)"),
    "GPT-5.4":           ("gpt-5-4", "GPT-5.4 (Xhigh)", "GPT-5.4 (High)"),
    "GPT-5.2":           ("gpt-5-2", "GPT-5.2 (Xhigh)", "GPT-5.2 (High)"),
    "GPT-5.1":           ("gpt-5-1", "GPT-5.1 (High)", "GPT-5.1 (High)"),
    "GPT-5":             ("gpt-5", "GPT-5 (High)", "GPT-5 (High)"),
    "Gemini 3.5 Flash":  ("gemini-3-5-flash", "Gemini 3.5 Flash (High)", "Gemini 3.5 Flash (High)"),
    "Gemini 3.1 Pro":    ("gemini-3-1-pro-preview", "Gemini 3.1 Pro Preview", "Gemini 3.1 Pro Preview"),
    "Gemini 2.5 Pro":    ("gemini-2-5-pro", "Gemini 2.5 Pro", "Gemini 2.5 Pro"),
    "DeepSeek-V4-Pro":   ("deepseek-v4-pro-0424", "DeepSeek V4 Pro 0424 (Max)", "DeepSeek-V4-Pro"),
    "DeepSeek-V3.2":     ("deepseek-v3-2", "DeepSeek V3.2 (Reasoning)", "DeepSeek-V3.2 (Thinking)"),
    "Kimi K2.6":         ("kimi-k2-6", "Kimi K2.6 (Reasoning)", "Kimi K2.6"),
    "GLM-5.2":           ("glm-5-2", "GLM-5.2 (Max)", "GLM-5.2 (Max)"),
}
BENCH = [("aa_progress_index_v1", "AA", "progressIndex"), ("aa_hle", "AA", "hle"),
         ("aa_terminalbench_hard", "AA", "terminalbenchHard"), ("lmarena_text_elo", "LMA", "rating"),
         # control, not a benchmark: release date (AA releaseDate) as days since 2025-01-01, to see how much of any
         # trait-benchmark link is just "newer model" (chosen 2026-12-08 after seeing the Steadiness result; labeled so)
         ("control_release_days", "AA", "releaseDate"),
         # added AFTER the first four were computed, as a cross-source check (Epoch, not AA): Epoch Capabilities Index,
         # epoch.ai/data/benchmark_data.zip -> epoch_capabilities_index/eci_scores.csv, read 2026-12-06
         # (copy: sources/epoch_eci_scores_20261206.csv); Model match = the eci_row column of the table read below.
         ("epoch_eci", "ECI", "eci")]
ECI = {r["Model"]: r for r in csv.DictReader(open(os.path.join(HERE, "sources", "epoch_eci_scores_20261206.csv")))}
ECI_ROW = {r["agent"]: r["eci_row"] for r in csv.DictReader(open(
    "WORKDIR/village-capability-1206/agents-capability-traits.tsv"), delimiter="\t")}
import datetime as _dt

traits = {}
for r in csv.DictReader(open(os.path.join(RUN, "s2_all", "agentmap_k4_all36_main.tsv")), delimiter="\t"):
    traits[r["agent"].removeprefix("Claude ") if False else r["agent"]] = r
# agentmap names Claude agents "Claude X"; others as in MAP
assert sorted(traits) == sorted(MAP), set(traits) ^ set(MAP)

rows = []
for agent, (slug, aav, lmav) in MAP.items():
    t = traits[agent]
    for b, src, field in BENCH:
        if src == "AA":
            rec = AA.get(aav, {})
            assert rec.get("release") == slug, (agent, aav)
            v = rec.get(field)
            if field == "releaseDate" and v is not None:
                v = (_dt.date.fromisoformat(v) - _dt.date(2025, 1, 1)).days
            url = f"https://artificialanalysis.ai/models/{slug}"; variant = aav
        elif src == "ECI":
            rec = ECI[ECI_ROW[agent]]; v = float(rec["eci"]); variant = ECI_ROW[agent]
            url = "https://epoch.ai/data/benchmark_data.zip (epoch_capabilities_index/eci_scores.csv; read 2026-12-06)"
        else:
            rec = LMA.get(lmav); assert rec is not None, lmav
            v = float(rec["rating"]); url = LMA_URL; variant = lmav
        rows.append({"kind": "control" if b.startswith("control") else "public", "agent": agent, "n_logs": t["n_logs"], "Steadiness": t["F1"], "Warmth": t["F2"], "Energy": t["F3"],
                     "Imagination": t["F4"], "benchmark": b, "value": "missing" if v is None else repr(float(v)),
                     "source_variant": variant, "url": url, "date_read": "2026-12-06" if src == "ECI" else DATE})
out = os.path.join(HERE, "scores.tsv")
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t"); w.writeheader(); w.writerows(rows)
print("wrote", out, len(rows), "rows;", sum(r["value"] == "missing" for r in rows), "missing")
for r in rows:
    if r["value"] == "missing": print("  missing:", r["agent"], r["benchmark"], r["source_variant"])
