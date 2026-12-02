# Architecture map: what the code does, checked against the code

Written Nov 6, 2026 from commit `b72e970` (local tag `v1-demo`). Read-only audit: no code was changed, no model
call or eval was run. Every statement here was read in the file named next to it. Where a doc disagrees with the
code, the code wins and the difference is listed in section 10. Line numbers are as of the tag.

Paths are relative to the repo root. `src/app/static/` is the built copy of `frontend/`; read `frontend/src/`.

## 1. One request, end to end

The browser makes **two** calls for one answer. The first proposes filters; the second runs the graph.

| # | where | file and function | what happens |
|---|---|---|---|
| 1 | browser | `frontend/src/components/DescribeForm.tsx` `submit()` | "Find lessons" calls `onSubmit(description)`; an empty box sends the `EXAMPLE` text |
| 2 | browser | `frontend/src/App.tsx` `handleDescribe()` | calls `understand(text)` from `frontend/src/api.ts`: `POST /api/understand` with `{description}` |
| 3 | server | `src/app/main.py` `understand()` route | `get_agent()` builds the agent once (lazy, under a lock), then runs `Agent.understand_only()` in a thread |
| 4 | server | `src/agent/graph.py` `Agent.understand_only()` | runs the `understand` node directly (one model call), then `tools.find_related_projects()` for predecessor suggestions. No graph run here |
| 5 | browser | `App.tsx` `handleDescribe()` then `components/FilterChips.tsx` | stores `filters` and `related`; the user edits Global Practice, region, country, instrument, related projects and the as-of date |
| 6 | browser | `App.tsx` `handleRun()` then `frontend/src/useAgentRun.ts` `run()` | `fetch('/api/ask', POST)` with `{description, filters, related_project_ids, as_of_date}`. `fetch` and a `ReadableStream` are used because `EventSource` cannot POST |
| 7 | server | `main.py` `AskRequest` | Pydantic checks: description 1 to 5,000 characters, at most 10 related ids, each id matches `^P\d{6}$`, `as_of_date` is a date. A bad request is a 422 before anything runs |
| 8 | server | `main.py` `ask()` | returns a `StreamingResponse` of `with_heartbeat(real_agent_events(request))`, media type `text/event-stream` |
| 9 | server | `main.py` `real_agent_events()` and `iterate_in_thread()` | the graph is synchronous, so `agent.stream(...)` runs in a worker thread and hands each item to the event loop through an `asyncio.Queue` |
| 10 | server | `graph.py` `Agent.stream()` | builds `initial_state(...)`, then `self.graph.stream(state, stream_mode="updates")`. For every node update it yields one `{"type": "step", ...}` per event, stamped with `elapsed_s`; after `respond` it yields `{"type": "result", "output": ...}` |
| 11 | server | `main.py` `sse()` | each item becomes one frame: `event: step` or `event: result` or `event: error`, then `data: <one JSON line>`, then a blank line |
| 12 | server | `main.py` `with_heartbeat()` | when nothing arrives for 15 s (`HEARTBEAT_SECONDS`) it sends `: ping`, a comment line SSE parsers ignore |
| 13 | browser | `useAgentRun.ts` `parseSseChunk()` and `run()` | splits the byte stream on blank lines, skips lines starting with `:`, `step` frames append to `events`, the `result` frame sets `result`, an `error` frame throws. A stream that ends without a result is an error |
| 14 | browser | `components/StepList.tsx` | renders `events` live, with the clock and, for verify, the problems the verifier found |
| 15 | browser | `App.tsx` | when `result` is set: `ExecutiveSummary`, the coverage banner (`result.message`), `ContrastPanel`, `Findings`, `SimilarProjects`, `HistoryTimeline`, `ProcurementPanel` (lazy-loaded), `HowMade`. A citation chip looks its id up in the `citables` map and opens `EvidenceDrawer` |

