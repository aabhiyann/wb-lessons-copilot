# Data notes

Observations about the data as loaded, with real numbers from the notebooks. Updated per phase.

## Phase 02: lakehouse tables (Oct 30–31, 2026)

### Coverage traps to remember
- **Contract awards start in FY2020.** DS00005 only has contracts signed on or after July 1, 2019. Any
  "time to first contract" number for a project approved before that date would be left-truncated, so
  `gold_time_to_first_contract` includes only projects approved on or after 2019-07-01 (D21, D25).
- **Global Practice is NULL for every project evaluated before FY2015** in DS00053 (4,521 rows), so GP
  filters only "see" the last decade. Lessons from older projects carry the GP from the lessons file
  mapped to the current name (`global_practice_source = lessons_file_mapped`, D26).
- **Document text exists only for the scoped projects** (Water, Farming and Agribusiness, Digital & AI,
  evaluated FY2015+). `has_icr` / `has_icrr` are false elsewhere by construction, not because the Bank has no report.
- **Projects API `status`** is NULL for 2,781 of 22,569 projects (older ones). Time-to-contract treats a
  passed closing date as closed even when status is missing.
- **Ratings `instrument`** uses IPF / DPF / PforR; the Projects API spells out the lending instrument
  ("Specific Investment Loan", "Investment Project Financing"). `gold_project_profile` keeps both
  (`instrument`, `instrument_detail`).

### Completion documents downloaded (Oct 30)
- 620 in-scope projects; **1,126 documents saved** (539 ICRs, 587 ICR Reviews), 165.8M characters in total.
- 114 failures: 76 with no document of that type in WDS (64 missing ICRs, 12 missing Reviews; older
  projects often have a "Project Completion Report" instead), and 38 whose `txturl` returns HTTP 403/404
  (all 38 have a `pdfurl`; a fallback through `ai_parse_document` is possible later, cut-list permitting).
- So 587 of 620 projects (94.7%) have at least a Review text, which is the document the index relies on most (D34).

### Row counts and data-quality report
Run `02_silver_gold` on 2026-10-30 22:23 UTC (serverless, `scripts/jobs/02_silver_gold_run.json`); bronze counts matched `MANIFEST.json` exactly (22,569 / 12,641 / 9,103 / 296,096 / 1,126 / 9).

| Table | Rows |
|---|---:|
| `silver_ratings` | 12,640 |
| `silver_projects` | 22,569 |
| `silver_lessons` | 13,388 |
| `silver_documents` | 1,126 |
| `silver_contracts` | 296,096 |
| `gold_procurement_profile` | 3,158 |
| `gold_time_to_first_contract` | 1,950 |
| `gold_project_profile` | 12,640 |
| `gold_filter_values` | 216 |

Drops explained: `silver_ratings` 12,641 → 12,640 (one project had two DS00053 rows; the later evaluation FY kept).
`silver_lessons` 9,103 evaluation rows → 13,388 lessons (D30 split). `gold_time_to_first_contract` has 1,950 rows:
only projects approved on or after 2019-07-01 that appear in the Projects API with a board approval date.

**Data-quality checks:** 0 bad `project_id` values in any table; 0 duplicate project IDs in `silver_ratings`
and `gold_project_profile`; 0 unparseable contract signing dates; the only outcome without a score is
`Not Rated` (151 rows, kept with NULL score). Lesson Global Practice came from DS00053 for 13,090 lessons and
from the mapped lessons-file name for 298.

**Join coverage (over 12,640 rated projects):** 99.5% found in the Projects API;
62.9% have at least one lesson; 89.9% have a country ISO2 (the rest are
regional or very old projects with no `countrycode`); 9.5% have contract awards (contracts
start FY2020); 4.8% have document text overall, by construction, and **97.7% of the
620 in-scope projects** have at least one (83.9% have both the ICR and the Review).

**Time to first contract events:** 1,078 signed a first contract (event 1), 395 closed or cancelled with
none (event 2, competing), 477 still active with none (event 0, censored).

Quirks seen: `total_commitment_usd_m` is 0.0 for some real projects (the Projects API returns `"0"`, e.g. P150520,
US$0 total commitment next to 1,285 contracts). The tools do not yet treat a zero commitment as unknown (noted by the Nov 2 review); the similarity score does not use commitments, so the effect is limited to the project profile shown.

### Sample: Water projects in South Asia (`gold_project_profile`, 77 rows; 5 newest)
| project | name | country | outcome | eval FY | US$ m | lessons | ICR/Review | contracts |
|---|---|---|---|---:|---:|---:|---|---:|
| P147827 | LK Water Supply and Sanitation Improvement Project | Sri Lanka | Satisfactory | 2026 | 165.0 | 1 | yes/yes | 383 |
| P152698 | National Hydrology Project | India | Satisfactory | 2026 | 175.0 | 3 | yes/yes | 1173 |
| P154255 | PK-Balochistan Integrated Water Resources Management &  | Pakistan | Moderately Satisfactory | 2026 | 200.0 | 1 | yes/yes | 127 |
| P158364 | NP Modernization of Rani Jamara Kulariya Irrigation Sch | Nepal | Satisfactory | 2026 | 66.0 | 1 | yes/yes | 80 |
| P150520 | Punjab Rural Water and Sanitation Sector Improvement Pr | Republic of India | Moderately Satisfactory | 2024 | 0.0 | 1 | yes/yes | 1285 |

## Phase 03: knowledge chunks (Oct 30)
`gold_knowledge_chunks` built by `notebooks/03_index.py` (index creation off, pending D34):

| source_type | chunks | avg tokens | tokens |
|---|---:|---:|---:|
| lesson | 13,388 | 312 | 4.18M |
| icr | 10,922 | 396 | 4.32M |
| icrr | 18,957 | 371 | 7.04M |
| **total** | **43,267** | | **15.5M** |

By section: ICR key_factors 4,733, bank_performance 2,033, lessons 2,010, me_quality 1,163, risk_to_do 983; Review
efficacy 4,140, objectives 2,918, relevance 1,959, bank_performance 1,824, other_issues 1,800, efficiency 1,743,
outcome 1,658, me_quality 1,544, risk_to_do 820, borrower_performance 471, lessons 80 (1,039 dropped as duplicates
of the IEG lesson rows, so the dedupe rule does what it should). 3 documents produced no chunks (ids 18645757,
18923059, 18417509: two contents pages without page numbers, one text without detectable headings).

## Phase 03: AI Search index build (Oct 31, after D34 was accepted)
`gold_knowledge_chunks_index` (Delta Sync, TRIGGERED, HYBRID, embeddings `databricks-gte-large-en` on `text`, 17 columns
synced) was created by `03_index create_index=true` at about 01:20 EDT on Oct 31. The notebook's `wait_until_ready()`
blocked until the job's 2-hour timeout (run 898615659523640, TIMEDOUT at 03:13); the index kept syncing on its own.
Measured initial-sync progress on Free Edition: 17,450 rows at 06:30 (a CLI poll, not written to `index_sync.log`, which starts at 10:05), 33,650 rows at 10:05, so roughly 60 to 75 rows
(about 25k tokens) a minute; the full 43,418 rows take around 10 hours. The notebook now has `rebuild_table` and
`wait_minutes` widgets so a re-run verifies the index without rewriting the table (an overwrite would re-embed everything).
The sync finished at 13:24 EDT (about 12 hours end to end). Verify run (`rebuild_table=false`, 17:25 UTC):
**43,418 rows indexed = 43,418 table rows**, state `ONLINE_NO_PENDING_UPDATE`, 0 duplicate chunk ids. 24 hybrid smoke
queries (8 queries x no filter / `successful = true` / `evaluation_fy < 2020`): every query returned 5 hits, no hit
violated its filter, latency 0.21 to 2.29 s (median 0.30 s). Top hits are on topic (rural water O&M returns community
management lessons; procurement delays returns ICR key-factor and Review other-issues passages). One thing seen: P073369
and P055454 carry the same IEG lesson text (a joint evaluation), so both appear for the same query; D30 treats them as two
projects' lessons, which is what IEG published.

## Phase 03b: implementation history (Oct 30)
`silver_isr_reports` 53 rows (43 ISRs, 9 restructuring papers, 1 cancellation note over P176543, P181456, P143036, P158364);
`silver_isr_observations` 450 rows (215 parser, 215 llm, 20 reference); `gold_change_events` 37 rows (21 worsened,
14 improved, 2 appeared). History chunks added to `gold_knowledge_chunks`: 151 (89 ISR, 54 restructuring, 8 NCO), table
total now **43,418**. Full accuracy and self-consistency numbers: `eval/ISR_RESULTS.md`. LLM extraction took 359 s for 43 ISRs (about 8 s each).

## Phase 02 addendum: benchmark Global Practice from the dominant sector (Oct 31, D41)
Projects re-downloaded with the v3 API's `major_sectors` shares: 21,676 of 22,569 projects have them. `silver_projects`
gained `dominant_major_sector` and `dominant_sector_percent`. `gold_time_to_first_contract.global_practice_source`:
dominant_sector 1,353, ratings 243, none 354 (events unchanged: 1,078 signed, 396 closed without, 476 censored).
Agreement of the dominant-sector label with IEG's GP on FY2018+ rated projects: 67% exact over all mapped projects;
Water precision 0.53 / recall 0.75, Farming and Agribusiness 0.46 / 0.79, Digital & AI 0.52 / 0.97. The first version
(first-listed sector, v2 list) scored 0.34 / 0.49, 0.12 / 0.49 and 0.06 / 0.77 against all rated projects and was dropped.

