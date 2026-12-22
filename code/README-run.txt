HOW TO RUN THE CODE
===================

The scripts are copies of the files that ran in December 2026, edited for release:
  1. Folder paths were shortened to the tokens below.
  2. Comments that held internal notes were reworded or removed.
  3. A few text strings and status notes that held internal notes were reworded.
  4. Two folders that pointed to a home directory are now relative to the repo or set by a variable.
  5. secret_scrub.py no longer holds its one known-code entry. It reads such entries from a local file (see below).
  6. In 1_logs_sample_and_mask/fix8_1206/, four lists are withheld, because they quote or point into chat from an
     access-gated dataset. All four are empty here:
       - RULES in fix8_build.py: 27 targeted masking rules.
       - CRED_FP in fix8_build.py: hash prefixes of 15 values that were read and are not credentials.
       - E2_OK in fix8_checks.py: one check exception.
       - PLACES in fix8_checks.py: four entries (room-day and line) for places that were read by hand.
     So this masking step does not rebuild the exact masked logs that the judges read: the 27 edits are not made, and any
     of the 15 values that the detectors find would be masked as credentials. Its checks would also report the places
     those lists had covered.
     Two of the lists can be supplied from local files (see below).
  7. The factor analysis read a list of hand-made outputs (manual.tsv) into its output list, manifest.tsv. That list held
     internal notes and is not included, so manifest.py now skips it when it is missing.
Apart from items 5 to 7, the calculations are unchanged. Nothing here calls a model except the rating step (2_rating).

Path tokens (set them to your own folders before running):
  WORKDIR/        the working folder that held each step's inputs and outputs
  CAMPAIGN_DIR    the folder of the rating run (job list, spend ledgers, export)
  PRIVATE_SCRATCH a private folder that held unmasked text during masking; never shared

Optional environment variables:
  LAB_COLORS_DIR    a folder with a lab color palette (seat_lab.py). If missing, vlib.py uses the colors in the file.
  KNOWN_CODES_FILE  a local file, kept outside this repo, that lists codes secret_scrub.py should always mask: one per
                    line, the first 10 characters of the code's SHA-256. If not set, only the pattern rules apply,
                    so a letters-only code that the patterns miss would not be masked.
  CRED_FP_FILE      a local file for CRED_FP in fix8_build.py, in the same format: values that look like credentials but
                    are not. If not set, every value the detectors find is masked.
  FIX8_PLACES_FILE  a local file for PLACES in fix8_checks.py: one place per line, as kind, room_day and line_idx split
                    by tabs. The kinds are cred_fp, word_fp and alias_real. If not set, checks F1 and F2 would fail on the
                    real logs, and F3 would count one ordinary word as a name.

"Q" numbers in comments and outputs (Q12, Q35, ...) are items of the written analysis plan, which is not included.

Python 3.11 or later. Packages: numpy, scipy, matplotlib, Pillow. The rating step also needs openai and pydantic, and
the experiment harness it was written for (REPS, imported as reps_experiment / reps_events / reps_testing), which is
not included. Figures use the Lato font if it is installed.

The source chat logs are omitted (see the top README). The chat data is available on request from AI Digest
on Hugging Face. The build step reads a copy of it as data/chat_messages.jsonl.gz.


1_logs_sample_and_mask/  From the Village chat data to the 600 masked logs that the judges read.
  build_main.py          Picks the agent-days: an agent posted 10 or more messages in one room on one UTC day,
                         inside a shared-goal window of Era 1 (2026-04-02 14:50 to 2026-07-06 15:59 UTC). 21 agents.
                         Builds one log per agent-day (the whole room-day chat, no length cut).
                         In: data/chat_messages.jsonl.gz, agents and rooms tables. Out: cells/, manifest.json.
  vendor/anon.py, anon_main.py
                         Masking. The rated agent becomes "Agent X", other agents "Agent A", "Agent B", ...;
                         model, lab and product names become [model], [lab] and similar tags.
  leak_scan.py           Scans every built log for names or lab words the masking missed. Hits were reviewed.
  fix8_1206/             Last masking pass: removes credential values that agents had pasted into chats
                         (fix8_creds.py, secret_scrub.py) and restores words an earlier pass had damaged.
                         fix8_build.py reads a private table of the unmasked text; that table is not shared.
                         Its 27 targeted rules are withheld (see item 6 at the top).
  organizer-allrooms-1207/
                         make_cells_organizer.py: the human speaker label is "Organizer". allrooms_build.py: rate
                         every qualifying room of an agent-day, not only the busiest (adds one log: 599 -> 600).
  vendor/01_sample_build.py, vendor/common.py: helpers the builder imports.