Because the browser sends `filters` in step 6, `initial_state` sets `filters_provided = True` and the graph
**skips the understand node** (`graph.py` `_entry`). In the UI flow the understand model call happens in step 4,
before Run is pressed. The graph only runs understand itself when `/api/ask` gets no filters (the eval, or curl).

Other routes in `main.py`: `GET /api/health`, `GET /api/filters` (the allowed values for the selects, from
`gold_filter_values`). The static React build is mounted last so `/api/*` always wins.

## 2. The graph

Defined in `src/agent/graph.py` `build_graph()`. Nodes are the functions of the same name in `src/agent/nodes.py`,
each bound to a `Toolbox` (SQL runner, search index, model client, filter values) so tests can pass fakes.

```
START --_entry--> understand --_after_understand--> find_similar          (out of scope -> respond)
START --_entry--> find_similar                                           (when filters were provided)
find_similar --_after_find_similar--> find_similar                       (loop 1: relax once)
find_similar --> procurement --> retrieve --_after_retrieve--> history   (thin evidence -> respond)
history --> synthesize --> verify --_after_verify--> synthesize          (loop 2: one retry)
verify --> respond --> END
```

**State** (`src/agent/schemas.py` `State`, a `TypedDict`, `total=False`): `description, filters, filters_provided,
in_scope, understanding, relaxed, related_project_ids, similar_projects, base_rates, procurement, evidence_chunks,
evidence_sides, thin_evidence, history, draft, verification, attempts, as_of_date, as_of_fy, exclude_project_id,
tool_errors, output, events`. Nodes return partial updates. `events` is `Annotated[list[dict], operator.add]`, so
each node's events are appended, not overwritten. Starting values: `graph.py` `initial_state()`.

**Branches** (all in `graph.py`):
- `_entry`: `filters_provided` true goes to `find_similar`, otherwise `understand`.
- `_after_understand`: `in_scope` false goes straight to `respond`.
- `_after_retrieve`: `thin_evidence` true goes to `respond`, skipping history, synthesize and verify.

**Loop 1, search relax.** `nodes.find_similar()` relaxes when all three hold: close matches `< MIN_CLOSE_MATCHES`
(5), `state["relaxed"]` is false, and a country filter is set (`RELAX_DROPS = ("country_iso2",)`). It then drops the
country, sets `relaxed = True` and emits an event with status `relaxing`. `_after_find_similar` loops back only if
the last event is a `find_similar` event with status `relaxing`. On the second pass `relaxed` is already true, so the
status is `done` and the graph moves on. **Limit: one relax.**

**Loop 2, verify retry.** `nodes.synthesize()` adds 1 to `attempts` each time. `_after_verify` goes to `respond` if
`verification.passed` or `attempts >= MAX_SYNTHESIZE_ATTEMPTS` (2); otherwise back to `synthesize`, which now gets
the verifier's problem list in the prompt (`synthesize_messages()`, the `{{retry_block}}`). **Limit: two drafts.**

**Backstop.** `RECURSION_LIMIT = 12` is passed in the config of every `invoke`/`stream`. The longest legal path is
11 node visits (understand, find_similar twice, procurement, retrieve, history, synthesize, verify, synthesize,
verify, respond).

**Thresholds** (constants at the top of `nodes.py`): `MIN_CLOSE_MATCHES = 5`, `MIN_PROJECTS_WITH_EVIDENCE = 2`,
`MIN_PROJECTS_PER_SIDE = 2`, `MAX_SYNTHESIZE_ATTEMPTS = 2`, `SIMILAR_MAX_ROWS = 25`, `EVIDENCE_PER_SIDE = 6`,
`OPEN_EVIDENCE_K = 6`, `HISTORY_EVIDENCE_K = 6`.

## 3. Every model call on the live path

All calls go through one function: `src/agent/llm.py` `Llm.json(schema, system, user)`.