## Phase 04: SQL tool functions (Oct 30, run `04_tools`)
Functions created: find_related_projects, find_similar_projects, get_project, rating_breakdown.

`find_similar_projects('Water', 'South Asia', 'NP', 'IPF', 10, 0, '')` (top 10 of the result):

| project | name | outcome | eval FY | match | close | contracts |
|---|---|---|---:|---:|---|---:|
| P158364 | NP Modernization of Rani Jamara Kulariya Irrigat | Satisfactory | 2026 | 7 | yes | 80 |
| P143036 | NP Rural Water Supply and Sanitation Improvement | Moderately Satisfactory | 2023 | 7 | yes | 71 |
| P071285 | Second Rural Water Supply & Sanitation Project | Moderately Satisfactory | 2018 | 6 | yes | 0 |
| P118179 | NP Modernization of Rani Jamara Kulariya Irrigat | Satisfactory | 2018 | 6 | yes | 0 |
| P010516 | Rural Water Supply and Sanitation Project | Satisfactory | 2008 | 6 | yes | 0 |
| P010530 | Nepal Irrigation Sector Project | Moderately Unsatisfactory | 2008 | 6 | yes | 0 |
| P147827 | LK Water Supply and Sanitation Improvement Proje | Satisfactory | 2026 | 4 | yes | 383 |
| P152698 | National Hydrology Project | Satisfactory | 2026 | 4 | yes | 1173 |
| P154255 | PK-Balochistan Integrated Water Resources Manage | Moderately Satisfactory | 2026 | 4 | yes | 127 |
| P150520 | Punjab Rural Water and Sanitation Sector Improve | Moderately Satisfactory | 2024 | 4 | yes | 1285 |

Same call with `as_of_fy = 2020`: 10 rows, **max evaluation FY 2019** (nothing evaluated in or after FY2020 is returned), led by P071285 and P118179 (score 7).

`rating_breakdown('Water', 'South Asia', 0, '')`: ALL: 589 projects, 73.5% successful (HS 19, S 190, MS 224, MU 77, U 64, HU 15); South Asia: 77 projects, 77.9% successful (HS 0, S 31, MS 29, MU 8, U 7, HU 2).
With `as_of_fy = 2020`: ALL: 447 projects, 70.9% successful (HS 13, S 141, MS 163, MU 63, U 58, HU 9); South Asia: 58 projects, 75.9% successful (HS 0, S 21, MS 23, MU 6, U 6, HU 2).

`get_project('P143036', 0)`: Moderately Satisfactory, evaluated FY2023, 0 lessons in the file, ICR and Review text present, 71 contracts.
`get_project('P143036', 2020)`: outcome and evaluation FY come back NULL (rated after the as-of year, D24).

`find_related_projects('NP', 'Water', 0)` (6 rows, newest closing first):
- P158364 NP Modernization of Rani Jamara Kulariya Irrigatio (Active, closing FY2026, Satisfactory, history: 18 ISRs)
- P143036 NP Rural Water Supply and Sanitation Improvement P (Closed, closing FY2022, Moderately Satisfactory, history: 18 ISRs)
- P118179 NP Modernization of Rani Jamara Kulariya Irrigatio (Closed, closing FY2018, Satisfactory, history: 0 ISRs)
- P071285 Second Rural Water Supply & Sanitation Project (Closed, closing FY2013, Moderately Satisfactory, history: 0 ISRs)
- P010530 Nepal Irrigation Sector Project (Closed, closing FY2004, Moderately Unsatisfactory, history: 0 ISRs)
- P010516 Rural Water Supply and Sanitation Project (Closed, closing FY2004, Satisfactory, history: 0 ISRs)

`find_related_projects('NP', 'Digital & AI', 0)`: **0 rows**. P176543 (cancelled, never IEG-rated) has no Global Practice in
DS00053, so a GP filter can't find it; the agent still gets it when the user names it in the description or ticks it in the
UI. Known limitation of taking GP from ratings only (D26); a sector-to-GP fallback for unrated projects is a possible follow-up.
## Phase 05: first live agent run (Oct 31, `05_agent`, model `databricks-gpt-oss-120b`)
First attempt: all six examples failed in `understand` with HTTP 400 "messages must contain the word json": the
endpoint checks the user message, not the system prompt. Fixed in `Llm.json`; second run:

| example | as of | s | in scope | filters | similar (close) | evidence (projects S/U) | findings kept / dropped | verify | coverage |
|---|---|---:|---|---|---|---|---|---|---|
| nepal_digital_asof_2025 | 2025-06-30 | 52.5 | yes | Digital & AI, South Asia, IPF (NP dropped after relax) | 23 (2) | 12 from 6 (5/1) + 6 history | 6 / 2 | failed after 2 attempts | incomplete |
| nepal_digital_asof_2023 | 2023-06-30 | 41.6 | yes | same | 10 (1) | 12 from 6 (3/3) + 4 history | 5 / 1 | failed after 2 | incomplete |
| ethiopia_irrigation | none | 33.0 | yes | Farming, ESA, ET, IPF | 25 (25) | 12 from 4 (3/1) | 8 / 1 | failed after 2 | incomplete |
| bangladesh_extension | none | 33.7 | yes | Farming, South Asia, BD, IPF | 25 (25) | 12 from 5 (3/2) | 8 / 0 | passed first draft | supported |
| vague | none | 1.5 | no | | | | | | unavailable |
| out_of_scope | none | 1.3 | no | | | | | | unavailable |

As-of check passed: with as-of 2023-06-30 the latest history date used was 2023-04-25 (2024-03-05 for the 2025 run). The
Nepal 2025 run cited the DNA cancellation note and the restructuring paper, and reported the P176543 slide from Satisfactory
(Sep 2022) to Unsatisfactory (Aug 2023) from the change events. What verify dropped: a finding calling P155235
"Satisfactory" when the data says Moderately Satisfactory (a real catch), four "procurement" findings quoting numbers
(27, 390, 700, 89 ...) that the empty benchmark never contained (real catches), and attempt-1 history findings flagged for
digits of dates like 2023-08-28 (false positives; the verifier now checks dates whole, see commit of Oct 31). The benchmark
was empty for three of four examples because the cohort table had no GP for unrated projects: D41.

Third run (17:50 UTC, after D41 and the date fix in the verifier):

| example | s | findings kept / dropped | first draft passed | benchmark n (signed / closed without / waiting) | share signed by 6 / 12 / 18 months |
|---|---:|---|---|---|---|
| nepal_digital_asof_2025 | 38.0 | 12 / 0 | yes | 5 (3 / 1 / 1), small sample | 0 / 20% / 40% |
| nepal_digital_asof_2023 | 46.3 | 5 / 1 | no (2 attempts) | 3 (1 / 0 / 2), small sample | 0 / 0 / 0 |
| ethiopia_irrigation | 38.5 | 7 / 1 | no (2 attempts) | 33 (23 / 4 / 6) | 33% / 58% / 61% |
| bangladesh_extension | 25.9 | 6 / 0 | yes | 20 (17 / 0 / 3) | 60% / 70% / 75% |

Every benchmark row's Global Practice came from the dominant sector (5/5, 3/3, 33/33, 19/20), which the coverage note
now states. The two drops: Ethiopia's procurement finding wrote 57.6% and 60.6% for shares the verifier only knew as 58
and 61 (fixed the same day: one-decimal percentages are accepted); the Nepal 2023 drop quoted an "8" not in the data.
No date false positives this time; the as-of check passed again (latest history date 2023-04-25 for as-of 2023-06-30).


