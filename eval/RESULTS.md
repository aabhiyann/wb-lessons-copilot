# Evaluation results

Run `2026-11-01T21:29:26.392532+00:00` on serverless (`notebooks/06_eval.py`); model `databricks-gpt-oss-120b`; judge `databricks-gpt-oss-120b`.
Results file: `/Volumes/workspace/wb_lessons/raw/eval/results_20261101T212926Z.json`. MLflow experiment: `/Users/<your-email>/wb-lessons-experiment` (id 2934270219236835). No MLflow run was logged by runs 1 to 5: the eval logged one trace per case and the trace ids are in the results file (the experiment's only run, `7a94daf811ff43dd83786e269fcb4fc2` of Oct 30, is a phase 05 live run, not an eval). Since Nov 2 the notebook logs one run per eval with the summary metrics: run 6 (Nov 2, 17:27 UTC, `results_20261102T172726Z.json`) is MLflow run `660dd06beeec4861a599416a8d63b3b7` in that experiment.

## Full agent vs baseline

Baseline (ablation): plain hybrid search over all chunks with the description as the query, same leakage parameters,
no SQL similarity, no outcome balance, no history, no verify, same synthesize prompt.

| set / system | n | errors | first-draft citation pass | findings dropped | scope acc. | filter acc. (all fields) | anticipation (0–2) | leakage violations | target leaked | thin evidence | mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| design/full | 20 | 0 | 60% | 3% | 90% | 65% | n/a | n/a | n/a | 0% | 19.41 |
| design/baseline | 20 | 0 | 84% | 0% | 85% | n/a | n/a | n/a | n/a | 0% | 10.88 |
| backtest/full | 30 | 0 | 57% | 2% | n/a | n/a | 0.73 | 0 | 0 | 0% | 28.38 |
| backtest/baseline | 30 | 0 | 86% | 0% | n/a | n/a | 0.60 | 0 | 0 | 0% | 13.05 |

Anticipation score distribution (backtest/full): {'1': 22, '0': 8}

Anticipation score distribution (backtest/baseline): {'1': 16, '0': 13, '2': 1}

Design set rerun on its own (run 5, `results_20261101T221331Z.json`, 22:13 UTC, nothing else calling the endpoint), same code except that dates inside a row's text field became observable:

| set / system | n | errors | first-draft citation pass | findings dropped | scope acc. | filter acc. (all fields) | mean s |
|---|---:|---:|---:|---:|---:|---:|---:|
| design/full (run 5) | 20 | 0 | 81% | 3% | 100% | 70% | 21.40 |
| design/baseline (run 5) | 20 | 0 | 84% | 0% | 85% | n/a | 13.79 |

## Temporal check (history as of a date before a known later event)

5 cases; citations dated after the as-of date: **0**; cases whose findings mention a forbidden later-event term: **0**; errors: 0.

- t1 (as of 2023-06-30; before the Aug 2023 downgrade, the 2024 restructuring and the cancellation (credit cancelled May 2024; the Note on Cancelled Operation is dated Nov 2024)): latest history date returned ['2023-04-25'] (the catalogue date; since the Nov 2 rerun of 03b the timeline carries the ISR's header date 2023-04-24, D49), cited after as-of 0, forbidden mentions [], coverage incomplete
- t2 (as of 2023-12-31; after the downgrade, before restructuring and cancellation): latest history date returned ['2023-08-28'], cited after as-of 0, forbidden mentions [], coverage incomplete
- t3 (as of 2018-06-30; mid-implementation): latest history date returned ['2018-06-25'], cited after as-of 0, forbidden mentions [], coverage incomplete
- t4 (as of 2021-06-30; mid-implementation): latest history date returned ['2021-04-06'], cited after as-of 0, forbidden mentions [], coverage incomplete
- t5 (as of 2025-06-30; only the first ISR exists): latest history date returned ['2025-02-20'], cited after as-of 0, forbidden mentions [], coverage supported

## Procurement checks (3c)

- Water / South Asia: tool counts match SQL = **True**; SQL by event {'1': 17, '2': 2, '0': 9}; naive share signed within 365 days 0.464; rows approved before FY2020 in the table: 0 (must be 0)
- Farming and Agribusiness / all regions: tool counts match SQL = **True**; SQL by event {'1': 122, '2': 12, '0': 40}; naive share signed within 365 days 0.557; rows approved before FY2020 in the table: 0 (must be 0)
- Digital & AI / all regions: tool counts match SQL = **True**; SQL by event {'1': 51, '2': 5, '0': 3}; naive share signed within 365 days 0.576; rows approved before FY2020 in the table: 0 (must be 0)
- As-of 2021-01-01 re-derivation: {'n': 42, 'n_signed': 14, 'n_closed_without': 0, 'n_still_waiting': 28, 'by_horizon': {'6m': 0.242, '12m': 0.38, '18m': 0.504}, 'small_sample': False, 'global_practice': 'Water', 'region': None, 'as_of_date': '2021-01-01', 'coverage_note': "Projects approved on or after 2019-07-01 only (contracts data starts FY2020). Global Practice label from the project's dominant sector for 40 of 42 projects (IEG has not rated them yet); from IEG ratings for the rest."}

## ISR extraction (phase 03b)

See `eval/ISR_RESULTS.md`.

## How to read the table (written by hand from the results file)

This is eval run 4, the first after the D43 changes (open search beside the balanced one, copy-exact outcome facts, verifier fixes, and the baseline judged by the same verifier). Run 2 of October 31 is kept as `results_20261031T184014Z.json` and summarised in `docs/DATA_NOTES.md`; its numbers are quoted here where they changed.

- **Anticipation:** full agent mean 0.73 (22 cases scored 1, 8 scored 0, none scored 2) against the baseline's 0.60 (1 scored 2, 16 scored 1, 13 scored 0). Per case: tie in 20, full agent higher in 7, baseline higher in 3. By Global Practice (sum of scores, n): Water full 12 vs baseline 7 (n = 15); Farming and Agribusiness 8 vs 8 (n = 12); Digital & AI 2 vs 3 (n = 3). In run 2 the same judge had the baseline ahead, 0.70 to 0.63; between the two runs 23 full-agent cases kept their score, 5 went up and 2 went down, and the baseline moved too although only its shared prompt changed, so a 0.1 difference on 30 cases judged by a model is suggestive, not proof. What moved the full agent is the open search: evidence now includes lessons from projects outside the practice-and-region set, which is where the baseline's advantage came from.
- **First-draft verification pass (60% design, 57% backtest) and 2% findings dropped:** run 2 had 24%, 31% and 9%. Both systems are now checked by the same verifier (citations exist and are dated on or before the as-of date, rating words match the data for the nearest project id, every quoted number and date in an `observed` finding is in the data). Of the 13 failing backtest first drafts (problems read from the retry prompts in the traces): 9 problems were citation ids that are not in the input (the model citing a project id such as P044140, or a chunk id that was not shown), 7 were rating words that contradicted the data (P167246 called Moderately Satisfactory, data Satisfactory; P132173 called Moderately Unsatisfactory, data Unsatisfactory), 2 were dates, and 0 were numbers. The numbers category was run 2's largest (12 of 15), and most of it was the verifier's fault: procurement rows arrive from the warehouse with every value as a string, which the verifier did not read (D43). The baseline's 86% (84% design) replaces its earlier 93 to 100%, which only counted citation existence; its failures are never retried or pruned, so they stay in its answer.
- **Scope accuracy 90% (18 of 20; baseline 85%):** the two misses, dq10 and dq12, are not scoping decisions. Their understand calls got HTTP 429 (workspace output-tokens-per-minute limit on `databricks-gpt-oss-120b`) because the deployed app was being tested during the run; the traces show the `RateLimitError`. The client retries rate-limited calls since the commit after this run. The design-set rerun (run 5, table above) with nothing else on the endpoint scored 20 of 20 on scope, 0 errors, and a first-draft pass of 81% (3 failing drafts: dq01, dq05, dq20). The baseline's three misses in both runs are the three out-of-scope queries (dq17 to dq19): it has no scope step.
- **Filter accuracy on the 20 design queries:** run 4 Global Practice 15, region 17, country 18, all three 13, with dq10/dq12 counting as misses in every field; run 5 Global Practice 16, region 19, country 19, all three 14. The run 5 misses: dq02 (no country for a Nepal query), dq09 (Pakistan given South Asia; the expectation says the newer "Middle East, North Africa, Afghanistan, and Pakistan" region, and both labels exist in the data), dq11 (Mozambique coastal resilience read as Environment, expected another practice), dq13 and dq15 (Energy and Urban given where the set expects no Global Practice), dq20 (Honduras rural roads for coffee cooperatives read as Transport, expected Farming). Run 2 had 16, 20, 19 and 15. The expected values are the builder's and are under Abhiyan's review (`eval/design_queries.jsonl`).
- **Leakage: 0 violations in 30 backtest runs, target project leaked in 0; temporal: 0 citations after the as-of date, 0 forbidden later-event terms in 5 cases.** These are the numbers the leakage design (D14, D24) is for.
- **Coverage:** `supported` in 21 of 30 backtest runs (run 2: 9), `incomplete` in 9, `unavailable` in 0; no run took the thin-evidence exit. 7.7 findings kept on average (unchanged).
- **Latency:** 28.4 s per full run against 13.1 s for the baseline (two or three model calls and three searches against one call and one search).

## Latency by node and the retry (Nov 2, `eval/node_timings.py`)

Three runs of the demo query against the deployed app (Nepal digital preset, related P176543, as of 2025-10-01,
12:24 to 12:26 UTC, nothing else on the endpoint; `data/logs/nepal_run_*.sse`). Every step event carries the seconds
since the run began, so a node's time is the gap to the previous event (measured in the app's process, before the
network). Seconds:

| node | run 1 | run 2 | run 3 |
|---|---:|---:|---:|
| understand (model call) | 4.8 | 3.6 | 5.3 |
| find similar projects (SQL, two functions) | 6.1 | 2.5 | 2.5 |
| procurement (SQL, two functions) | 3.9 | 1.7 | 1.8 |
| retrieve evidence (three searches) | 3.2 | 1.5 | 1.4 |
| predecessor history (SQL + search) | 2.4 | 1.2 | 1.3 |
| synthesize, attempt 1 (model call) | 17.4 | 14.2 | 31.0 |
| verify (code) | 0.0 | 0.0 | 0.0 |
| synthesize, attempt 2 | | 10.9 | |
| total in the app | 37.8 | 35.6 | 43.3 |
| first draft passed / findings | yes / 9 | no / 7 | yes / 10 |

Model calls are 60 to 85% of a run; the SQL tools and the searches together take 5 to 16 s, most of it in the first run
after a deploy (warm caches thereafter). The verifier is free. The same split from MLflow trace spans of five Nepal
runs in eval runs 4 and 5 (dq02 twice, t1, t4, t5; the deployed app's own traces carry no spans, DATA_NOTES Nov 1):

| trace | total s | model calls s | searches s | SQL and glue s | model calls |
|---|---:|---:|---:|---:|---:|
| dq02, run 4 | 20.4 | 13.2 | 1.6 | 5.6 | 2 |
| dq02, run 5 | 27.0 | 20.3 | 1.3 | 5.3 | 2 |
| t1 | 55.3 | 45.9 | 2.1 | 7.4 | 3 |
| t4 | 45.8 | 39.8 | 0.8 | 5.2 | 3 |
| t5 | 46.3 | 39.2 | 1.2 | 5.9 | 2 |

**UI latency:** the browser receives each step as the app emits it (SSE, 15-second heartbeat); the clock in the UI
runs from Run to the result frame. The remaining difference between the UI clock and the app's total is the network
and the time to render, measured on the Step 7 live run below.

**Why first drafts fail, and what was changed.** Run 4's 13 failing first drafts (30 backtest cases): 9 cited a
project id instead of an item id, 7 misquoted a rating word, 2 a date (`How to read the table`). Live on Nov 2 the
same two causes appeared: "citation 'P144140' is not in the evidence given" (the procurement row is `proc:P144140`)
and, in run 2 above, "says P155645 was rated Moderately Satisfactory, data says Satisfactory". The first cause has an
unambiguous repair: a bare project id that can only mean one citable item of that project (its procurement row, its one
passage, its one event) is mapped to that item before verification (D46, `normalize_citations`, no prompt change). The
second has no safe code repair: the verifier is right to fail it, and the prompt already says to copy the rating word.
Before/after on the backtest: run 4 first-draft pass 57% (17 of 30) with the old normalisation; run 6 (Nov 2, 17:27 to
18:29 UTC, `results_20261102T172726Z.json`, MLflow run `660dd06beeec4861a599416a8d63b3b7`, the first eval logged as a run)
with D46 and nothing else changed in the agent:

| set / system | n | errors | first-draft pass | retry rate | findings dropped | anticipation (0–2) | leakage | mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| backtest/full, run 4 | 30 | 0 | 57% (17) | 43% | 2% | 0.73 | 0 | 28.4 |
| backtest/full, run 6 | 30 | 0 | 63% (19) | 37% | 2% | 0.63 | 0 | 39.0 |
| backtest/baseline, run 4 | 30 | 0 | 86% (26) | n/a | 0% | 0.60 | 0 | 13.1 |
| backtest/baseline, run 6 | 30 | 0 | 60% (18) | n/a | 0% | 0.60 | 0 | 18.8 |

**Honest reading:** the net change is two cases, but 14 of the 30 cases flipped (8 up, 6 down), and the baseline, which
D46 does not touch, fell from 26 to 18 passing first drafts on the same day with the same code. The day's model behaviour
moved more than the repair did; the endpoint was also slower (39 s against 28 s per run). D46 removes one failure cause
when it occurs; this run cannot show how often it occurs, and the anticipation score moved from 0.73 to 0.63 for the
full agent with the baseline unchanged at 0.60, within the judge noise described above. The temporal check was clean
again (0 citations after the as-of date, 0 forbidden terms, 5 of 5), the design set scored 95% on scope (19 of 20, 0
errors) with first-draft pass 50% (run 4: 60%). The reported headline stays run 4; run 6 is the before/after for D46
and says: do not expect a visible speed-up from it.

## Citation support (Nov 2, `eval/support_check.py`, judge `databricks-meta-llama-3-3-70b-instruct`)

What the live verifier checks is that a cited id exists, is dated on or before the as-of date, and that rating words and
numbers are in the data. It does not check that a cited passage *says* what the finding says. This section measures
that on the run-4 backtest findings (30 cases, full agent and baseline), one judge call per finding with all its cited
passages, labels `supported` (the passages state the claim; paraphrase allowed; a rating word or project id taken from
the outcome facts does not count against it), `partial` (part is in the passages, the rest is added or stretched),
`unsupported`. Findings that cite only structured rows (procurement rows, the benchmark row) are the verifier's
domain and are not judged here. Output `eval/results/support_meta-llama-3-3-70b-instruct_results_20261101T212926Z.json`
(558 s on the laptop).

| system | findings | judged against passages | supported | partial | unsupported | supported | supported or partial |
|---|---:|---:|---:|---:|---:|---:|---:|
| full agent | 230 | 174 (56 cite rows only) | 70 | 22 | 82 | 40% | 53% |
| full agent, design questions left out | | 107 | 53 | 17 | 37 | 50% | 65% |
| baseline | 228 | 226 (2 passages not found) | 108 | 23 | 95 | 48% | 58% |
| baseline, design questions left out | | 150 | 94 | 12 | 44 | 63% | 71% |

By type, full agent (supported / partial / unsupported): recurring lessons 24 / 11 / 9; risks 23 / 2 / 12; success factors
6 / 4 / 15; design questions 17 / 5 / 45; procurement 0 / 0 / 1. Baseline: recurring lessons 39 / 3 / 9; risks 38 / 1 / 10;
success factors 17 / 8 / 25; design questions 14 / 11 / 51.

**Read as:** by this judge, half of the full agent's passage-cited statements (questions left out) are fully backed by
what they cite, and the plain-search baseline does better, 63%. The two weak groups are the same in both systems and
worse in the full agent: *success factors*, where the finding attributes an outcome to a cause ("the PBF system was a key
driver of the Highly Satisfactory outcome") that the passage describes without the attribution, and *design questions*,
which are questions rather than claims, so the judge mostly cannot call them supported. The verifier catches none of
this: a wrong attribution with a real citation id and a correct rating word passes. The baseline's higher share fits
its design: it quotes single passages; the full agent is asked to contrast and generalise across projects, which is
where the stretching happens.

**Hand check, how it is set up (Nov 2, evening; `eval/make_blind_sheets.py`, `eval/merge_hand_checks.py`).** Two blind sheets,
no judge label or reasoning on them. Set 1 (`eval/support_hand_check_blind.md`): the 10 findings above. Set 2
(`eval/support_hand_check_blind_2.md`): 8 full-agent findings not in set 1 that cite exactly one passage shorter than
1,500 characters, drawn at random with seed 20261102 from the 18 eligible (Abhiyan asked for passages under 800
characters; only 2 of the 101 single-passage findings have one that short, since the chunker aims at about 1,000 to
1,500 characters; eligible by threshold: 800 gives 2, 1,000 gives 4, 1,200 gives 8, 1,500 gives 18). The filter limits
what set 2 can say about longer passages and about findings that combine several passages, which is where the
cross-project stretching happens (above): set 2 measures the judge on the easy end. Readers: Abhiyan on both sets, a
second reader on set 2 only, each separately; readings are kept per reader in `eval/support_hand_check_readings.csv`
with the judge's labels in separate files, and two AI readings of set 1 (two AI assistants) are recorded there
as AI readers, not as human ones. Agreement is reported per reader against the judge, between the two humans, and with
the n for each; the judge-vs-reader figures stay hidden (`--reveal`) until both readers are done.

**The passage text the readers see is exactly what the judge saw**, the chunk text cut at 3,500 characters (checked
by `make_blind_sheets.py` against the passage cache; no passage in either set reaches the cut, so all are whole), with
one exception that is recorded: the first version of the set-1 sheet (Nov 2, afternoon) cut each passage at 1,500
characters, and 10 of its 13 passages lost between 18 and 779 characters. Abhiyan's quick first pass on set 1 was read
on that cut sheet and is recorded as such in the readings file; the sheet was regenerated with the full judge text
before any other reader saw it.

**Hand check, results (Nov 2, evening; `.venv/bin/python eval/merge_hand_checks.py --report --reveal`).** Set 2 was
scored blind by Abhiyan (careful pass) and a second reader, separately, and the two came out identical; set 1 by Abhiyan
only, the quick first pass on the cut sheet (above). The two AI readings of set 1 are listed for comparison, not as
human calibration. Kappa is linearly weighted Cohen's kappa over the three levels.

| pair | set | n | exact | within one level | weighted kappa |
|---|---|---:|---:|---:|---:|
| abhiyan vs second_reader | 2 | 8 | 8 (100%) | 8 | 1.00 |
| judge vs abhiyan | 2 | 8 | 4 (50%) | 7 | 0.23 |
| judge vs second_reader | 2 | 8 | 4 (50%) | 7 | 0.23 |
| judge vs abhiyan, quick pass | 1 | 10 | 5 (50%) | 10 | 0.50 |
| judge vs AI assistant | 1 | 10 | 7 (70%) | 10 | 0.70 |
| judge vs other assistant (AI) | 1 | 10 | 4 (40%) | 10 | 0.40 |

Labels on set 2: judge 4 supported, 2 partial, 2 unsupported; both readers 4 supported, 3 partial, 1 unsupported. The
four disagreements: bt_P104164 finding 7 and bt_P132652 finding 4 (design questions, interpretation), judge supported,
readers partial; bt_P124018 finding 1 (recurring lesson, documented), judge partial, readers supported; bt_P117449
finding 7 (design question, documented), judge unsupported, readers supported, the one two-level gap. The four
agreements: bt_P104164 finding 2 (success factor, partial), bt_P117449 finding 3 (risk, unsupported), bt_P124018
finding 0 and bt_P152698 finding 0 (recurring lessons, supported). Pooled over both sets, judge vs Abhiyan is 9 of 18
exact and 17 of 18 within one level.

**Read as:** the judge's level is backed; its individual labels are not. On the 8 single-passage findings the readers
and the judge both call exactly half fully supported, so the shares in the table above can be read as a level. On
*which* findings, the judge agrees with the two readers on half (kappa 0.23, weak), and the disagreements run both
ways: twice the judge is more generous than the readers, twice stricter, three of the four on design questions. So
the judge is not fit to gate single findings live, and the per-type shares (success factors, design questions) carry
the same per-finding uncertainty. Caveats: n is 8 and 10; set 2 is single passages under 1,500 characters, the easy
end, so it says nothing about the multi-passage findings where the taxonomy places the cross-project stretching; the
set-1 reading is a quick pass on a cut sheet; two readers agreeing on all 8 is what was reported, and at n=8 it does
not show that the rule is unambiguous. The judge saw only the cited passages, not the outcome facts or rows the model
also had, so a finding that correctly combines a passage with the outcome table can be marked partial. Ratings and
numbers were already verified; this measures the prose.

**What follows, and what does not:** the hand check backs the judge's level and not its per-finding labels, so the
support shares stand as a measurement of the level, and this judge is not added to the live path as a gate on single
findings. No change to the live path or the prompt before Thursday (Abhiyan's rule); the next experiment, on what
success-factor findings assert rather than how they word it, is written in the proposal. The cheapest fix remains the
synthesize prompt (a documented finding restates what the passage says and adds no cause or outcome the passage does
not state), a prompt version and a rerun; a live support check would need a judge that agrees with readers on more
than half of single findings first. Recorded in D47.

**The prompt rule, measured (Nov 2, `eval/grounding_compare.py`, full table in `eval/GROUNDING.md`).** Prompt v1.2 adds
one rule to v1.1: causal wording ("because", "led to", "drove", "key factor", ...) only where the cited passage states the
cause; otherwise describe the association, or label the finding interpretation and phrase it as a hypothesis. Both
prompts ran twice on the same 30 run-4 synthesize inputs, frozen from the traces (25 of 30 byte-identical replays),
interleaved in one session, with retrieval, ranking and verify untouched (`eval/results/grounding_20261102T203446Z.json`,
3,676 s on the laptop).

| prompt, repeat | cases | first-draft pass | findings / case | interpretation | causal and not interpretation | supported | supported or partial | anticipation gpt-oss / llama |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v1.1, 1 | 30 | 20 | 7.6 | 21% | 17 | 46% | 60% | 0.60 / 0.73 |
| v1.1, 2 | 30 | 22 | 7.8 | 22% | 17 | 42% | 54% | 0.67 / 0.73 |
| v1.2, 1 | 27 (3 generator errors) | 20 | 8.3 | 18% | 8 | 50% | 61% | 0.52 / 0.74 |
| v1.2, 2 | 30 | 16 | 7.5 | 21% | 11 | 44% | 52% | 0.70 / 0.80 |

The rule halved the unlabelled causal claims (17 and 17 to 8 and 11) and changed nothing else for the better beyond the
judge's own noise: supported share moved 2 to 4 points per paired repeat, inside the 4-point gap between the two v1.1
repeats; gpt-oss anticipation fell to 0.52 in one repeat; one repeat lost 3 cases to empty or invalid generator output
and the other passed first-draft verification 16 of 30 times against 20 and 22. Success factors stay mostly unsupported
under both prompts (2 to 7 of about 26), so the problem is what those findings assert, not only the verb. **Not shipped:
v1.1 stays live** (Abhiyan's rule: support up in both repeats, anticipation within the spread, hand check scored). D47.

### Where the support failures are (Nov 2, `eval/support_failures.py`, run-4 file, no new model calls)

| system | subset | judged | supported | partial | unsupported | supported | supported or partial |
|---|---|---:|---:|---:|---:|---:|---:|
| full | questions out | 107 | 53 | 17 | 37 | 50% | 65% |
| full | questions and success factors out | 82 | 47 | 13 | 22 | 57% | 73% |
| full | questions out, cites one project | 80 | 46 | 10 | 24 | 57% | 70% |
| full | questions out, cites two or more projects | 27 | 7 | 7 | 13 | 26% | 52% |
| baseline | questions out | 150 | 94 | 12 | 44 | 63% | 71% |
| baseline | questions and success factors out | 100 | 77 | 4 | 19 | 77% | 81% |
| baseline | questions out, cites one project | 94 | 63 | 6 | 25 | 67% | 73% |
| baseline | questions out, cites two or more projects | 56 | 31 | 6 | 19 | 55% | 66% |

- **Success factors carry the gap.** With questions and success factors left out, 57% of the full agent's findings and
  77% of the baseline's are fully supported (Abhiyan's reading of the table, confirmed). Recurring lessons and risks:
  55% and 62% (full) against 77% and 78% (baseline).
- **Cross-project findings are the weak form.** A full-agent finding whose citations span two or more projects is
  fully supported 26% of the time against 57% for one project; the baseline shows the same direction, 55% against 67%.
  The full agent is asked to contrast and generalise, which is where it stretches; the 27 such findings are a quarter of
  its claims.
- **Judge blind spot.** The judge saw only the cited passages, not the outcome-facts line or the procurement rows the
  model also had. Of the full agent's 104 partial or unsupported findings, 3 also cite a structured row and 33 quote an
  outcome-facts rating ("Highly Satisfactory", "efficacy rated Modest"); 34 either. Baseline: 37 of 118 quote a rating,
  none cites a row. The judge was told a rating taken from elsewhere does not count against the finding, but its
  reasoning names the missing rating in most of those 33, so some of them are the judge's miss, not the model's.
- **Error taxonomy (the AI assistant's reading of the 104, not a measurement; `eval/support_failure_taxonomy.csv`, the `judge_disagreement` column holds the human reading where a hand-checked finding is in the sheet: 4 set-2 findings, 2 of them against the judge, and 5 set-1 findings from the quick pass, 4 against the judge, all by one level):**

| category | count | mostly |
|---|---:|---|
| design question whose premise the passage states; the judge scored the question as a claim | 36 | all design questions |
| topic matches, the conclusion or generalisation is not stated | 28 | 11 lessons, 11 questions with a premise not in the passage, 6 risks |
| outcome or rating attributed to an activity the passage only describes | 23 | 13 success factors, 6 risks |
| true facts, often from two projects, combined into a link no passage states | 12 | 5 success factors, 4 lessons |
| leans on a structured row or an outcome-facts rating the judge did not see | 5 | 2 lessons, the one procurement finding |
| a claim that should have been a design question | 0 | the prescriptive content already lands in the questions |

  Read together: 36 of the 104 are questions the judge could not call supported by construction, and 5 more are the
  judge's blind spot; the 63 that remain are the model's, and 35 of those (attribution and combined links) are the
  causal and comparative claims that the success-factor type invites. That is what the v1.2 prompt rule aimed at, and
  it halved the unlabelled causal wording without moving this judge (above).

- **Three examples for the interview** (finding, what the cited passage says, label):
  1. *Success factor, P160717* (case bt_P104164): "The introduction of a Performance-Based Financing (PBF) system was
     highlighted as a key driver of the Highly Satisfactory outcome." The lesson passage says PBF "proved to be an
     innovative approach to enhancing performance" and "led to production of quality statistics"; "Highly Satisfactory"
     is the outcome-facts rating. Judge: unsupported. The AI assistant's category: outcome attribution, and a candidate for judge
     disagreement, since the passage is itself causal about performance, just not about the rating.
  2. *Recurring lesson, P071259* (case bt_P149091): "Inclusion of performance-based incentives, such as the Performance
     Enhancement Agreement (PEA), was linked to improved financial sustainability and service delivery." The efficacy
     passages report "The PEAs have been successfully implemented" and, separately, "LWSC's sustainability has improved
     as a result of its much improved financial position". Judge: unsupported. Category: true facts combined into a link.
  3. *Recurring lesson, P114264* (case bt_P154447): "Projects that revised their development objectives during
     implementation, such as the Ghana Commercial Agriculture Project, still achieved a Satisfactory IEG outcome." The
     objectives passage states the PDO was revised twice; the rating is from the facts line the judge never saw.
     Judge: unsupported. Category: judge blind spot.

## Judge vs judge (second model), and judge vs human

**Second judge, measured (`eval/rejudge.py`, Nov 2, `eval/results/rejudge_meta-llama-3-3-70b-instruct_results_20261101T212926Z.json`):** the same 60 sets of findings from run 4 (30 full, 30 baseline), the same prompt, judged by `databricks-meta-llama-3-3-70b-instruct` instead of `databricks-gpt-oss-120b`.

| | gpt-oss-120b (run 4) | llama-3-3-70b (rejudge) |
|---|---:|---:|
| full agent, mean (0–2) | 0.73 | 0.77 |
| baseline, mean (0–2) | 0.60 | 0.77 |
| full vs baseline per case: tie / full higher / baseline higher | 20 / 7 / 3 | 24 / 3 / 3 |
| score distribution, full | 0: 8, 1: 22, 2: 0 | 0: 7, 1: 23, 2: 0 |
| score distribution, baseline | 0: 13, 1: 16, 2: 1 | 0: 7, 1: 23, 2: 0 |

Agreement between the two judges over the 60 judgements: exact 77%, within one point 100%, linearly weighted Cohen's kappa 0.47 (moderate). What this says: the second judge sees no difference between the full agent and the plain-search baseline on lesson anticipation (24 ties, 3 each way), and scores the baseline higher than the first judge did. The 0.73 against 0.60 of the headline table is therefore one judge's view; the second judge's view is a tie. The anticipation metric should be read as "both systems anticipate about three quarters of a point on a 0 to 2 scale", not as a ranking, until a human scores the hand check. What the full agent adds is still not measured by this judge: citations checked for existence, date, rating words and numbers, the as-of discipline, the predecessor history and the benchmark, none of which the baseline has.

**Judge vs human:** _pending. Abhiyan scores `eval/hand_check.csv` (10 backtest cases, written from run 2; the case ids and target lessons are unchanged in run 4); agreement with each judge is then computed and reported here._

## Examples (good, bad, thin evidence)

- **Full agent 1, baseline 0:** bt_P091092, Water, Moderately Unsatisfactory, as of FY2023, trace `tr-6932692c670c62adf7fe1fe6643dfae7`; bt_P117449, Water, Highly Unsatisfactory, as of FY2025, trace `tr-8cece4b3347d6d3193589a3e556f7ad6`; bt_P147009, Farming and Agribusiness, Moderately Satisfactory, as of FY2026, trace `tr-2c109c8568ad8990df12e44aab9e4669`; bt_P149091, Water, Moderately Satisfactory, as of FY2025, trace `tr-dcad2af8076f829a3e3c07faa43724a9`. Seven such cases in all. The three where the baseline was ahead: bt_P125999 and bt_P155235 (full 0, baseline 1; both in the error analysis below) and bt_P161490, Farming and Agribusiness, where the baseline got the run's only 2 against the full agent's 1.
- **No case scored 2 for the full agent in this run** (run 2 had one, bt_P119085, trace `tr-9aef32723a7bebf47b4e8bbd019f5b8a`; in run 4 that case scored 1 after its first draft lost two rating words). The judge gives 2 only when every target lesson is anticipated; one 2 in 60 judgements across both runs says how strict that is.
- **Bad (anticipation 0):** bt_P155235, Digital & AI, Moderately Satisfactory, as of FY2024, in both runs. The target lessons are generic (long-term technical assistance, flexible training, research on the IT sector); the findings are specific to regional broadband, procurement and PPP models. Retrieval was on topic and the findings verified; the lessons IEG drew were at a different altitude.
- **Thin evidence:** none of the 30 backtest or 20 design runs took the thin-evidence exit (0%).
- **Judge disagreement across runs:** bt_P119085 went from 2 to 1 and bt_P125999 from 1 to 0 with similar findings; the two down-moves are within what the judge's own noise looks like.

## Error analysis (5 worst backtest cases)

Labels, from reading target lessons against findings: bt_P155235 **altitude mismatch** (findings specific and verified, target lessons generic; same in run 2). bt_P125999 **retrieval miss** (target: water-pricing reform and farmer financing products; evidence covered institutional capacity and market linkage). bt_P133326 **retrieval miss** (target: the METT tool, public infrastructure, market linkage; findings: PDO alignment and contract metrics; same in run 2). bt_P147827 **retrieval miss** (target: adaptive subsidy design, financial and operational models for treatment plants; findings generic service-delivery and contract timing). bt_P150351 **retrieval miss** (target: close policy dialogue and a broader results framework; absent from the evidence). None is a generation error: every kept finding verified. Three of run 2's worst five (bt_P129408, bt_P104164, bt_P153604) are no longer in the bottom five; the open search is the only retrieval change between the runs.

- bt_P155235 (Digital & AI, Moderately Satisfactory, as of FY2024): anticipation 0, coverage incomplete, thin=False, relaxed=True, findings 12. Judge: The assistant findings discuss regional broadband approaches, procurement, and PPP models, but do not anticipate the need for long-term technical assistance, flexible training mixes, or further research on IT/ITES sector
- bt_P125999 (Farming and Agribusiness, Satisfactory, as of FY2023): anticipation 0, coverage supported, thin=False, relaxed=False, findings 10. Judge: The assistant findings do not mention water‑pricing reforms or the need for farmer financing products, so the first two actual lessons are not anticipated. It only loosely references institutional capacity and market lin
- bt_P133326 (Farming and Agribusiness, Satisfactory, as of FY2024): anticipation 0, coverage supported, thin=False, relaxed=False, findings 8. Judge: The assistant findings discuss PDO formulation, alignment, and contract metrics, but do not address the METT assessment tool, infrastructure improvements, or the detailed market linkage strategies that constitute the act
- bt_P147827 (Water, Satisfactory, as of FY2026): anticipation 0, coverage incomplete, thin=False, relaxed=False, findings 8. Judge: The assistant findings discuss generic issues like service delivery strengthening, risk of instability, and contract timing, but they do not mention adaptive subsidy design, financial/operational models for STPs, or inte
- bt_P150351 (Water, Satisfactory, as of FY2023): anticipation 0, coverage supported, thin=False, relaxed=False, findings 8. Judge: The assistant findings do not mention the importance of close policy dialogue with authorities, so the first lesson is not anticipated. They also do not discuss the need for a broader results framework covering service d

## Limitations of this eval

- The anticipation judge is an LLM. A 10-case hand check (`eval/hand_check.csv`) exists for measuring its agreement with a human; until it is scored, the judge is uncalibrated.
- The backtest ground truth is the IEG lesson text, which is often one paragraph per evaluation; partial anticipation is common and scored 1.
- Design-query expectations were written by the builder and are still to be reviewed by Abhiyan; they test scoping, not answer quality. dq02's text was corrected on Nov 2 after run 5 (it had given the new Nepal project its predecessor's broadband component and a US$150m figure; `docs/demo_facts.json`); runs 4 and 5 ran on the old text and their numbers stand as produced.
- The leakage check verifies that the tools' outputs respect the as-of and exclusion parameters the filters set (no similar project, passage or history row dated after the as-of date; the target project absent). It is a consistency check of the pipeline against its own parameters, not an independent audit of the data; the temporal check is deterministic term matching, without a judge.
- The headline design/full row of run 4 has 15 first-draft values, not 20: dq10 and dq12 failed on a rate limit and the three out-of-scope queries have no draft. Two more rows ended with 0 findings: dq20 (first draft failed, nothing survived) and dq04, which the verifier of that build counted as a pass with 0 findings because the model call itself had failed; that reporting bug was fixed after the run (DATA_NOTES, Nov 1). The clean design rerun (run 5) is the row to quote for scope and filters.
- Document text covers three Global Practices evaluated FY2015+; evidence outside that is lessons-only by construction.
- The projects download (v2 API, Oct 31) is missing 160 of the 22,729 ids the API lists, the ids skipped when a live
  index was paged in default order (Nov 2 check, sorted listing, `scripts/list_project_ids.py`). This is a known
  ingestion defect, not a harmless duplicate drop: 60 of the missing projects are IEG-rated and absent from the
  comparables pool, so queries in the practices and regions they fall in (Energy and Macroeconomics in East Asia and
  Africa most of all) can get a different similar-projects set and base rate than a complete download would give.
  Neither demo query is affected (none is Digital or Water in South Asia; none with contracts is in a demo benchmark
  cohort). The fix, after every download, is to reconcile the id set against a sorted listing and re-fetch the missing
  ids before loading bronze; the tables are not rebuilt before Thursday. The v3 API lists 5,496 more projects, mostly
  pipeline and 2026 approvals, including the demo's own P511767, which the v2 API omits; the as-of date and the
  evaluated-only rule would exclude it from a design-stage run anyway.
- Procurement benchmarks use contracts signed since FY2020 only (left truncation handled by the approval cutoff, not by data).