| | understand | synthesize |
|---|---|---|
| node | `nodes.understand()` | `nodes.synthesize()` |
| when | once per description (`/api/understand`); inside the graph only if no filters were sent | once per run, twice if verify fails |
| prompt file | `src/agent/prompt_templates/understand.md`, version 1.0 | `src/agent/prompt_templates/synthesize.md`, version 1.1 |
| system message | the template with the allowed Global Practices, regions and instruments filled in | the template with `{{retry_block}}` filled (empty on the first draft) |
| user message | the description inside `<<< >>>` and the JSON schema of `Understanding` | built by `nodes.synthesize_messages()` in this order: filters and as-of date; base rate; similar-projects table; IEG outcome facts; procurement rows; predecessor history; whether a contrast is possible; evidence passages in `<evidence>` tags; the user's description inside `<<< >>>`; the JSON schema of `Draft` |
| output schema | `schemas.Understanding`: `in_scope, filters, related_project_ids, themes, reason` | `schemas.Draft`: `findings[] {type, basis, text, citations}, contrast_possible, notes` |

**Model.** `MODEL = os.environ["WB_MODEL_ENDPOINT"]`, default `databricks-gpt-oss-120b`; `app.yaml` sets the same
value. Temperature 0, `max_tokens` 3000, `response_format={"type": "json_object"}`, timeout 120 s per completion
(`LLM_TIMEOUT_SECONDS`). The client is the workspace's OpenAI-compatible client (`_default_chat()`).

**Fallbacks.** `FALLBACK_MODELS` is a tuple that **nothing reads**. There is no automatic switch to another model.
Changing model means changing `WB_MODEL_ENDPOINT` and redeploying.

**What happens when a call goes wrong** (`Llm._complete()` and `Llm.json()`):
1. Rate limit (HTTP 429 or the text `REQUEST_LIMIT_EXCEEDED`): wait 20 s and retry, wait 40 s and retry, then raise.
   Any other error, including a timeout, is raised at once with no retry.
2. Output that is not valid JSON or does not match the Pydantic schema: one repair call that sends the validation
   error and the previous answer back. If that fails too: `LlmError("model output failed validation twice")`.
3. The node catches the exception. `understand` returns `in_scope=False` with `understanding.error`, and `respond`
   then says the model call failed (not "out of scope"). `synthesize` returns a draft with `error` and no findings;
   `verify` records that as a failed attempt, so the graph may retry synthesize once; if it fails again `respond`
   sets coverage `unavailable`.

So one `/api/ask` from the UI makes 1 synthesize completion in the normal case and at most 4 (two drafts, each with
one repair), not counting rate-limit retries. `/api/understand` adds 1 (at most 2).

Other model calls exist only off the live path: the anticipation judge in `notebooks/06_eval.py`
(`judge_anticipation`), the support judge in `eval/support_check.py`, the second judge in `eval/rejudge.py`, the
prompt comparison in `eval/grounding_compare.py`, and the ISR extraction fallback in `notebooks/03b_isr_history.py`.

## 4. For each node: what code decides, what the model decides