## Phase 07: app redeployed with the real agent (Oct 31)
App `wb-lessons-copilot` (URL in PLAN.md) was auto-stopped; `apps start` queued a deployment of the synced repo, a second
deployment (17:5x UTC) added `openai` to `requirements.txt` after the first local real run failed with "Open AI is not
installed", and the filters route now returns a 502 with the cause. Deployed checks with a user bearer token:
`/api/health` 200 (`agent_mode: real`, static built); `/api/filters` 502 `INSUFFICIENT_PRIVILEGES ... does not have USE
SCHEMA on Schema 'workspace.wb_lessons'`: the service-principal grants in PLAN.md are outstanding. Locally, with the
developer's own credentials, `/api/filters` returns the four filter lists (India 522 projects first) and `/api/understand`
takes about 5 s and returns Digital & AI / South Asia / Nepal / IPF with P176543 for the Nepal description. The AI Search
client needs `DATABRICKS_HOST` + `DATABRICKS_TOKEN` locally (it does not read the CLI's OAuth profile); the app gets the
service principal's credentials from the platform.
Local end-to-end through `/api/ask` (SSE, Nepal digital description, related P176543, as of 2025-06-30): 12 frames
(understand, find_similar relaxing + done, procurement, retrieve, history, synthesize, verify retry, synthesize, verify
passed, respond, result); 23 similar projects, 18 evidence passages, 1 history timeline, benchmark n = 5; 8 findings kept,
0 dropped, verification passed on attempt 2; trace `tr-6e01d51b1c3f3ad3e5b5cd10cb882255`. Coverage stays "incomplete"
because only 2 close matches existed before relaxing (D39). UI screenshots wait for the grants (the deployed app needs a
signed-in browser; the built-in browser cannot reach a laptop server).

### Nov 1: grants applied, deployed app runs the full agent
Abhiyan ran `scripts/grant_app_sp.sh` (the CLI session is not allowed to grant). Step 1 (USE CATALOG; USE SCHEMA,
SELECT, EXECUTE, READ VOLUME on `workspace.wb_lessons`) succeeded. Step 2 failed: `serving-endpoints update-permissions
databricks-gpt-oss-120b` answers "not a valid Inference Endpoint ID"; pay-per-token foundation model endpoints have no
permission object, and the app queried both without any grant, so the step is now a note. Step 3 (CAN EDIT on the
experiment) was not reached in that run and is still outstanding: the app log shows `mlflow experiment not set:
PERMISSION_DENIED ... does not have read permission` and traces from the app are not stored (local runs still are).
The app had auto-stopped overnight (24 h rule); `apps start` brought it back in about 80 s and `/api/filters` then
returned the filter lists through the deployed app.
Three deployed `/api/ask` runs of the Nepal digital description (related P176543, as of 2025-10-01), each a fix:
1. retrieve error `InvalidInputException: Please specify either personal access token or service principal client ID
   and secret`: `AISearchClient` does not use the SDK's unified auth, so the app's injected `DATABRICKS_CLIENT_ID` and
   `DATABRICKS_CLIENT_SECRET` were ignored. Fix: `ai_search_credentials()` in `src/agent/tools.py` passes them explicitly
   (laptop: `DATABRICKS_TOKEN`). Result that run: 25 similar projects, 0 findings, thin evidence.
2. retrieve error `MissingSchema: Invalid URL 'dbc-...cloud.databricks.com/oidc/v1/token'`: the platform's
   `DATABRICKS_HOST` has no scheme. Fix: prepend `https://` when missing.
3. clean run, 9 step frames + result: 25 similar projects (relaxed, D39), 18 evidence passages, history timeline for
   P176543 (4 ISRs, 5 worsening events), benchmark row (South Asia Digital & AI: 40% signed within 18 months, median 12
   months), 7 findings, verification passed on the first draft, 0 dropped, coverage "supported", trace
   `tr-79551145343d7d1a1c9e5a4ba831c2ba` (not persisted; see the experiment grant above). Raw SSE in
   `data/logs/deployed_ask_sse{,2,3}.txt`.
Also seen in the build log: `databricks sync` had been uploading the local `mlruns/` trace cache (264 KB of test traces)
because it was not gitignored; it is now. The platform's "Security scan completed: 8 finding(s)" line is not expanded in
the logs and was not investigated.

### Nov 1, later: UI end-to-end in Brave, screenshots, trace storage
Abhiyan ran the experiment grant (CAN EDIT confirmed with `experiments get-permissions`), installed the browser automation
extension in Brave, and the app was driven through the real UI. Screenshots in `docs/screenshots/` (01 form, filters and
steps; 02 steps and first findings; 03/03b findings; 05 similar projects; 06 predecessor timeline; 07 benchmark and
"How this answer was made").
Run as the demo plan specifies: Nepal digital description ending "Follows the Digital Nepal Acceleration project
P176543", proposed filters Digital & AI / South Asia / Nepal / IPF accepted, P176543 ticked (the understand step
suggests only projects named in the description), as of 2025-10-01. Result: 25 similar projects (2 close; country
relaxed, D39), benchmark n = 5 (3 signed, 1 closed without, 1 waiting; 0% by 6 m, 20% by 12 m, 40% by 18 m),
12 evidence passages from 7 projects plus 6 history passages, P176543 timeline of 4 ISRs with 5 worsening events,
10 findings, verification passed on the first draft, coverage "incomplete" (no contrast possible: fewer than two
documented projects on one side), context 50,837 chars, trace `tr-9978303532217f46e03521d2e52f6b82`.
Abhiyan's own earlier run (as of left at 2026-11-01, no predecessor named) gave 9 findings after one verify retry: the
first draft claimed P148537 was rated Moderately Satisfactory when the data says Satisfactory, and the second draft
lost one finding for the same kind of error on P144140/P164188.
Two things observed and not fixed:
1. One `/api/ask` stream ended after the history step with no result and no error frame (1,116 bytes after 26 s),
   while a run from Abhiyan's phone started 11 s later completed (48,829 bytes). The rerun a minute later completed.
   **Found and fixed later the same evening:** a second cut stream (after a verify retry, 1,921 bytes) ended right
   after a `: ping` line, and every clean capture had 0 pings. `with_heartbeat` used `asyncio.wait_for`, whose
   timeout cancels the pending `__anext__()`, which closes the agent's async generator; the next read raised
   `StopAsyncIteration` and the stream ended cleanly with nothing. So any quiet gap over 15 s (a long synthesize
   call) killed the run. The pending read is now a task kept across pings; a regression test fails on the old code.
   First deployed run after the fix: 1 ping, result delivered (92,116 bytes).
2. Traces from the deployed app now get a record in the experiment but no span data: the exporter fails with
   `HTTPSConnectionPool(host='us-east-2.storage.cloud.databricks.com') Max retries exceeded` on the
   `traces.json` artifact upload, so `mlflow.get_trace` says "missing span data". Notebook and laptop traces are
   complete. The MLflow hint in the app log suggests Unity Catalog trace storage (MLflow 3.17 has
   `UCSchemaLocation` + `mlflow.tracing.set_destination`), which would avoid the storage host, but it creates
   tables in a schema and the service principal would need write access to them, so it is a decision for Abhiyan
   (ARCHITECTURE "Naming"). Until then the trace panel in a demo should use a notebook or laptop trace.

## Phase 05/06: D43 changes and their local smoke (Nov 1, evening)
Two local runs of the Nepal digital query (laptop, user credentials, `related P176543`, as of 2025-10-01) with the
D43 code, before eval run 3:
1. Prompt 1.1 + open search, verifier unchanged: retrieve "12 passages from 8 projects (6 successful, 2 unsuccessful);
   4 more from an open search"; synthesize attempt 1 gave 8 findings in 26.8 s; verify failed twice (first: an
   observed finding quoting a derived number, 43; second: 8 problems, of which 6 were the predecessor-history finding
   quoting P176543's ISR ratings, Satisfactory to Unsatisfactory, flagged because the open search had put P176543
   into the known-outcomes map with outcome unknown, and 1 was a rating word attributed to the wrong project id in a
   sentence naming two projects). Result: 6 findings after 2 attempts, 2 dropped. Both flags were verifier false
   positives that the old retrieval never triggered because related projects were never in the known-outcomes map.
2. After the verifier fixes (nearest-id attribution, related project ISR ratings accepted): retrieve "12 passages
   from 7 projects (5 successful, 2 unsuccessful); 4 more from an open search"; 7 findings in 24.9 s, verify passed
   on the first draft, coverage "supported", open passages all four from P176543 (its NCO and restructuring papers
   match a Nepal digital query best), two of them cited. Saved as `data/logs/smoke_d43_result.json`.
