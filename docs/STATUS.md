# Status against the Definition of Done (Nov 2, 2026, evening; first version at midday)

Written from the phase prompts in `prompts/`, the plan, the eval files and the deployed app. "Done" means the
item is met with evidence in the repo or on the live app; "partly" means something is missing from what the
prompt asked; "not done" means nothing yet. Evidence names the file or the live check.

## Phase table

| Phase | Definition of Done item | Status | Evidence |
|---|---|---|---|
| 00 Preflight | `docs/PREFLIGHT.md` has check / result / evidence / decision table | done | 19 table rows in `docs/PREFLIGHT.md` |
| 00 | D3 and D12 closed with reasons | done | `docs/DECISIONS.md` D3 (laptop downloads to a Volume), D12 (`gpt-oss-120b`, fallback named) |
| 00 | `docs/DATA_SOURCES.md` VERIFY items resolved or explicitly open | done | one VERIFY left, marked as such (CPIA codes in WDI, for the proposal, not built) |
| 01 Download | Tests pass | done | `tests/test_parsers.py` in the 167 passing Python tests (run Nov 2) |
| 01 | A `--limit 10` test run of the documents download before the full run | partly | the scripts take `--limit`; no record of the test run in the notes, only the full run's manifest |
| 01 | `MANIFEST.json` with real counts and failure counts | done | `data/raw/MANIFEST.json`: projects 22,569; ratings 12,641; lessons 9,103; documents 1,126 (114 failures); contracts 296,096; history 53 |
| 01 | Three projects spot-checked across sources | done | `spot_check` block in the manifest: P006553, P008051, P009121 |
| 01 | Files in the Volume | done | bronze tables loaded from `/Volumes/workspace/wb_lessons/raw` with the manifest counts (`docs/DATA_NOTES.md`, phase 02) |
| 01 | New choices in DECISIONS | done | D29 (download rules, newest document), D26 |
| 02 Lakehouse | All tables exist; row counts consistent with the manifest, drops explained | done | `docs/DATA_NOTES.md` phase 02: counts per layer, dedupe and drop notes |
| 02 | DQ report with real join-coverage numbers | done | DATA_NOTES: 99.5% of rated projects in the Projects API, 62.9% with a lesson, 9.5% with contracts, 97.7% of in-scope projects with document text |
| 02 | `gold_project_profile` Water / South Asia rows pasted | done | DATA_NOTES "Sample: Water projects in South Asia (77 rows; 5 newest)" |
| 02 | Decisions: successful threshold, multi-country, lesson splitting | done | D31, D32, D30 |
| 03 Index | Real counts: chunks by source type, average tokens, index rows = table rows | done | DATA_NOTES: lesson 13,388 / icr 10,922 / icrr 18,957 (+151 history); 43,418 indexed = 43,418 rows |
| 03 | Smoke-test results with an honest note | done | DATA_NOTES: 24 hybrid queries, no filter violations, 0.21 to 2.29 s; what looks good and what does not |
| 03 | Decisions: chunk size, overlap, patterns, dedupe, hybrid, TRIGGERED | done | D34, D36 (figures re-measured Nov 2) |
| 03b ISR history | Tables exist with real counts | done | `silver_isr_reports` 53, `silver_isr_observations`, `gold_change_events` 37 (`eval/ISR_RESULTS.md`) |
| 03b | `eval/ISR_RESULTS.md`: accuracy per field, self-consistency, change-event reproduction, method | done | Nov 2 run (15:55 UTC): parser, LLM and `ai_extract` each 65/65 values; parser 65/65 pages; 205/205 agreement; 1 self-consistency flag (genuine); 9/9 events over 7 consecutive pairs |
| 03b | Gate outcome recorded in D17 | partly | 13 records (Samoa 3 + 6 more added Nov 2 from the PDF pages); `verified_by` still null on all 13: D17 waits for Abhiyan's confirmation (`reference/VERIFY_CHECKLIST.md`) |
| 03b | P176543 timeline matches the reference change events | done | 5 of 5 on P176543; 9 of 9 across the set (`eval/ISR_RESULTS.md`) |
| 04 Tools | Functions exist with comments; wrappers pass tests | done | `src/agent/tools.py`, `tests/test_tools.py` |
| 04 | Integration output in DATA_NOTES (real rows, real base rate) | done | DATA_NOTES phase 04: `find_similar_projects` top 10, `rating_breakdown` 73.5% / 77.9% |
| 04 | Decisions: scoring weights, close-match threshold, leakage parameters | done | D38, D14 |
| 05 Agent | All tests pass | done | 167 Python tests, Nov 2 |
| 05 | The 5 examples run with latency and trace links, honest notes | done | DATA_NOTES phase 05: six examples, seconds per run, what verify dropped and why; trace ids in the eval section |
| 05 | Vague and out-of-scope examples show the stop conditions | done | DATA_NOTES phase 05 table: vague 1.5 s, out_of_scope 1.3 s, both `unavailable` |
| 05 | Decisions: thresholds, k values, prompts | done | D39, D43, D44 |
| 06 Eval | RESULTS has the table, judge/human agreement, 3 examples with traces, error analysis, limitations | partly | support judge vs human done (two readers, Nov 2 evening); anticipation judge vs human still pending (hand check unscored); second judge measured instead |
| 06 | Every number from a run in this phase; MLflow run IDs listed | partly | run timestamps, results files and per-case trace ids are listed; runs 1 to 5 logged no MLflow run (checked Nov 2: the experiment holds one unrelated Oct 30 run), so RESULTS.md says so; the notebook now logs one run per eval for the next run |
| 06 | Where the baseline wins the table shows it and says why | done | run 4 first-draft pass 86% vs 57% explained; second judge's tie reported as such |
| 07 App | Deployed app works for the two demo queries, thin evidence, out of scope | done | Nepal digital: many runs, latest Nov 2 (8 findings); Nepal water preset: Nov 2 live run, Water / South Asia / Nepal / IPF with P143036 ticked, 25 similar, 12 passages from 5 projects (2 successful, 3 unsuccessful), 18 reports in the timeline, 8 findings after one retry, coverage supported; thin: `eval/results/deployed_ask_thin.txt`; out of scope: "Write me a poem" gave "Outside scope" live on Nov 2 |
| 07 | Tests pass | done | 167 Python + 19 frontend |
| 07 | Screenshots in `docs/screenshots/` | done | 00 to 13 and `demo.gif`; 00, 02 retaken, 03, 04, 13 added Nov 2 (building state, verify loop, contrast panel) |
| 07 | PLAN note on the 24-hour auto-stop and the redeploy command | done | `docs/PLAN.md` "App deploy and redeploy" |
| 08 Demo and docs | README numbers match RESULTS exactly | done | table rows copied byte for byte; checked in the Nov 2 deliverables review |
| 08 | Demo script timed at about 3 minutes in a dry run | not done | `docs/DEMO_SCRIPT.md` has the log table to fill; no dry run yet |
| 08 | Practice session done | not done | `docs/QA_PRACTICE.md` written; session not held |
| 08 | Email to the reviewer drafted, no em dashes | done | `docs/EMAIL_DRAFT.md`, 0 em dashes |
| 08b Proposal | Every component has a Built / Prototype / Proposed marker | done | every module heading in `docs/TECHNICAL_PROPOSAL.md` carries one |
| 08b | Numbers match the eval files exactly | done | checked in the Nov 2 deliverables review; second-judge caveat included |
| 08b | No em dashes | done | `grep -c "—"` gives 0 |
| 08b | Abhiyan has read it and can explain each module in two minutes | not done | not yet read end to end |
| 08b | `TECHNICAL_PROPOSAL.pdf` exported with diagrams | done | 9 pages, committed Nov 2, mermaid rendered (`scripts/export_proposal.py`) |