| node | code decides | model decides |
|---|---|---|
| understand | which values are allowed (`filters.normalize_filters` maps the model's words to exact stored values and reports what it could not map); in scope only if the model said so **and** a Global Practice was matched | reading the description: practice, region, country, instrument, related project ids, themes, in scope or not |
| find_similar | everything. SQL function `find_similar_projects` (defined in `notebooks/04_tools.py`): same Global Practice is a hard filter, then +3 same country, +2 same region, +1 same instrument, +1 evaluated within 8 fiscal years; close match is a score of 3 or more; 25 rows. Base rate from `rating_breakdown`. Whether to relax | nothing |
| procurement | everything. `tools.procurement_profile` (SQL over `silver_contracts`) and `tools.time_to_contract_benchmark` (rows from `gold_time_to_first_contract`, Aalen-Johansen curve in Python with `lifelines`) | nothing |
| retrieve | everything. `tools.balanced_evidence`: one hybrid search over the successful similar projects and one over the unsuccessful ones, 6 each, interleaved by `merge_balanced`. Then `nodes.open_evidence`: one search over all projects, 6 rows, tagged `retrieval="open"`. Thin evidence if fewer than 2 projects have balanced passages | nothing (the search engine ranks; no LLM) |
| history | everything. `tools.get_project_history` (ISR observations and `gold_change_events` up to the date) and `tools.search_history_evidence` (passages from that project's ISRs, restructuring papers and cancellation note). Skipped when no related project was named | nothing |
| synthesize | the context and its order; repairing two citation shorthands (`verify.normalize_citations`: bare `bench`, and a bare project id when exactly one citable item belongs to that project) | the findings: which evidence to use, the wording, the type and basis labels, which ids to cite, the notes |
| verify | everything (section 5) | nothing |
| respond | everything: drops findings that still fail, sets `coverage` and `message` from counts and errors (never from the model's notes), masks outcomes again by evaluation year, builds the output dict | nothing |

The model writes; it never chooses which projects are similar, what the base rate is, what changed in a rating, or
whether its own answer passes.

## 5. The verifier

`src/agent/verify.py` `verify_draft(findings, context)`, called by `nodes.verify()`, which builds the `Context` from
state. Pure code, no model. It returns a list of problems and the indexes of failing findings.

**What it checks, per finding:**
1. There is at least one citation.
2. Every citation id exists in what the model was given: an evidence `chunk_id`, a change-event id
   (`event:<project>:<n>`), or a procurement row id (`bench:time_to_first_contract`, `proc:<project>`).
3. Nothing cited is dated after the as-of date (`_dated_after` looks at `doc_date`, `current_date`, `report_date`,
   `last_signing_date`).
4. Rating words. Each of the six IEG rating words in the text is read as a claim about the nearest project id within
   120 characters (`_rating_subject`). If that project's outcome is unknown as of the date, any rating word fails. If
   it is known, the word must equal it. A word that is one of the related project's own ISR ratings is allowed.
5. For findings labelled `observed` only: every ISO date must be a date in the data, and every number or rating word
   must be among the observable values (`_observed_values`: outcomes, change-event values, base-rate numbers,
   benchmark and procurement-row numbers, with rounding and percent and million forms from `_number_forms`). Project
   ids, citation ids and dates are removed first so their digits are not read as numbers. Four-digit years pass.

**What it cannot check:**
- Whether the cited passage actually says what the finding says. It checks that the id exists, not the meaning. A
  finding can cite a real passage and misstate it and still pass.
- Numbers inside `documented` or `interpretation` findings. Only `observed` findings get the number check.
- Whether the basis label is right. A finding the model should have called `interpretation` passes if it is labelled
  `documented`.
- Causal claims ("because", "led to").
- A rating word with no project id within 120 characters, or about a project that is not in the similar set or the
  evidence. Those are skipped.
- Numbers quoted from passage text in an `observed` finding are not looked up in the passage; they fail unless the
  same number is in a structured row.
- Whether anything important was left out.

This is why `eval/support_check.py` exists: it measures, with a judge model and a hand check, how often cited
passages back the statement. That check is offline; it is not in the live loop.

## 6. The as-of date

One date from the UI (`as_of_date`, default today) becomes two cutoffs in `graph.initial_state()`: the date itself,
and `as_of_fy = fiscal_year(as_of_date)` (`src/etl/clean.py`: July to June, so 2025-10-01 is FY2026).

| what | where the cutoff is applied | rule |
|---|---|---|
| similar projects | SQL function `find_similar_projects` in `notebooks/04_tools.py` | `as_of_fy = 0 OR p.evaluation_fy < as_of_fy`; `exclude_project_id` removes the target |
| base rate | SQL function `rating_breakdown`, same file | same two conditions |
| evidence passages | `tools.build_search_filters()` sends `{"evaluation_fy <": as_of_fy}` and `{"project_id NOT": exclude}` to AI Search, so the filter runs inside the search | a chunk's `evaluation_fy` is the lesson's own year, or the document's date as a fiscal year |
| outcome shown on a passage | `tools.mask_outcome()` after each search | if the rating was assigned in or after `as_of_fy`, outcome becomes `unknown` |
| predecessor timeline | `tools.get_project_history()` | `report_date <= as_of_date` on `silver_isr_observations`, `current_date <= as_of_date` on `gold_change_events` |
| predecessor passages | `tools.search_history_evidence()` | `{"doc_date <=": as_of_date}` in the search filter, plus `mask_outcome` |
| procurement precedents | `tools.procurement_profile()` | `signing_date <= as_of_date` in the SQL |
| benchmark | `tools.time_to_contract_benchmark()` then `rederive_outcomes()` | projects approved after the date are dropped; a signing or closing after the date has not happened yet, so the project is counted as still waiting |
| second belt | `nodes.known_outcomes()`, `nodes._similar_table()`, `nodes.respond()` | mask any similar project whose `evaluation_fy >= as_of_fy`. The SQL already removes those, so this normally does nothing |
| third belt | `verify._dated_after()` | a citation dated after the as-of date fails the finding |

Everything is filtered at the source; nothing relies on the model to ignore later facts.

**How the backtest shows no leakage** (`eval/build_backtest.py`, `notebooks/06_eval.py`, `eval/scorers.py`):
- Each of the 30 cases is a real project evaluated in FY2023 or later. The query is its objective text, the ground
  truth is its IEG lessons, `as_of_fy` is its own evaluation year and `exclude_project_id` is itself. The notebook
  runs it with `as_of_date = July 1` of the year before, so `fiscal_year(as_of_date)` equals the evaluation year.
- `scorers.leakage_violations(output, as_of_fy, as_of_date)` scans the output: any evidence with
  `evaluation_fy >= as_of_fy`, any evidence dated after the date, any similar project showing an outcome rated in or
  after the year, any history report or change event after the date.
- `target_leaked`: the target project's id among the similar projects or the evidence.
- Result in `eval/RESULTS.md` (run 4): leakage violations 0 and target leaked 0, for both systems, 30 cases each.
- Temporal set (5 cases, `TEMPORAL` in the notebook): history as of a date before a known later event; counts
  citations after the date (0) and forbidden later-event words in the findings (0), by plain string matching.

Limits of that evidence, from the code: it is a check of the pipeline against its own parameters, not an independent
audit (RESULTS says so). One of the scanner's sub-checks, "evidence shows an outcome rated in or after the year",
reads `rating_evaluation_fy`, and `nodes.respond()` does not put that field in the output's evidence. For the full
agent that sub-check can never fire; it only works on the baseline's raw chunks. The masking itself is covered by a
unit test (`tests/test_tools.py`, `tests/test_graph.py::test_known_outcomes_masks_similar_by_fy...`).

## 7. Tests and evals

| command | what it covers | calls a model? |
|---|---|---|
| `.venv/bin/python -m pytest -q` | 192 tests in `tests/`, all with fakes (run Nov 6: 192 passed). `test_graph.py`: every branch and both loop limits, the skip of understand, stream order, failed model calls. `test_verify.py`: each verifier rule. `test_llm.py`: rate-limit waits, timeout on every call. `test_app_sse.py`: routes, SSE frames, heartbeat, 422s. `test_tools.py`: SQL literals, search filters, masking, balanced merge, benchmark re-derivation. `test_filters.py`, `test_clean.py`, `test_chunking.py`, `test_parsers.py`: ETL. `test_isr_*.py`, `test_change_detector.py`: history. `test_scorers.py` and the `eval/` helpers | no |
| `cd frontend && npm test` | 31 Vitest tests (run Nov 6: 31 passed): SSE parsing and the run hook (`useAgentRun.test.tsx`), components, export, scrolling | no |
| `cd frontend && npm run build` | type-check (`tsc -b`) and build into `src/app/static/` | no |
| `notebooks/06_eval.py` on serverless, job spec `scripts/jobs/06_eval_run.json`, parameters `set` and `limit` | full agent and baseline on 20 design queries, 30 backtest cases, 5 temporal cases, 3 procurement checks; writes `results_<time>.json`; `eval/write_results.py` renders `eval/RESULTS.md` | yes |
| `.venv/bin/python eval/build_backtest.py` | rebuilds `eval/backtest.jsonl` from the downloaded data | no |
| `eval/support_check.py` | judge model labels whether each cited passage backs its finding | yes |
| `eval/rejudge.py` | re-scores anticipation with a second judge model | yes |
| `eval/grounding_compare.py`, `eval/freeze_inputs.py`, `eval/write_grounding.py` | prompt v1.1 against v1.2 on frozen inputs; result in `eval/GROUNDING.md` | yes |
| `eval/make_blind_sheets.py`, `eval/merge_hand_checks.py --report --reveal` | builds the blind hand-check sheets and merges the labels | no |
| `eval/support_failures.py` | groups the support failures from an existing results file | no |
| `eval/isr_extraction.py` | ISR extraction accuracy against `reference/isr_reference.json`; result in `eval/ISR_RESULTS.md` | no |
| `eval/node_timings.py <sse files> [--traces ids]` | per-node seconds from recorded streams; model and search split from MLflow spans | no |

Nothing in the last nine rows was run for this audit.

## 8. Timing (from existing records only)

Source: `eval/RESULTS.md`, "Latency by node and the retry", and the three recorded streams
`eval/results/nepal_run_{1,2,3}.sse` (deployed app, Nepal digital case, Nov 2).

| step | run 1 | run 2 | run 3 |
|---|---:|---:|---:|
| understand (model) | 4.8 | 3.6 | 5.3 |
| find similar (SQL) | 6.1 | 2.5 | 2.5 |
| procurement (SQL) | 3.9 | 1.7 | 1.8 |
| retrieve (three searches) | 3.2 | 1.5 | 1.4 |
| history (SQL and search) | 2.4 | 1.2 | 1.3 |
| synthesize, draft 1 (model) | 17.4 | 14.2 | 31.0 |
| verify (code) | 0.0 | 0.0 | 0.0 |
| synthesize, draft 2 | | 10.9 | |
| total, seconds | 37.8 | 35.6 | 43.3 |

These three were recorded without filters in the request, so understand ran inside the graph. In the UI that call
happens before Run, so a UI run's stream starts at find similar.

Model calls per run, from MLflow spans of five Nepal eval runs (same section of RESULTS): 2, 2, 3, 3, 2; model time
13 to 46 s of 20 to 55 s. Means from the eval table (run 4): full agent 19.4 s on design queries and 28.4 s on the
backtest; baseline 10.9 s and 13.1 s.

**What is not recorded, and what recording it would need:**
- Tokens per call. `Llm._complete()` reads them and writes them to the log, and `LlmCall` holds them, but they are
  not put in the step events or the output. Recording them means adding them to the synthesize event.
- Time per tool inside a node. `ToolResult.seconds` exists for every tool but is not put in the events.
- Spans for the deployed app. RESULTS says the app's own traces carry no spans, so the model and search split comes
  from notebook runs only.
- A distribution. Three recorded live streams and five traces are not enough for a p50 or p95.

## 9. Known gaps (all read in the code or the results files)

- The verifier does not check meaning (section 5).
- No automatic model fallback (section 3).
- Filters sent by the browser are not re-checked on the server. `graph.initial_state()` takes the dict as it is. The
  values are quoted by `tools.sql_literal()`, so they cannot break the SQL, but an unknown value simply finds nothing.
- Themes are lost in the UI flow. `/api/understand` returns them, `AskRequest` has no field for them, so
  `nodes.retrieve()` searches with the description alone. They are used only when understand runs inside the graph.
- Stopping a run in the browser does not stop it on the server. `iterate_in_thread()` has no cancel; the worker
  thread runs the graph to the end.
- AI Search calls have no timeout (`tools.EvidenceIndex._search`); SQL has 50 s; the model has 120 s.
- One of the leakage scanner's sub-checks cannot fire on the full agent (section 6).
- `Llm.calls` is a list on the one shared client and grows for the life of the app process.
- The app code has no authentication or rate limiting of its own; it relies on the Databricks Apps sign-in.
- Predecessor suggestions (`Agent.understand_only`) are not filtered by the as-of date. The history itself is.
- From the results files: the ISR reference set has 0 of 13 records confirmed by a person (`eval/ISR_RESULTS.md`);
  the anticipation judge's agreement with a human is still marked pending (`eval/RESULTS.md`); 160 projects are
  missing from the download, 60 of them rated (`eval/RESULTS.md`, limitations).

## 10. Where the docs and the code disagree (the code wins)

| doc | says | code |
|---|---|---|
| `docs/ARCHITECTURE.md`, entry points | `run(description, filters=None, as_of_fy=None, exclude_project_id=None)` | `Agent.run(description, filters, related_project_ids, as_of_date, exclude_project_id)`; `as_of_fy` is derived from `as_of_date` |
| `docs/ARCHITECTURE.md`, output schema | benchmark as `share_contracted_by_months`, `n_competing`, `n_censored`; precedents as `by_category`, `by_method` | benchmark has `by_horizon` (`6m`, `12m`, `18m`), `n_signed`, `n_closed_without`, `n_still_waiting`, `curve`; precedents have `rows`, `method_mix`, `n_with_contracts` |
| `docs/ARCHITECTURE.md`, output schema | timeline entries with flat `pdo_progress`, `implementation_progress`, `overall_risk` | each entry has `ratings: {field: value}`, `pages`, `method` |
| `docs/ARCHITECTURE.md`, coverage | four states including `conflicting` | `conflicting` is in the type (`schemas.Coverage`, `frontend/src/types.ts`) but `nodes.respond()` never sets it |
| `docs/ARCHITECTURE.md`, 4c | precedents come from `gold_procurement_profile` | `tools.procurement_profile()` recomputes from `silver_contracts` so the date cutoff can apply |
| `docs/ARCHITECTURE.md`, 4c | "contracts signed before `as_of_date`" | `signing_date <= as_of_date`, the day itself is included |
| `docs/ARCHITECTURE.md`, tools | `get_project(project_id)` listed as an agent tool | the function takes `(project_id, as_of_fy)` and no node calls it |
| `docs/ARCHITECTURE.md`, lakehouse table | observation `method (ai_extract / llm / reference)` | `src/history/schema.py` also allows `parser`; the history tool reads only `parser` and `llm` rows |
| `docs/TECHNICAL_PROPOSAL.md` diagram | synthesize is "one model call" | one per draft, up to two drafts, each with up to one repair call |
| `src/agent/prompt_templates/synthesize.md` | asks the model for `contrast_possible` | the field is parsed and then ignored; the contrast rule is computed from retrieval counts in `nodes.respond()` |
| `src/agent/schemas.py` | `AgentOutput` described as the output schema | never used to validate; `nodes.respond()` builds a plain dict and only `Finding` is validated |
| `eval/RESULTS.md`, latency table | an "understand" row inside the run | true for the recorded streams; in the UI that call happens before Run (section 8) |
| `docs/DECISIONS.md` D12 title | "fallback `databricks-llama-4-maverick`" | no fallback is wired; the same file says so further down (the `FALLBACK_MODELS` note), so this one is a title that reads stronger than the code |

Not checked in this pass: the ETL notebooks (`01_bronze`, `02_silver_gold`, `03_index`, `03b_isr_history`) against
the table counts in `docs/DATA_NOTES.md`, and the numbers in the proposal against the results files. This map covers
the request path, the agent and the evaluation code.