The app was redeployed with D43 at about 21:25 UTC. Eval run 3 (`eval_run3`) started right after; numbers go to
`eval/RESULTS.md` as produced.
Two more verifier false positives found in the first deployed D43 run and fixed after eval run 3 had started (so
run 3 measures the verifier without them; the eval's own numbers say which):
- every value in a procurement precedent row is a string from the warehouse (`contract_count` "43",
  `total_amount_usd` "1.1644717320000004E7"), and `_observed_values` only read ints and floats, so no number quoted
  from a precedent row was ever observable. This is probably most of the "12 of 15 procurement failures" in D42.
  Numeric strings are now parsed and their forms added;
- an ISR report date with no rating change (P176543's 2024-03-05) was not an observable date, only change-event
  dates and document dates were. Timeline report dates are now included.
Deployed runs of the same Nepal query after each redeploy (raw SSE in `data/logs/deployed_ask_sse{4..7}.txt`):
- sse4 (D43 agent, old heartbeat): cut after one `: ping` during the verify retry (see item 1 above).
- sse5 (heartbeat fix): 1 ping, result delivered; first draft failed on a rating word and two numbers from
  string-valued procurement rows (the false positives fixed next), 6 findings kept, 2 dropped.
- sse6 (verifier fixes): synthesize got HTTP 429 `REQUEST_LIMIT_EXCEEDED: Exceeded workspace output tokens per
  minute rate limit for databricks-gpt-oss-120b` because eval run 4 had just started on the same endpoint, and the
  app reported "verify passed, 0 findings, first draft passed". Fixed: the client waits 20 s then 40 s on a rate
  limit before giving up; a failed synthesize is a verify failure with `first_draft_passed` None and coverage
  "unavailable". **Demo-day rule: nothing else may call the model endpoint while the demo runs; the per-minute
  limit is shared by every caller in the workspace.**
- sse7 (all fixes): 1 ping, 93,241 bytes; first draft had 8 findings and one real error (P155645 written as
  Moderately Satisfactory, data says Satisfactory); second draft 12 findings, verify passed, coverage "supported".
Eval run 3 was cancelled 27 minutes in because it had started before the verifier fixes; run 4 started at about
21:48 UTC on the complete D43 code (the 429 retry and the error reporting landed after its start and do not
change scores).
## Phase 06: eval run 4 (Nov 1, 21:29 to 22:05 UTC, `06_eval`, after D43), the reported one
Results `/Volumes/workspace/wb_lessons/raw/eval/results_20261101T212926Z.json` (copy in `data/logs/`); run 3 was
cancelled 27 minutes in because it had started before the verifier fixes. 0 errors in 55 cases × 2 systems.
Headline against run 2 (Oct 31): backtest anticipation full 0.63 -> 0.73, baseline 0.70 -> 0.60 (same judge; the
baseline shares prompt 1.1 and the facts list); per case tie 20, full higher 7, baseline higher 3 (run 2: 20/4/6);
first-draft pass full 31% -> 57%, dropped 9% -> 2%; baseline 93% -> 86% because it is judged by the same verifier
now; design scope 100% -> 90%: dq10 and dq12 are HTTP 429 `RateLimitError` on the understand call (traces
`tr-024bf8d052b07f0483f99d702d42a48d`, `tr-ae8a9884dcf38661833723ecc806b12a`), caused by the deployed-app test runs
at 21:35 to 21:50 UTC competing for the endpoint, so a design-set-only rerun (`eval_run5_design`) follows; filters
GP 15, region 17, country 18, all 13 (run 2: 16/20/19/15; the 429 cases count as misses in every field);
leakage 0/0; temporal 5 of 5 clean; coverage supported 21 (run 2: 9), incomplete 9; latency 28.4 s vs 13.1 s.
First-draft problems of the 13 failing full cases, read from the retry prompts in the traces: citation ids not in
the input 9, rating words 7, dates 2, numbers 0 (run 2: numbers 12 of 15, mostly the string-row verifier bug).
Every trace of this run has three `search_evidence` spans (successful, unsuccessful, open). Rendered table in
`eval/RESULTS.md`; the hand-written sections were rewritten for this run; the run 2 report is in git history
(commit a9d6e44 and after) and `data/logs/RESULTS_run2_backup.md`.
One more verifier false positive from this run, fixed after it: `2019-07-01` quoted from the benchmark's coverage
note text was not observable because only whole date-valued fields were read (bt_P117449).
Run 5, design set only (`results_20261101T221331Z.json`, 22:13 to 22:27 UTC, nothing else on the endpoint, the
date fix included): 0 errors, scope 20 of 20, filters GP 16 / region 19 / country 19 / all 14, first-draft pass 81%
(fails dq01, dq05, dq20), dropped 3%, coverage supported 7 / incomplete 10 / unavailable 3 (the three out-of-scope
queries), 21.4 s per run. Reported in `eval/RESULTS.md` under the main table.

## Review of phases 01 to 04 (Nov 2; `prompts/R_review.md` run by a separate reader)
Tests passing; 11 of 15 traced numbers matched. Findings and what was done:
- **Three figures could not be reproduced and are corrected:** D34's document sizes ("ICRs 177k to 624k characters,
  median 226k; Reviews 30k to 63k") re-measured from `documents.jsonl` as ICRs 81k to 288k between the 10th and 90th
  percentile, median 207k, one padded 15.95M outlier, Reviews 25k to 133k, median 55k (proposal 1.4 corrected);
  D30's lesson-splitting counts recounted with `clean.split_lessons` as 1,702 enumerated and 7,324 single (were
  "about 1,770" and 7,255); D34's "10,100 chunks, 4.5M tokens" for ICR outcome sections and D36's "462 ICRs / 509
  Reviews" are now labelled as pre-build estimates with no run output.
- **Leakage gaps closed:** `search_history_evidence` now masks a predecessor's outcome by the as-of year like every
  other search; the UI no longer prints a suggested project's outcome (the suggestion is made before the as-of date
  is chosen; the agent never read it); the procurement cutoff is "on or before" the as-of date like history.
- **Input hardening:** `related_project_ids` and `exclude_project_id` are validated as `P` + six digits at the API
  (422 otherwise); `sql_literal` doubles backslashes as well as quotes. Tested.
- **Recorded, not changed:** the D17 gate (0 of 4 reference records confirmed, parser tuned on the same 4, the 3
  self-consistency disagreements on P158364 unexplained) is Abhiyan's; `ai_extract` was never re-run; the 03 smoke
  test has no project-filtered case and relevance was not scored; `history_projects.txt` said 15 ISRs for P143036
  (18 downloaded; fixed); the stale "index sync skipped" line in ISR_RESULTS is annotated; DATA_NOTES claimed zero
  commitments are treated as unknown in the tools (they are not; corrected); P158364 is "closed, rated S" in D37
  and "Active, closing FY2026, Satisfactory" in the Projects API listing here, which can both be true (IEG rated it
  in FY2026 while the API status lags) and is left for Abhiyan to check. Document text is fetched over `http://`
  from the Documents API and the client's User-Agent carries the author's email (by design, so the Bank can
  contact the caller).

## Phase 07 addendum: export, print, first paint (Nov 2)
"Copy as Markdown" in the Findings header: the findings grouped as on screen, each with its basis label and citation
ids, the cited sources with their document links, and a provenance footer (filters, as-of date, coverage, trace id),
so a paste into a draft PAD stays auditable. A print stylesheet gives one column, hides controls, opens the how-made
panel, and keeps a finding or a table row on one page. The chart library (recharts) is now loaded only when a result
renders: the main bundle went from about 620 KB to 257 KB (81 KB gzipped), with the procurement view a separate
365 KB chunk. A system/light/dark control in the masthead (earlier on Nov 2) stores the choice per browser.

## Phase 07 addendum: accessibility audit of the deployed app (Nov 2)

axe-core 4.10.2, injected into the live page in Brave with a result on screen (Nepal digital run), rules wcag2a,
wcag2aa, wcag21aa and best-practice, in both themes. Light theme before the fix: 32 colour-contrast nodes, all the
same cause, the muted text token `--ink-3` (#7a858e) at 3.47:1 on the paper tone and 3.76:1 on white for 8.4 to
9.8 pt labels (kicker, section headings, table sequence numbers, hints, footer); and one `aria-prohibited-attr`
(an `aria-label` on the chart's plain `div`). Dark theme: no violations. Nothing else fired: the drawer is a
labelled modal dialog with a focus trap and Escape, every control has a name, the regions are labelled.
Fix: `--ink-3` is #636d76 in light (4.86:1 on paper, 5.28:1 on white, 4.60:1 on the raised surface) and #8b9490
in dark (4.80:1 on the raised surface); the chart container is `role="img"`. Checked after the change on the
built page's empty state in both themes (local preview of `src/app/static`): 0 violations, after a second small fix
(the presets container also carried an `aria-label` on a plain `div`; it is now `role="group"`). The result view was
re-measured live after Abhiyan signed in again (Nepal digital preset, as-of 2025-10-01; the run needed the
synthesis retry, attempt 2 gave 9 findings, 0 problems, coverage incomplete): 0 violations in either theme.
axe lists 11 `color-contrast` nodes as "incomplete", its label for text it cannot measure rather than a
failure: the 10 axis tick labels inside the chart's SVG and the description textarea under its own label. Tracked files were also scanned for token patterns
(`dapi…`, `dose…`, inline client secrets): none.

## Phase 07 addendum: banner, building state, shortcut (Nov 2, afternoon)
Live run (Nepal digital preset) before the change: the yellow banner showed the model's note, "...the prompt
explicitly states contrast_possible is false, so no contrast findings are provided." After D45 the banner comes
from the counts; the next live run read "Successful and unsuccessful projects were not contrasted: 6 successful
and 1 unsuccessful projects have passages, and the contrast needs at least 2 on each side." (attempt 1, 7 findings,
0 problems, 36.8 s synthesis). The run after that, with the same 6 and 1, still carried a "what the successful
projects did differently" finding (P144140's 43 prior reviews against P156894's one, from the procurement rows),
so "were not contrasted" was false; the banner now reads "Thin contrast: 6 successful and 1 unsuccessful projects
have passages; a comparison needs at least 2 on each side, so any difference drawn between them rests on too few
cases.", true whichever way the model goes. While a run streams, the results column now shows the four sections as placeholders
that fill in with each step's detail line (`Building`): in the live run "Similar projects" and "Procurement
precedents" were filled within 6 s of Run, "Predecessor history" by 26 s, Findings last. Screenshot 03. Cmd/Ctrl+Enter
in the description box submits (checked live: the button read "Working…" after the key); the hint shows the
platform's modifier.

## Phase 07 addendum: ids, phone scroll, tab basics (Nov 2, afternoon)
Project ids inside finding text (`P\d{6}`) are set in the identifier face and link to the project's public page;
live run: three ids linked in the first findings (P144140, P156894, P176543), the rest of the text untouched, and
a seven-digit number is not an id (unit test). On one column the answer scrolls into view when it arrives
(`scrollToAnswer`, unit-tested with the media query mocked; not checked on a real phone: the Brave window would
not resize below the desktop width in this session). The tab has an SVG favicon (a margin rule and three lines,
served at `/favicon.svg`, 200 image/svg+xml) and `theme-color` for both schemes.

## Phase 07 addendum: screenshots retaken, audit repeated (Nov 2, late morning)
Screenshots 00 (empty state, with the shortcut hint) and 02 (the README hero: the Thin-contrast banner, the findings
with linked ids, the keyboard hint) retaken on the deployed app after the day's changes; 01, 05 to 07 and 10 to 12
still match the live UI apart from the id styling and were left. axe-core rerun on the live result view with the
new components (building state, keyboard hint, linked ids): 0 violations in both themes. One observation not
reproduced: after one run the page was found scrolled 992 px down on the two-column layout; a second run with
`scrollY` sampled every 2 s stayed at 65 px throughout, including when the result arrived, so the app's own
scroll (one column only) was not the cause.

## Phase 07: the two remaining Definition-of-Done queries on the deployed app (Nov 2, midday)
Out of scope: "Write me a poem about rivers." submitted from the form; the understand step answered in about 5 s with
"Outside scope: not a project-design request" and no run was offered. Water: the "Nepal rural water (follows
P143036)" preset; proposed filters Water / South Asia / Nepal / IPF, P143036 ticked from the suggestions (five
other Nepal water and irrigation projects offered unticked); 25 similar projects, all close; 12 passages from 5
projects (2 successful, 3 unsuccessful) plus 1 from the open search; P143036 timeline 18 reports, 21 changes, 6
passages; first draft failed on 3 problems (a success-factor finding among them), attempt 2 took 80.2 s, 8 findings,
0 problems, coverage supported with a "what the successful projects did differently" group. Both items of the
phase 07 Definition of Done that were unrecorded are now recorded in `docs/STATUS.md`.