Totals: 40 items; 33 done, 4 partly, 3 not done. The four partly items: the `--limit 10` test run (unrecorded), the D17
gate (13 records entered, none confirmed by a person), anticipation judge vs human (hand check unscored; the support judge's hand check is done), MLflow run ids (none were
logged by runs 1 to 5; stated in RESULTS.md, logged from the next run on). The three not done need Abhiyan: the timed dry
run, the practice session, reading the proposal.

Repository sharing (Nov 2): history scanned, no secrets; fresh clone passes 181 tests from the README install line; result files now tracked under `eval/results/`; what is left is in `docs/SHARING.md` (a licence, your call). Since the evening version: Abhiyan's seven-step brief done (facts pinned, citation support measured, node timings and D46 with eval run 6, UI review, summary-first layout, verification); earlier that day D17 extended to 13 records with a notebook rerun (parser, LLM and `ai_extract` 65 of 65);
the verify loop, elapsed clock, base rate, "Copy as PAD notes" (since Nov 2 late "Copy as draft PAD notes", beside the summary, D49) and the contrast panel shipped (Abhiyan's four frontend
items); the contrast banner is written from counts; accessibility audit clean in both themes.

Is the eval report behind? `eval/RESULTS.md` is current with everything measured; the one open line is the anticipation judge vs
human, which waits for the scored hand check. Citation support (whether a cited passage backs its finding) is
measured (run 4, one judge; hand-checked Nov 2 evening by two readers: the level holds, the per-finding labels agree on half) and the one-rule prompt fix was tried on frozen inputs and not shipped
(`eval/GROUNDING.md`, D47). The technical proposal matches the eval files, the Nov 2 ISR numbers and the support
measurement; it carries the support hand-check line; the anticipation line waits.

