AI Village Data Scout: code, prompts, ratings and judge transcripts
===================================================================

This repo holds the code and the language-model prompts behind the one-page report "An OCEAN of AI-Native
Psychometrics" (Ricky Mouser, sent 8 December 2026). Fourteen language models ("judges") read 600 masked AI Village
chat logs and rated the agent in each log on the 36 trait scales of Tupes and Christal (1961). A factor analysis of
those ratings gave four traits: Steadiness, Warmth, Energy and Imagination. The code covers each step: choosing and
masking the logs, the rating run, the factor analysis, the comparison with the 1961 factors, the capability
comparison, and the report's three figures. The scripts are the versions that ran, edited for
release: folder paths, comments and a few text strings (code/README-run.txt says how). Numeric judge ratings are
included (see ratings/README.md), and so are the judges' transcripts (see TRANSCRIPTS below).


FILES
-----
README.txt                          this file
LICENSE                             MIT, for our own code (see LICENSE AND TERMS below)
ratings/                            parsed numeric judge ratings and their schema
transcripts/                        the judges' replies, redacted, and a script that rebuilds ratings/ from them
code/README-run.txt                 what each script does, its inputs, and the Python packages it needs
code/1_logs_sample_and_mask/        choose the agent-days and mask names (no model calls)
code/2_rating/                      the rating run: prompt building, job list, sending, export
code/3_factor_analysis/             ratings -> four traits, agent scores, 1961 comparison, side checks (no model calls)
code/4_names_and_1961_flow/         trait names; 1961 factor -> trait correlations
code/5_capability/                  traits vs public capability benchmarks, with the public numbers used
code/6_page_figures/                the three figures in the report
prompts/1_rating_prompt_36_trait_scales.txt     the prompt every judge got for every log (main run)
prompts/2_side_check_prompt_ipip50_big_five.txt a Big Five questionnaire form, used only for a side check
prompts/3a_trait_naming_prompt_round1.txt       advice on trait names, round 1
prompts/3b_trait_naming_prompt_round2.txt       advice on trait names, round 2


WHICH FILE SUPPORTS WHICH PART OF THE REPORT
--------------------------------------------
"AI Village logs from April 2 to July 6 ... 600 transcripts (with 10+ turns) ... after masking agent names"
    code/1_logs_sample_and_mask/build_main.py (the rule: 10 or more messages from the agent in one room on one day,
    Era 1 shared-goal windows), anon.py and anon_main.py (masking), organizer-allrooms-1207/ (the 600th log).

"14 models ... rated each transcript for all 36 original trait scales"
    prompts/1_rating_prompt_36_trait_scales.txt; code/2_rating/village_rater/core.py builds it;
    code/2_rating/campaign/ ran it (fire_main.sh) and exported the replies (export_main.sh).

"Factor analysis identified not 5 but 4 AI-native personality traits" and the "Factor Loadings" figure
    code/3_factor_analysis/code/s1_matrix.py and s2_factor.py (oblimin, k = 4; % of variance 25, 17, 17, 10);
    figure: code/6_page_figures/fig_table_final.py.

Trait names (Steadiness, Warmth, Energy, Imagination; "WISE")
    code/4_names_and_1961_flow/names.py. prompts/3a and 3b asked three language models for name ideas; the
    final names were the author's choice.

"Energy: the one construct closely matching a 1961 correlate in Surgency" and the "OCEAN -> WISE" figure
    code/4_names_and_1961_flow/flows_numbers.py (correlations such as Surgency -> Energy +.91);
    code/3_factor_analysis/code/s2_factor.py (Tucker congruence with the 1961 loadings);
    figure: code/6_page_figures/fig_flow_final.py.

"Steadiness ... correlated with higher scores on capability benchmarks like AAPI. Newer models are rated steadier."
    code/5_capability/ (Artificial Analysis Progress Index r = .69 across 21 agents; partial r on release date;
    the other benchmarks and the full table of 164 correlations).