## Phase 03b: reference set extended to 13 ISRs, two of three self-consistency flags explained (Nov 2, afternoon)
Nine records added to `reference/isr_reference.json`, read by an AI assistant from the PDF page images (pages 1 and 2 of each
file in `data/raw/history/pdf/`) before looking at the parser's output: Samoa P181456 seq 1 to 3 (the only ISRs it
has), Rani Jamara P158364 seq 4, 5, 10 and 11 (the reports around the Oct 30 self-consistency flags) and Rural Water
P143036 seq 4 (2016, older template with an empty Rating-at-Approval column) and seq 10 (2018, after the
restructuring). Each record also carries the printed Previous column (`printed_previous`) and the WDS doc id.
Laptop measurement of the deterministic parser against all 13 records: 65 of 65 values, 39 of 39 on the main three
ratings, 65 of 65 pages after one parser change (below). The notebook rerun is the official figure.

Self-consistency flags from the Oct 30 run, read against the PDFs: (1) and (2), P158364 pdo_progress and political
and governance risk "on 2020-05-14", are an artefact: WDS holds ISR41516 (seq 5) twice, doc ids 32035479 (dated
2020-05-14) and 32038189 (2020-05-15 in the catalogue; the PDF header says 14-May-2020 for both), so the detector
compared the report's own Previous column with its own Current column. `drop_duplicate_filings` in
`src/history/change_detector.py` now keeps one record per (project, sequence number, report date) for both change
detection and the check; on the laptop the flags fall from 3 to 1. (3) P158364 seq 11 (2022-09-26) prints political
and governance risk Previous = Substantial while seq 10 (2022-03-28) rated it High: a genuine inconsistency in the
Bank's own reports, kept as a flag. The P176543 seq 2 date: the PDF header says archived 24-Apr-2023, WDS lists
2023-04-25; the parser and the reference use the header date, so the "one-day gap" needs no fix.

Parser change: WDS text for P181456 seq 3 (Oct 2026) has no form feeds, so every row was "page 1" (parser 63 of 65
pages before the fix). `split_pages` now falls back to the "Page k of n" markers; it decides whether a marker opens
or closes a page by whether only a short header (under 400 characters) precedes the first one. Tested both ways.

## Phase 03b: official rerun on the 13-record reference set (Nov 2, 15:32 and 15:44 UTC)
Two serverless runs of `03b_isr_history` (`eval/results/isr_history_run_output.json` holds the second). First run:
parser 65 of 65 values and pages; LLM 60 of 65 because one call returned an empty body for P181456 seq 3 (schema
validation error, counted as 5 missing values); self-consistency 1 disagreement (down from 3 after the duplicate
filing was dropped); reference change events "9 of 10", the miss being the governance-risk change the reference set
places between seq 5 (2020) and seq 10 (2022) because it has no records in between, while the pipeline sees it on
2021-04-06 from seq 7: a gap in the reference set, not an extraction miss. Fixed before the second run by deriving
reference events only between reference records with consecutive sequence numbers. Second run: parser 65 of 65
values and 65 of 65 pages; LLM 65 of 65 values and 63 of 65 pages (413 s); parser-LLM agreement 205 of 205 over 43
ISRs; 1 self-consistency disagreement (P158364 seq 11, genuine); 9 of 9 reference events over 7 consecutive pairs;
37 change events; 151 history chunks. `ai_extract` no longer errors (its variant result is read through JSON) but
mapped 0 of 65 values onto the schema fields: version 2.1 nests its answers as `{"response": {label: {"value": ...}}}`
(seen with one SQL call on the warehouse). Third run (15:55 UTC, the reported one): all three methods 65 of 65 values
on the 13 records; `ai_extract` agrees with the parser on 205 of 205 values over the 43 ISRs in 20 s, the LLM on
200 of 200 in 422 s with one call failing schema validation; everything else unchanged. The parser stays primary
(D35): it is deterministic, free and cites a page; `ai_extract` returns no page.

## Phase 07 addendum: the verify loop on screen, elapsed clock, base rate, PAD notes (Nov 2, afternoon)
Abhiyan's list of four frontend changes; three done now, the side-by-side contrast view is next. The verify node keeps
an `attempt_log` (attempt, findings, failing, problems) and its event carries the counts, so the step list says "1 of
7 findings cited evidence that did not match the data; rewriting with those problems listed" with the problems under
it, the building state says "Attempt 1: ..." while the rewrite runs, and the How-made panel lists the loop attempt by
attempt. A clock beside "Steps" counts from Run to the result. The find-similar step names the base rate. The export
button reads "Copy as PAD notes". Live run (Nepal digital preset, v17): attempt 1, 7 findings in 27.4 s, 1 failed
(finding 5 cited P144140, a project id not in the evidence); attempt 2, 11 findings in 42.6 s, 1 failed (finding 2
called P130871 Moderately Satisfactory, data says Satisfactory), dropped; 10 findings kept, coverage incomplete,
clock 1:25 at the result. Both failures are the two most common verifier catches from eval run 4 (invented citation
ids, rating words), now visible to whoever watches the demo. Screenshot 04.

## Phase 07 addendum: the contrast panel (Nov 2, late afternoon)
The fourth of Abhiyan's frontend items: "Successful beside unsuccessful", after the findings. It is built from the
balanced retrieval the agent already did (`retrieval = balanced` passages only; open-search and predecessor passages
are not comparables), split by the `successful` flag, grouped by project with the IEG outcome in the outcome colour,
each passage cut to about 280 characters with its source and section and a chip that opens the drawer. Passages from
projects not rated at the as-of date are counted in the lead sentence and sit on neither side. When a side has fewer
than 2 projects the column says so in the agent's own rule's words. Placed after the findings on purpose: on the Nepal
digital preset the unsuccessful side has one project, and a panel at the top would make the thinnest evidence the
headline. Live (water preset, v18): 12 passages from 5 projects, 2 successful (6 passages) beside 3 unsuccessful;
the first successful block is P143036 itself (an IEG review passage and an ISR status passage); run ended with 5
findings, coverage supported. Screenshot 13.