## What is left, in priority order, with time estimates

### Protected core (the minimum demo)
All six items of the protected core are built and work on the deployed app. What is left protects the demo itself.

1. **Demo-day redeploy and warm run** (Thursday morning, 10 min): `scripts/demo_morning.sh`; the app auto-stops 24 h after each start.
2. **Timed dry run of `docs/DEMO_SCRIPT.md`** (20 min, Abhiyan, any day before Thursday): fills the timing log; the synthesis retry can push a run to two minutes, so the script's backup path should be rehearsed once.
3. **Trace inspection for the deployed app** (core item 5): the app's traces reach the experiment without spans, so the demo shows a notebook trace. Fix is Unity Catalog trace storage (adds tables; needs Abhiyan's yes), about 1 h including a redeploy and a check. Without it, 0 h: the checklist already says to open a notebook trace.
4. **Practice session on `docs/QA_PRACTICE.md`** (45 min, Abhiyan).
5. **Phone glance** at the deployed app (5 min, Abhiyan's phone): the one-column scroll is unit-tested only.

### Eval report (backtest, ablation, ISR extraction gate)
1. **Judge vs human** (about 1 h): Abhiyan scores the 10 cases in `eval/hand_check.csv` (30 min); a short script computes agreement with both judges and writes the pending line in `eval/RESULTS.md`, README and proposal (30 min). This is the one gap in the phase 06 Definition of Done and the caveat every judge number carries.
2. **D17 gate** (30 min, Abhiyan): the set is extended to 13 records, the notebook rerun, the flags explained (Nov 2). What is left is the confirmation: open each PDF at the pages in `reference/VERIFY_CHECKLIST.md`, compare the five values, set `verified_by` (about two minutes a record). Then `scripts/upload.sh`, one more 03b run (15 min, mine) so the report says "13 confirmed", and D17 closes.
3. **Design-query expectations review** (35 min): Abhiyan reviews the 20 rows of `eval/design_queries.jsonl` (20 min); filter and scope accuracy are re-scored from the run-5 results file without rerunning the agent (15 min).
4. **MLflow run ids**: done as far as it can be. Runs 1 to 5 logged none (checked Nov 2); RESULTS.md says so and the notebook now logs a run per eval.
5. **Ablation**: nothing left; the baseline is measured under the same verifier and both judges.

### Technical proposal
1. **Abhiyan reads it end to end** (1.5 h) and does the two-minutes-per-module test against the rubric self-check table; notes go to TEACHBACK.
2. **Refresh after the eval gaps close** (20 min): the judge-vs-human line and the D17 outcome, then re-export the PDF with `scripts/export_proposal.py`.
3. **Send** (Thursday, 5 min): `docs/EMAIL_DRAFT.md` with the PDF and the repo link.

## Teach-back questions still waiting in `docs/TEACHBACK.md`

Only Phase 00 is marked done. Fifty-eight questions are open, by section:

- Phase 01 (3), Phase 02 (5), Phase 03 (3), Phase 03b (3) and its Nov 2 addendum (3), Phase 04 (3), Phase 05 (5), Phase 06 (5)
- Phase 07 (10), Phase 07 redesign (7), Phase 07 accessibility (2), Phase 05/06 D43 addendum (7), Phase 08 (5)

The full question text is in the file under each section's "Questions" heading. The ones most likely to come up on Thursday: Phase 05 question 1 (where the agent loops and what stops it), Phase 06 questions 1 to 3 (as-of leakage, the first-draft comparison, judge bias), Phase 07 question 1 (one request from click to model and back), the D43 addendum question 6 (the heartbeat bug) and Phase 08 question 1 (what to say when someone reads the October 31 numbers as "the baseline won").