2_rating/                The judges rate every log. 14 judge models x 600 logs, plus a 30-log retest.
  campaign/freeze_campaign.py  Writes the frozen job list (one job = one judge, one log, one form).
  campaign/common.sh, fire_main.sh  Start the run: one sweep, spending limits, resume after any stop.
  campaign/redraw_plan.py, fire_redraw.sh  One re-send of the jobs that failed, at the end.
  campaign/export_main.sh, merge_redraw.py  Export of all replies, one final record per job.
  campaign/export_ct.py  Recovers three replies whose "CT" (can't tell) answers were not quoted JSON.
  campaign/make_def_tsv.py  Builds the item file (pole labels and definitions, Cattell 1947 / Fiske 1949).
  campaign/init_ledgers.py  Opens the spend ledgers before the workers start.
  village_rater/core.py  Builds each prompt (render36_anchor for the 36 scales, render50 for the IPIP side form),
                         reads each reply (parse36, parse50), the request body, and the retry rules.
  village_rater/sweep.py, main.py, export.py, models.py  Runs the jobs and exports the results.
  village_rater/vendor/  Item files (pinned by SHA-256 in core.py; do not edit them).
  tools/freeze_jobs.py, build_launch.py, parity_gate.py  Job freezing, judge price and provider tables, and a
                         no-cost check that the prompts and request bodies match the earlier runner byte for byte.
  launch/                Which cells to rate, the provider each judge was pinned to, and price tables.
  Request settings: max_tokens only (no temperature, no seed); one provider per judge, no fallbacks.

3_factor_analysis/       Ratings -> traits. One command: bash regen_all.sh EXPORT_DIR [OUT_DIR] [LABEL].
                         No model calls. Also: bash regen_all.sh --selftest (synthetic data with known answers).
  code/s1_matrix.py      Export -> rating arrays (one value per log x judge x item; "CT" = missing).
  code/s2_factor.py      Exploratory factor analysis: oblimin rotation, k = 4 and 5, with and without the
                         Haiku 4.5 judge, three item sets; parallel analysis; % variance per factor; agent map
                         (each agent's mean factor score, with bootstrap and AR(1) intervals); comparison with
                         the 1961 factors (Tucker congruence; tc1961_mean_loadings.tsv).
  code/s3_side.py        Side checks: can't-tell rates per judge, retest agreement, self-ratings apart, own-lab
                         boost, 36-scale traits vs the IPIP Big Five.
  code/s4_figs.py        Draft figures from the s2 and s3 tables.
  code/s5_text.py        numbers.tsv: every number with its source file. Also writes internal/q2-frontier-check.tsv.
                         Compares these scores with an earlier version that used 4 judges and 30
                         trait pairs. Not used in any reported result.
  code/manifest.py       Records the input, script and output SHA-256 of every file built.
  code/vlib.py, code/lib/fa.py  Shared helpers and the factor analysis routines.
  code/synth_export.py, check_synth.py  The self-test.
  code/instrument/       Item list and the 1961 loading table used by s2.
  The report's figures read run main-20261208T203627Z. A later run (main-20261208T221101Z) fixed one column
  of the 1961 best-match table; its loadings and agent-map files are byte-identical to the earlier run.
  The scripts here are the later run's versions.

4_names_and_1961_flow/
  names.py               The four trait names: F1 Steadiness, F2 Warmth, F3 Energy, F4 Imagination.
  flows_numbers.py       Correlations between each 1961 factor and each of our four traits (the numbers on the
                         OCEAN -> WISE figure), plus the IPIP check.
  fig_flows.py           Draft flow figures.

5_capability/            Traits vs public capability measures. Run: python3 build_scores.py && python3 corr.py,
                         then python3 partial_refit.py.
  build_scores.py        Joins the agent trait means with: Artificial Analysis Progress Index, Humanity's Last Exam,
                         Terminal-Bench Hard (AA model pages, read 2026-12-08), LMArena text Elo (published
                         2026-11-22), Epoch Capabilities Index (read 2026-12-06), and release date.
  corr.py                Pearson and Spearman r for every trait x measure x agent subset (164 pairs), bootstrap
                         95% intervals.
  partial_refit.py       Partial r on release date, with the regression refit inside each bootstrap draw.
  sources/               The LMArena and Epoch AI numbers as read on those dates (both under Creative Commons
                         Attribution). The Artificial
                         Analysis numbers are not included, because its terms do not allow republishing them.
                         build_scores.py stops without them; the note at its top says how to collect them again.

6_page_figures/          The three figures in the report.
  common.py              Trait names, order and % variance for every figure.
  fig_table_final.py     Figure "Factor Loadings" (36 scales x 4 traits).
  fig_flow_final.py      Figure "OCEAN -> WISE" (1961 factors to our four traits).
  fig_traitmap_final.py  Figure "Village Traits" (each agent's position on the four traits).
  figstyle.py            Shared drawing style.