## Step 2 (Abhiyan's Nov 2 brief): the two Nepal projects kept apart
Checked against the Projects API on Nov 2: P176543 Digital Nepal Acceleration, IDA 140,000,000, approved 2022-06-16,
PDO "expand access to broadband...", closed; P511767 Nepal Digital Transformation, total 50,000,000, approved
2026-02-09, components data centre and GovCloud, cybersecurity, national ID, social protection registry, digital
services (no connectivity component; the ADB USD 40 million co-financing is from `docs/PROJECT_BRIEF.md`, the API has
no field for it). P511767 is not in the projects download (0 rows), so the agent cannot find the project itself.
Three texts described the new project with the predecessor's attributes: the UI preset and the demo-morning warm run
("expand broadband ... roughly USD 140 million") and eval design query dq02 ("broadband ... IDA about US$150m"). All
three now describe P511767's own components and financing and name the predecessor's figures after "Follows".
`docs/demo_facts.json` pins ids, amounts, dates and the as-of rationale; `tests/test_demo_facts.py` checks the facts,
the three texts and the as-of date (2025-10-01 sits after the cancellation note and before the approval). The UI now
says what the date means beside the control ("Simulating the design stage: only evidence dated on or before ... is
used") and above the answer ("Design stage simulated as of ...: nothing dated after it was used").

## Step 3 (Abhiyan's Nov 2 brief): citation support measured
`eval/support_check.py` fetched the 300 distinct cited passages of run 4's backtest findings from `gold_knowledge_chunks`
through the SQL warehouse (cached in `data/logs/support_passages.json`) and asked `llama-3-3-70b` one question per
finding: do the cited passages say what the finding says. 458 findings, 400 judged (56 full-agent findings cite only
procurement or benchmark rows, 2 baseline citations were not in the table), 0 judge failures, 558 s. Numbers in
`eval/RESULTS.md`; the headline is that by this judge half of the full agent's passage-cited claims are fully backed
and the baseline's 63% are, with success factors the weak group in both. The 10-finding hand-check sheet is
`eval/support_hand_check.csv`. No live-path change (D47).

## Step 4 (Abhiyan's Nov 2 brief): node timings and the retry
`Agent.stream` stamps every step event with `elapsed_s`; the step list shows it. Three deployed runs of the demo query
(12:24 to 12:26 UTC) took 37.8, 35.6 and 43.3 s inside the app, with one retry (run 2: a rating word; 10.9 s for the
second draft). Model calls are 60 to 85% of a run; the five SQL functions and three searches 5 to 16 s; verify 0.0 s.
Trace spans of five Nepal eval runs give the same split (`eval/RESULTS.md`, "Latency by node"). D46 repairs the most
common first-draft failure (a bare project id as a citation) when it is unambiguous; eval run 6 measures the change in
the first-draft pass rate. The elapsed clock the UI showed on the v17 run (1:25 with a retry: 27.4 + 42.6 s of
synthesis) is consistent with the app's own numbers; the Step 7 run measures the UI-to-app difference.

## Phase 06: eval run 6 (Nov 2, 17:27 to 18:29 UTC, after D46; the first eval logged as an MLflow run)
62 minutes against 36 for run 4 (the endpoint was slower: 39.0 s per full run against 28.4, baseline 18.8 against 13.1).
Backtest full: first-draft pass 19 of 30 (run 4: 17), 14 cases flipped (8 up, 6 down); baseline 18 of 30 (run 4: 26)
with no code change on its path; anticipation full 0.63 (19 scored 1, 11 scored 0), baseline 0.60 (unchanged
distribution); leakage 0, target leaked 0; temporal 5 of 5 clean; design scope 19 of 20, first-draft 50%, 0 errors.
Written up in `eval/RESULTS.md` as the before/after for D46 with the conclusion that the repair cannot be credited
with the two cases. MLflow run `660dd06beeec4861a599416a8d63b3b7` carries the summary metrics (first run with them).

## Steps 5 to 7 (Abhiyan's Nov 2 brief): review, implementation, verification
Step 5: `docs/UI_REVIEW.md`, ten captures of the deployed app with the Nepal result in light and dark
(`docs/screenshots/review_*.jpg`), eleven findings with file, value, effort and risk. Step 6 (about four hours):
an executive summary built from the result's counts and one finding per group (`ExecutiveSummary.tsx`; the same
sentence heads the PAD notes), the contrast panel moved under it, similar projects, history and procurement wrapped
in collapsible sections whose rows carry the counts (`Collapsible.tsx`), the drawer restructured (document named by type
and id, project linked, date, page rule, link first, exact excerpt, the citing finding's basis), timeline cells in
words with a change list, the procurement section led by the 12-month benchmark sentence, the Run button given back
its primary style (a specificity bug), the step list scrolled into view on Run, the understand prompt version shown
when the node did not run. Step 7: 179 Python and 28 frontend tests, production build, axe-core 0 violations in both
themes on the live result, a live run of the demo query (result in 1:04 app time, 1:05 on the UI clock; first draft
passed, 8 findings), after captures `after_01` to `after_06`. Not done from the review: the 25-row table and the
duplicate chip labels.

## Brief 2, step 1: Unity Catalog trace storage (Nov 2, 14:12 to 14:45)
`mlflow.tracing.set_experiment_trace_location(UCSchemaLocation(...))` returned "Creation of UC schema trace locations is
disabled. Please use UC table prefix locations instead." The 3.17 path is `mlflow.set_experiment(name,
trace_location=UnityCatalog(catalog, schema, table_prefix))` with `MLFLOW_TRACING_SQL_WAREHOUSE_ID` set; on the
existing experiment it created the six `lessons_copilot_traces_*` tables, then refused the link: "Experiment
2934270219236835 already contains traces. A UC Trace Destination can only be linked to an Experiment that does not
already contain any traces." A new experiment (id 1974738480414312) linked cleanly. One `understand_only` call from the
laptop against it: `SELECT count(*) FROM lessons_copilot_traces_otel_spans` gives 1 row, 1 trace (the call's single
`llm_json` span); `mlflow.get_trace` returned 0 spans until `MLFLOW_TRACING_SQL_WAREHOUSE_ID` was set, then the one `llm_json`
span (3.8 s): the read path needs the warehouse id, which `scripts/grant_app_sp.sh` step 5 shows. The grant for the app's service principal
was refused by the auto-mode classifier (D48). Step 2: the timeline chips carry their part number ("nco 2024-11-22
context #0" and "#1" instead of two identical labels); UI frozen after this unless a dry run shows a usability problem.

## Brief 2, step 4: completeness of the projects download (Nov 2, `scripts/list_project_ids.py`)
One more cached, polite listing pass per API version, ids only, sorted by id (`srt=id&order=asc`, which both versions
honour; the Oct 31 download paged the v2 default order). v2 lists 22,729 ids; the download holds 22,569; exactly 160
are missing, the number of duplicates the first pass dropped, which confirms that paging a live index skipped one id
for each one it repeated. P511767 is not in v2 at all. v3 lists 28,225 ids (pipeline and recently approved projects
among them, ids up to P520069 with 2026 and 2027 approval dates); 6,017 of those are not in the download, P511767
is one, and 5,873 of them are v3-only. Of the 160 v2 misses, 60 are IEG-rated, so they would be comparables for
some queries: by Global Practice and region the largest groups are Energy and Macroeconomics in East Asia and
Africa; none is Digital or Water in South Asia, so neither demo query loses a comparable. 86 of the 160 have
contract awards; none carries a Digital or Water practice label in the contracts file, and the two whose sector
lists mention digital (P506407 Lebanon, P512635 Jordan) are 2026 approvals outside South Asia; the one South Asian
one with contracts (P154477, Bhutan hydromet, 2016) predates the FY2020 benchmark window. So the benchmark cohorts
for the demo queries are unaffected. That is the demo's luck, not a property of the data: this is a known ingestion
defect, and for queries in the practices and regions where the 60 rated projects fall, the comparables, the base rate
and the contrast can differ from what a complete download would give. Fix (proposal, Module 1.1): after every
download, reconcile the id set against a sorted listing (`srt=id&order=asc`) and re-fetch the missing ids before
loading bronze; for a rebuild, page v3 sorted by id. Tables are not rebuilt before Thursday.
`eval/results/project_listing_check.json` holds the id lists.

## Brief 2, step 3: grounding of causal claims, measured and not shipped (Nov 2, evening)

- **Frozen inputs.** `eval/freeze_inputs.py` replays the 30 run-4 backtest cases up to the synthesize node from the
  run-4 traces (understand output normalised with the live filter values, then find_similar, procurement, retrieve,
  history against the live warehouse and index) and compares the rebuilt synthesize user message with the traced one:
  25 of 30 byte-identical, mean similarity 0.999 (the other five differ in passage order or one passage, since the
  index has been resynced since Oct 31). Saved as `data/logs/frozen_states_run4.json` and on the Volume under
  `eval/frozen/`. The comparison uses the rebuilt state, so both prompts see exactly the same inputs.
- **The run.** `eval/grounding_compare.py`: for each case, v1.1 then v1.2, repeat 1 then 2, interleaved, 120 synthesize
  calls; each draft normalised and verified by the live verify node (attempt 1 only, so "first-draft pass" means what it
  means in the eval); both anticipation judges on the respond text; the support judge on every passage-cited finding.
  3,676 s wall time on the laptop; one MLflow warning at exit (trace export without an experiment id) is harmless, the
  script does not log runs.
- **Errors.** v1.2 repeat 1 lost three cases: two empty generator responses and one finding with an invalid type, each
  twice in a row (the LLM wrapper retries once on validation failure). v1.1 had none in 60 calls. Whether that is the
  prompt or the endpoint's evening is not separable from one run; it counts against the candidate either way.
- **Result and verdict:** `eval/GROUNDING.md` (table, by-type support, hand-written verdict). Not shipped; D47.
- **What did not happen:** no deploy, no rerun of the live presets, no change to retrieval, ranking, verify, schema or
  UI. The hand-check sheets and `verified_by` are untouched.

## Brief 3, step 7: app traces into Unity Catalog, second attempt, reverted (Nov 2, 16:38 to 16:53)

After Abhiyan granted CAN_EDIT on the app-traces experiment, `app.yaml` was pointed at it and the app redeployed. One
`/api/ask` query (Nepal water, as of 2025-10-01) ran in 105 s and returned a UC-style trace id, but no span landed.
The app log names two causes: the service principal lacks MODIFY on the six `lessons_copilot_traces_*` tables
(the tracking server writes them as the caller), and before that the MLflow UC exporter raised "object of type
'_io.BytesIO' has no len()" on the span upload. The second is reproducible without the app: a 25-span trace written
from the laptop to the same experiment hung on the flush and landed nothing, while the 1-span test of the first box
had landed. Library versions are the same in both places except databricks-sdk 0.158 (laptop) against 0.159 (app),
whose diff does not touch the request path. Reverted to the original experiment (deployment `01f1d707a7ae1f4ca4d787c38d378a8e`);
`requirements.txt` untouched. What a later attempt needs is in D48 and step 6 of `scripts/grant_app_sp.sh`.

## Brief 2, step 5: one ISR date (Nov 2)
The observations table took its `report_date` from the catalogue (`docdt`), the detector records from the header
(`extraction.report_date or docdt`), so the timeline said 2023-04-25 for P176543 seq 2 and the change events
2023-04-24. Fixed in `03b_isr_history` (observations use the header date when read) and rerun: observations and events
now agree on 2023-04-24; the reference comparison is unchanged (D49). The temporal check will show the header date at
the next eval run.

## Review of the written deliverables (Nov 2; separate reader, as the interviewer)
Numbers matched the results files. Fixed: the second-judge result was missing where 0.73 vs 0.60 was stated as a
ranking (demo script, Q&A 12/13/15, proposal 2.3) and the proposal still said the judge's human agreement was
"measured on 10 cases"; the ISR extraction was called "accuracy" and the history feature "gated" although the demo
timeline is built from the four unverified records (README, Q&A 17, proposal 3.2 marker, demo limitation line);
the verifier was described as checking "every citation against the data" (it checks existence, dates, rating words
and quoted numbers, not that a passage supports a documented claim) and the backtest as "leakage-free" (it is a
consistency check against the pipeline's own as-of parameters); the proposal's trace line said every answer can be
audited without the deployed-app span caveat; facts: Q&A document sizes (old D34 figures), proposal contract counts
(which run), the May 2024 cancellation vs the Nov 2024 note date, "twelve screenshots", the demo's "first line of the
passage" instruction, a stale placeholder sentence, "after" vs "in or after" the as-of year; filler lines and the
"built in six days" claim removed; IEG, ICR, ISR, PAD, SSE expanded on first use; the demo script cut from about
570 to about 430 spoken words. Not done: the dry run and its log, the hand check, the design-expectation review.

## Second judge (Nov 2, `eval/rejudge.py`, 120 s on the laptop)
`databricks-meta-llama-3-3-70b-instruct` re-judged the 60 findings sets stored in run 4's results file (30 full, 30
baseline; identical inputs to the first judge, same prompt). Full 0.767, baseline 0.767; tie 24, full higher 3,
baseline higher 3; distributions 0: 7, 1: 23, 2: 0 for both systems. Agreement with `gpt-oss-120b`: exact 46 of 60
(77%), within one 60 of 60, linearly weighted kappa 0.466. The first judge's ranking (0.73 vs 0.60) does not survive
a change of judge; the level does. Output `eval/results/rejudge_meta-llama-3-3-70b-instruct_results_20261101T212926Z.json`.

## Review of phases 05 to 07 (Nov 1, late; `prompts/R_review.md` run by a separate reader)
Tests 156 + 13 passing; 15 numbers traced to results files and matched. Findings and what was done:
- Wording: the limitations said the judge's human agreement "is measured on 10 cases only" (nothing was measured;
  `eval/hand_check.csv` is unscored) and that the design expectations were "reviewed by Abhiyan" (they are still to
  be). Corrected in RESULTS.md, README.md and the renderer.
- Run 4's design/full row: the 60% first-draft pass is over 15 rows (dq10, dq12 rate-limited; dq17 to dq19 out of
  scope); dq20 had 0 findings after a failed draft, and dq04 was counted as a pass with 0 findings by the pre-fix
  verifier (a failed model call looked like a pass). Footnoted under the table; run 5 is the row to quote.
- A failed `understand` call (429) was reported as "outside what the copilot covers". Now: "The model call failed
  before the description could be read". Tested.
- Passage text is escaped inside `<evidence>` tags; a passage containing `</evidence>` can no longer close the tag.
  Tested.
- Every chat completion carries a 120 s timeout; the AI Search client has no timeout parameter; no overall run
  deadline (D44 says why). Traces now carry `model`, `prompt.understand`, `prompt.synthesize` tags.
- D44 records the backoff, timeout, temperature, fallback list, rating window, citation repair and the
  `filters_provided` rule.
- Not done, recorded: MLflow run ids are not listed (the eval logs traces, not runs); the leakage scorer checks the
  pipeline against its own parameters (now said in the limitations); the temporal check has no judge; the map is cut
  (README says so); the hand check and basis check wait for Abhiyan.
Deployed runs saved for the demo checklist: `eval/results/deployed_ask_out_of_scope.txt` (a poem request: in_scope
false, coverage "unavailable", the scope message, 2 step events) and `eval/results/deployed_ask_thin.txt` (Digital & AI,
South Asia, Nepal, IPF as of 2008-06-30 with filters given: 0 similar projects even after relaxing, retrieve "thin",
synthesize skipped, coverage "incomplete" with "Fewer than 2 comparable projects have evidence"). A Tuvalu transport
query tried first was not thin (lessons exist for every practice): 25 similar, 5 findings.
Proposal PDF: `scripts/export_proposal.py` (markdown package to HTML with mermaid.js, headless Chrome prints to PDF
after a 15 s virtual-time budget; pandoc and the mermaid CLI are not installable here). Output
`TECHNICAL_PROPOSAL.pdf`, 9 pages, 258 KB; the two diagrams are vector paths in the PDF (1,121 path operators, no
raw mermaid text). The HTML intermediate is gitignored.

## Phase 07 addendum: UI improvements (Nov 1, evening)
After the eval reporting, the React app gained: a validated "Add a project id" box next to the suggested
predecessors (labelled "added by you" against "named in your description"); two presets under the description
box (Nepal digital transformation with as-of 2025-10-01, Nepal rural water) that fill the form without submitting;
a "Retrieved by" row in the evidence drawer (balanced search over similar projects / open search across all
projects / the predecessor's own reports) and the same breakdown in "How this answer was made"; a link from the
trace id to the experiment's traces page (`/ml/experiments/<id>/traces`, built in the backend from the injected
host and the experiment id returned by `mlflow.set_experiment`); and a Stop button that aborts the stream. 12
frontend tests (4 new), build 1.5 s; the bundle is above 500 kB because of recharts, left as is.

Also seen, recorded, not changed (gold data): P176543's change events carry `current_date` 2023-04-24 while the
ISR they come from is dated 2023-04-25 in the timeline; the other dates match. One day off in one report; likely a
timezone conversion in the change detector or the ISR date parser. For Abhiyan to check against the PDF (D17).

## Phase 06: first full eval run (Oct 31, 17:50 to 18:34 UTC, `06_eval`, 20 design + 30 backtest + 5 temporal, 0 errors)
Results file `results_20261031T175053Z.json` on the Volume (kept locally as `eval_results_run1.json`). Two defects made the
run a dress rehearsal rather than the reported result:
- **The anticipation judge never scored anything** (29 of 30 cases `null`, the 30th had no findings): `anticipation_prompt`
  filled its template with `str.format`, and the template's literal `{"score": 0|1|2 ...}` example was read as a
  placeholder (`KeyError '"score"'`), caught and recorded as "judge failed". `tests/test_scorers.py` did not call the
  function. Fixed (`str.replace`) with a test.
- **The full agent's first draft passed verification in only 2 of 29 backtest cases (baseline 27 of 30)**, and 17 to 19%
  of findings were dropped. Traces of 12 cases: 13 of 21 verify events were "observed finding quotes values not in the
  data" on *procurement* findings (US$197.82 million for 197,820,000; "1,500,000" split on commas; dates with a U+2011
  hyphen), 5 were citations not in the evidence (3 of them the bare id "bench"), 1 a real rating contradiction. The
  verifier now accepts amounts scaled to thousands/millions/billions, strips thousands separators and unicode dashes,
  and the bare "bench" citation is repaired before verify. The baseline's 90 to 95% "pass" is not comparable: it has no
  verify step, the scorer only checks that its citations exist.
Numbers that stand regardless: scope accuracy 20/20 (baseline 17/20); per-field filter accuracy global_practice 16/20,
region 19/20, country 18/20, all three 14/20; leakage violations 0 and target leaked 0 in all 30 backtest cases;
temporal set 5/5 with no citation after the as-of date and no forbidden later-event term; mean latency 31 s (design) and
36 s (backtest) for the full agent, 12 to 15 s for the baseline. Filter misses to review with Abhiyan: dq03 (Ethiopia
irrigation chosen as Water, expected Farming), dq09 (Pakistan placed in South Asia, the region the ratings data uses,
expected the newer MENAAP name), dq13/dq15 (Energy / Urban given where the design set expected no GP), dq20 (Honduras
roads-plus-coffee read as Infrastructure), dq02 (no country set). Rerun started 18:4x UTC with both fixes.

## Phase 06: second full eval run (Oct 31, 18:40 to 19:3x UTC), the reported one
Results `results_20261031T184014Z.json` (Volume; local copy `eval_results_run2.json`); rendered to `eval/RESULTS.md` with the
hand-written reading. Full agent: first-draft pass 24% (design) / 31% (backtest), dropped 9%, scope 100%, filters all-three
15/20, anticipation 0.63 (2: 1, 1: 17, 0: 12), leakage 0, target leaked 0, 28.5 to 28.8 s. Baseline: scope 85%, anticipation
0.70 (1: 21, 0: 9), 14 to 16 s. Temporal 5/5 clean. Per case anticipation: tie 20, baseline higher 6, full higher 4; by GP
(full vs baseline summed): Water 12 vs 9 (n 15), Farming 6 vs 9 (n 12), Digital 1 vs 3 (n 3). Remaining first-draft failures
(15 traces read): 12 procurement findings quoting derived numbers, 3 real rating contradictions. `eval/hand_check.csv`
rewritten from this run for Abhiyan's scoring.
Verified in Brave after the redeploy (Nov 1, 23:30 UTC): preset fills the description and sets as of 2025-10-01;
"nepal" in the id box shows the format alert; "p143036" is added as "P143036 (added by you)"; Stop appears while
running; the run passed its first draft (9 findings, 0 problems); the drawer labels the predecessor's NCO passage
"the predecessor's own reports"; the trace id links to the experiment's traces page. Screenshots 08 to 11.
Phone width (Brave window resized to 400 px, measured with `document.documentElement.scrollWidth`): the page was
719 px wide for a 591 px viewport. Two causes, both fixed and redeployed: the page grid's default track
`minmax(auto, 1fr)` let one unbreakable token (the trace id) set the minimum width of the whole page, so the
tracks are `minmax(0, 1fr)` and `code` wraps; and a `<select>` takes its longest option label as minimum width
("Middle East, North Africa, Afghanistan, and Pakistan (146)"), so selects are `width: 100%; min-width: 0` inside
`min-width: 0` cells. After the fix scrollWidth equals the viewport (591 = 591) with the filters panel open; the
similar-projects and timeline tables scroll inside their own wrappers. Screenshot 12. The results section was
measured before the select fix only: the table was the one remaining wide element and it is inside an
`overflow-x: auto` wrapper, so it does not widen the page.

## Tester feedback, one button (Nov 2, late; D50)

Baseline before any change: the live Nepal preset through `/api/understand` then `/api/ask` with the proposed filters
(Digital & AI, South Asia, NP, IPF; P176543; as of 2025-10-01), 28 s, trace `tr-6332ac3507fad983e73410ea79d1a72c`,
relaxed once, 25 comparables, 6 findings, 10 sources, coverage incomplete, first draft passed; the export rendered with
the app's own `findingsToMarkdown` (esbuild bundle of `frontend/src/export.ts`) and saved as `docs/export_before.md`.
After the change (button beside the summary, "Copy as draft PAD notes", content unchanged): deployment
`01f1d728a26b1377998e3cbbaa80db5f`, Nepal preset run in Brave through the page (22 s on the clock, trace
`tr-acb58eecab9b5a405d50d505f9e2ab45`, 6 findings, 10 sources), the clipboard write intercepted
(`navigator.clipboard.writeText` wrapped before the click) and saved as `docs/export_after.md`, 5,292 characters, equal
to the length the page reported. axe-core 4.10.2 (wcag2a, wcag2aa, wcag21aa, best-practice) on that result view: 0
violations in both themes; incomplete 9 colour-contrast nodes and 1 `aria-prohibited-attr` (the elapsed clock's
`aria-label` on a span), both pre-existing. Found in passing, unchanged: 3 of the 21 Sources lines are duplicates (a
chunk retrieved by two searches is listed once per retrieval).

## Export honesty fixes and the subtitle (Nov 2, later; D50)

Deterministic changes to `frontend/src/export.ts` only: the Sources list is deduplicated by chunk id, and the copied
notes open with the statement of what the automated checks cover and do not. A subtitle line, "Evidence from past
projects to inform new project design.", sits under the app title and on the proposal's title page. Verification:
31 frontend tests (two new: the note is the first line and the title follows; a chunk retrieved twice is listed once,
a distinct chunk with the same text is kept, every cited passage id resolves), production build, deployment
`01f1d73c0a021d1c87d037416cc5ba00` (bundle `index-BL_c7FIy.js`), one authenticated Nepal preset run in Brave through
the page (1:01 on the clock, trace `tr-3d77cf2193f79d6442b27ba5358cba2b`, 25 comparables, relaxed once, 9 findings, 9
distinct sources, coverage incomplete). The clipboard write was intercepted and saved as `docs/export_after.md`
(5,899 characters, equal to the length the page reported; the earlier `export_after.md` from the button move, trace
`tr-acb58eecab9b5a405d50d505f9e2ab45`, is superseded). Checked on that text: the note is the first line; 9 citation
ids in findings, 4 structured rows (event, proc) and 5 passage ids, all 5 in Sources; 18 source lines, 18 distinct,
0 duplicates (the earlier export of the same preset had 21 lines with 3 repeats); every source line carries the
project id, source type, date and URL as the evidence row holds them, nothing added. axe-core 4.10.2 on that result
view, 0 violations in light and in dark; incomplete 11 colour-contrast nodes and the elapsed clock's `aria-label`,
as before. Agent and prompts: unchanged (no file under `src/agent/` touched; the run took the usual path, first draft
passed). A header layout adjustment followed, CSS only: the first deploy with the subtitle pushed the tagline and the theme
toggle to a second row at 1920px (header 136px tall); the brand block became a two-row grid so the subtitle sits under
the title without widening the block (deployments `01f1d73cd9df1bbda2d6f1c62b7cbd6a`, then `01f1d73d32f11ad8aaa86797b3d93540`
serving `index-B3uSgk-L.js`). Checked on the deployed empty page in Brave at 1920px: title, tagline and toggle on one
row, header 79px; no second agent run.

## Two clarifications before the freeze (Nov 3, morning; documentation only)

**"9 distinct sources" against 18 Sources lines, in the same export.** The two counts measure different things. The
summary's "citing N distinct sources" is the number of distinct citation ids that appear in the findings
(`summaryCounts` in `frontend/src/components/ExecutiveSummary.tsx`: the set of every finding's citations). In the Nov 2
run saved as `docs/export_after.md` that set has 9 ids: 5 passage ids and 4 structured-row ids (two `event` rows of the
predecessor's history and two `proc` rows). The Sources section lists every passage the run retrieved that has a URL,
one line per chunk id after the dedupe (18 in that run), whether or not a finding cites it; structured rows have no
URL and are not listed there. So 18 is the retrieved evidence a reader can open, 9 is what the findings actually
cite, and the 5 passage ids among the 9 are all among the 18. Neither number is generated; both are counts of the
result object. The same holds for `docs/export_before.md` (10 cited: 3 passage ids and 7 structured ids; 21 Sources
lines, 18 distinct, before the dedupe shipped).

**Deployed-app traces still have no spans; the notebook trace stays in the demo.** Checked Nov 3 from the laptop
without touching permissions or the deployment: the app logs to `/Users/<your-email>/wb-lessons-experiment`
(`app.yaml`, unchanged after the D48 revert). `MlflowClient().get_trace` on the three app runs of Nov 2 evening
(`tr-6332ac3507fad983e73410ea79d1a72c`, `tr-acb58eecab9b5a405d50d505f9e2ab45`, `tr-3d77cf2193f79d6442b27ba5358cba2b`)
raises "cannot be loaded because it is missing span data" for each, and `search_traces` over that experiment finds no
trace at all since Nov 2, 20:00 EST, because traces without span data are not returned. The newest traces it does
return (spans 6 to 7 each) are laptop and notebook runs. The cause is the one recorded in D48 and the phase-07
addendum: the app's exporter cannot reach the workspace storage host, and the Unity Catalog alternative needs the step-6
grants plus a fix for the multi-span upload. So for the demo the trace shown is a notebook trace of the same query, as
`docs/DEMO_SCRIPT.md` already says; the How-made panel's trace id from the app identifies the run but opens to no spans.

## Demo video (Nov 4)

`docs/demo_video.mp4` (5 min 5 s, 6 MB, 1552x782, narrated) was produced without a screen recorder: the app was driven in
Brave through the browser automation extension, one tab screenshot every one to three seconds, and the frames were stitched
with ffmpeg; the narration is `docs/demo_video_narration.json` read by a Microsoft neural voice (edge-tts), timed per
section. The run shown is a real run of the deployed build (`index-B3uSgk-L.js`, same bundle as the app) against the
same workspace, but served locally: the deployed app sits behind the workspace sign-in, which only Abhiyan can do, so
the FastAPI backend was started on the laptop with the `wb` CLI profile (`DATABRICKS_TOKEN` from `databricks auth
token`, because the AI Search client accepts only a token or a service principal, not the profile) and the Vite preview
on port 4173 proxied `/api` to it. Run numbers in the video: 1 min 25 s, 25 comparables (relaxed once), passages from 4
of them plus 3 from the open search, 10 findings citing 9 sources, first draft passed, coverage incomplete, predecessor
4 reports and 5 rating changes; trace `tr-d00b9f87532abdcf8708205bf2c4305f`. The app compute was found STOPPED at
10:55 (24-hour rule) and restarted with `databricks apps start` only, no redeploy; it was warmed once from the CLI
(69 s, 7 findings) before recording. The three title, numbers and limitations cards are static HTML; every number on
them is from `docs/TECHNICAL_PROPOSAL.md` section 4 and 5. No product, prompt or evaluation change.

**Second cut (Nov 4, afternoon), after Abhiyan watched the first:** the voice is now `en-GB-RyanNeural`
(edge-tts, rate +3%; a US voice, Brian, was tried first and Abhiyan asked for a swap) and the script is first person and conversational, 963 words in 50 short clips with an explicit
pause after each (0.4 to 1.2 s) instead of one paragraph per section; the title card says the narration is a
synthesized voice reading Abhiyan's script. A fourth card, "Where the data comes from", was added after the problem
statement: the four public sources with their loaded sizes (22,569 projects; 12,640 rated projects; 296,096 contracts;
1,126 completion documents and 53 history documents; 9,103 evaluations split into 13,388 lessons), the download
discipline, bronze/silver/gold, the 43,418-chunk index and the three-GP document scope, all from the tables above and
`docs/DATA_SOURCES.md`. The cards are rendered by headless Chrome from the same HTML. The app frames and the run are the
ones recorded in the morning, unchanged. Length 7 min 46 s, 8.5 MB. The first cut is kept only in the session
scratchpad. A build bug fixed on the way: `-shortest` left the last card running 27 s past the audio, so the output
is now cut at the audio length.

**Third cut (Nov 4, evening): Abhiyan's own voice.** He found the synthetic voices mispronounced his name and asked
to use his own. He recorded 25 seconds (the intro and one sentence naming the two Nepal projects). Those two passages
are in the video as recorded (level raised 6 dB, nothing else). The other 46 clips are generated from a 10.5-second
excerpt of that recording by F5-TTS (`F5TTS_v1_Base`, open weights, run locally on the laptop, speed 0.92), and the
title card says so: "narration: my voice, intro recorded, the rest generated from that recording". Acronyms, years and
decimals are written out for the model ("I E G", "twenty twenty-four", "zero point seven three"); ten sentences were
reworded for it (for example "cannot" for "can't", after a first pass dropped a negation), and
`docs/demo_video_narration.json` is the text as spoken. Every clip was transcribed back with Whisper (`small.en`) and
compared with its text; four clips with a misread word were regenerated with another seed and re-checked. A first pass
was discarded: a cutting bug had silenced the end of the voice sample, which made the model speak the missing words
("which came before it") at the start of 17 clips. Frames, run and cards are unchanged apart from the title card's
narration note. Length 6 min 59 s, 8.2 MB. Not checked by ear by anyone but Abhiyan.