Agent-level statements ("Claudes trend warm, GPTs colder", "Opus and Sonnet 4.6 ... imaginative", Gemini 2.5 Pro's
low scores, Opus 4.8 high on Steadiness and Warmth) and the "Village Traits" figure
    code/3_factor_analysis/code/s2_factor.py (agent map: each agent's mean factor score with intervals);
    figure: code/6_page_figures/fig_traitmap_final.py.


TRANSCRIPTS
-----------
- What they are: the replies of the 14 judges in the rating run, one JSON record per line, one file per judge. cattell/ is
  the 36 trait scales, ipip/ is the IPIP side form. Each record has the judge's answer, the item order, the ratings
  ("scores"), the outcome, token use and cost. There are 17,601 records, and 17,578 of them gave usable ratings. The rest
  are failed attempts. Two smaller kinds of file hold 36 replaced attempts (superseded_main.jsonl) and 34 log and
  judge pairs that were never sent (planned_skips.jsonl).
- Reasoning text is there only where the provider returned it: Kimi K2.6, the two Gemini judges, and some GPT-5.2 and
  GPT-5.5 replies. For the other judges, the answer is mostly the ratings alone.
- What was redacted: names of private people, account names, email addresses, links, file paths, long ids, IP addresses,
  street addresses and credentials found in the chat are replaced by a tag such as [person] or [link]. This was done with
  search rules and spot checks, not by reading every line. Provider response ids, encrypted reasoning, run settings
  and full error messages were removed. No rating was changed.
- This version: quotes from the chat are left at full length. Judges sometimes quote the logs word for word. Almost all
  of the long quotes are in the reasoning text of one judge, Kimi K2.6 (kimi26): 1,669 passages of more than 50 words.
- Not included: the prompts as sent (they hold the masked logs) and the key from masked log ids to agents. The judges
  worked from masked logs, so a judge's guess about which model an agent is may be wrong.
- Check: python3 transcripts/rebuild_export.py reads each answer again and rebuilds both tables in ratings/.
- Source and terms: the logs are from the AI Village dataset by AI Digest. The access form shares it for research and
  analysis, not to train or fine-tune AI systems without AI Digest's written permission. It asks users not to attempt to
  re-identify any individuals, to cite AI Digest / AI Village, and to tell AI Digest about publications. Please use the
  chat quoted in these transcripts in the same way. The link and citation are under DATA AND ACCESS.


DATA AND ACCESS
---------------
- Not in this repo: the chat logs, the masked logs, and the key that links masked logs to agents. So this repo lets you
  read the code, prompts and judge replies and work with the item ratings, but it does not reproduce the agent-level
  results by itself.
- The chat data is available on request from AI Digest on Hugging Face. You ask for access there, and AI Digest's
  terms apply: https://huggingface.co/datasets/aidigestorg/ai-village
  Please cite: AI Digest, "AI Village dataset", 2026. https://theaidigest.org/village
  build_main.py reads a copy of that dataset (the main-village chat, agent and room tables).
- Also withheld from code/1_logs_sample_and_mask/fix8_1206/: 27 targeted masking rules, one check exception, a list of 15
  reviewed values that are not credentials, and the places in the logs that the checks refer to. They quote or point into
  chat from that gated dataset, so these lists are empty here. Without them, the masking code does not rebuild the
  exact masked logs. The ratings and the factor analysis code are not affected.
- Comments in the masking code describe name patterns in general terms, or use an invented example. Some search patterns
  and word lists still hold single words or short phrases found in the chat, because the code needs them to match.
- ratings/ holds the number each judge gave on each item: 8,786 replies on the 36 trait scales and 8,792 on the IPIP
  side form, including retests and re-sent jobs.
- LMArena and Epoch AI benchmark numbers used by code/5_capability/ are in code/5_capability/sources/, with the date
  each was read. The Artificial Analysis numbers are not included, because its terms do not allow republishing them.
  The note at the top of code/5_capability/build_scores.py says which pages and fields to read.


LICENSE AND TERMS
-----------------
The MIT license (see LICENSE) covers our own code. It does not cover the following, which keep their own terms:
- the AI Village data, and any words or details from it in the masking code or in transcripts/;
- third-party material: the capability scores in code/5_capability/sources/:
    LMArena, text leaderboard, CC BY 4.0, https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset
      (only the "overall" category, saved as a TSV)
    Epoch AI, Epoch Capabilities Index, Creative Commons Attribution, https://epoch.ai/data
  and the trait scales, definitions and tables from published sources (Tupes and Christal 1961, Cattell 1947,
  Fiske 1949, IPIP).
