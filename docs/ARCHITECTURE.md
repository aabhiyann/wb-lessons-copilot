# Architecture

## Overview

```mermaid
flowchart LR
  subgraph Laptop["Laptop (coding assistant)"]
    DL[download scripts<br/>Projects API, WDS, Finances One,<br/>IEG lessons CSV]
  end
  subgraph DBX["Databricks Free Edition"]
    VOL[(UC Volume<br/>raw files)]
    BR[(bronze tables)]
    SI[(silver tables<br/>cleaned, typed)]
    GO[(gold tables<br/>project_profile<br/>knowledge_chunks)]
    IDX[[AI Search index<br/>Delta Sync, managed embeddings]]
    FN[UC SQL functions<br/>find_similar_projects<br/>rating_breakdown]
    ML[(MLflow 3<br/>traces + evals)]
    subgraph APP["Databricks App"]
      UI[React UI]
      API[FastAPI]
      AG[LangGraph agent<br/>understand, find, retrieve,<br/>synthesize, verify]
    end
    LLM[[Foundation model<br/>via Unity Gateway]]
  end
  DL -->|databricks fs cp| VOL --> BR --> SI --> GO
  GO --> IDX
  GO --> FN
  UI --> API --> AG
  AG --> FN
  AG --> IDX
  AG --> LLM
  AG --> ML
```

## Naming (use these everywhere)
- Catalog `workspace` (Free Edition default), schema `wb_lessons`. One schema, layer as a name prefix.
- Tables: `bronze_projects`, `bronze_ratings`, `bronze_lessons`, `bronze_documents`, `bronze_contracts`, `bronze_history_documents` (the last two added Oct 31, D33), `silver_projects`,
  `silver_ratings`, `silver_lessons`, `silver_documents`, `gold_project_profile`, `gold_knowledge_chunks`, `gold_filter_values`,
  plus the history tables `silver_isr_reports`, `silver_isr_observations`, `gold_change_events`,
  and the procurement tables `silver_contracts`, `gold_procurement_profile`, `gold_time_to_first_contract`.
- Volume: `workspace.wb_lessons.raw` (path `/Volumes/workspace/wb_lessons/raw/`).
- AI Search endpoint `wb-lessons`; index `workspace.wb_lessons.gold_knowledge_chunks_index`.
- Column names: `project_id, global_practice, region, country_iso2, instrument, outcome, outcome_score, successful, evaluation_fy`.
- MLflow experiment: `/Users/<you>/wb-lessons-experiment`. Workspace code folder: `/Workspace/Users/<you>/wb-lessons-copilot`.
- Trace storage for the deployed app (D48, Nov 2): a second experiment `/Users/<you>/wb-lessons-app-traces` linked to the
  Unity Catalog table prefix `workspace.wb_lessons.lessons_copilot_traces` (tables `..._otel_spans`, `..._otel_logs`,
  `..._otel_metrics`, `..._otel_annotations`, `..._trace_metadata`, `..._trace_unified`). Notebook and laptop runs keep the
  first experiment.

## Layers

### 1. Acquisition (laptop)
Python scripts download from the World Bank APIs into `data/raw/` with paging, retries, polite delays,
an HTTP cache in `data/cache/` (not uploaded), and a manifest. Then `databricks fs cp` uploads `data/raw/` to the Volume.

**Why on the laptop:** Free Edition restricts outbound internet to a short list of trusted domains, and
the World Bank hosts aren't confirmed on it. Preflight tests this. If notebooks *can* reach the APIs,
the same code can later move into a scheduled Lakeflow Job.

### 2. Lakehouse (Unity Catalog, medallion)

| Layer | Table | What |
|---|---|---|
| bronze | `bronze_*` | Raw rows as loaded, plus `_ingested_at`, `_source_file` |
| silver | `silver_projects` | Typed amounts (USD millions), parsed dates, `country_iso2`, region, `global_practice`, instrument, PDO, status |
| silver | `silver_ratings` | One row per evaluated project; `outcome_score` 1 to 6 and `successful` (Moderately Satisfactory or better) |
| silver | `silver_lessons` | One row per lesson, with **its own** `evaluation_fy`, project ID, Global Practice, country |
| silver | `silver_documents` | Document metadata plus full text for the scoped subset |
| gold | `gold_project_profile` | ratings ⨝ projects ⨝ lesson counts ⨝ document availability; what the SQL tools and the map use |
| gold | `gold_knowledge_chunks` | All retrievable text: `chunk_id, project_id, source_type (lesson / icr / icrr / isr / restructuring / nco), section, text, outcome, outcome_score, successful, rating_evaluation_fy, global_practice, region, country_iso2, evaluation_fy, doc_url`. Change Data Feed on |
| gold | `gold_filter_values` | Allowed values for Global Practice, region, country, instrument |
| silver | `silver_isr_reports` | One row per ISR / restructuring paper / cancellation note in the history scope: `doc_id, project_id, doc_type, report_date, sequence_number, url, text` |
| silver | `silver_isr_observations` | One row per extracted rating: `project_id, doc_id, report_date, sequence_number, field, value_raw, value_norm, previous_value_in_report, source_page, method (ai_extract / llm / reference), confidence, valid` |
| silver | `silver_contracts` | Contract awards (DS00005), typed: `project_id, wb_contract_number, procurement_category, procurement_method, review_type, contract_signing_date, amount_usd, supplier, supplier_country_code, region, global_practice` |
| gold | `gold_procurement_profile` | Per project: contract count and value by category and method, share under prior review, first and last signing dates |
| gold | `gold_time_to_first_contract` | Per project approved on or after 2019-07-01: `days` and `event_type` (1 = first contract signed; 2 = closed or cancelled with no contract, a competing event; 0 = still active with no contract, censored), plus Global Practice, region, instrument, commitment size. `global_practice` is the IEG one when the project is rated, else the one implied by the dominant major sector, and `global_practice_source` (`ratings` / `dominant_sector`) says which (D41, Oct 31) |
| gold | `gold_change_events` | Deterministic changes between consecutive reports per project and field: `project_id, field, previous_value, current_value, previous_doc_id, current_doc_id, previous_date, current_date, change_type (up / down / appeared / disappeared)` |

**`evaluation_fy` on chunks:** lesson chunks use the lesson row's own evaluation FY; document chunks use
the document's date (as a fiscal year). Never the project's latest evaluation, because the backtest
filters on it.

**Why one chunk table, not one per source:** Free Edition gives one AI Search endpoint with one search
unit. One index with a `source_type` column and metadata filters keeps it simple and searches lessons
and report text together.

### 3. Retrieval (AI Search)
- Delta Sync index (TRIGGERED sync, since Free Edition allows one active pipeline per type) on
  `gold_knowledge_chunks`, with managed embeddings from `databricks-gte-large-en`.
- Hybrid search (keywords + embeddings): country names, sector terms and acronyms match better with keywords.
- Filters: `project_id IN (...)`, `source_type`, `successful`, `evaluation_fy < as_of_fy`.

**Chunking:** one lesson = one chunk. ICR/ICRR (and ISR, restructuring, cancellation-note) text is split by section headings (e.g. "Lessons", "Key
factors affecting implementation", "Risk to development outcome"), then by size (about 300 to 500
tokens, small overlap), never across sections. If a project's ICRR "Lessons" section duplicates the IEG
lessons rows, keep the lesson rows and drop the duplicate chunks.

### 4. Tools
UC SQL table functions (deterministic, testable, governed by Unity Catalog). All accept
`as_of_fy INT` and `exclude_project_id STRING` (both nullable), which the backtest uses to prevent leakage.
- `find_similar_projects(global_practice, region, country_iso2, instrument, max_rows, as_of_fy, exclude_project_id)`:
  evaluated projects in the same Global Practice, scored +3 same country, +2 same region, +1 same
  instrument, +1 evaluated within 8 years of `as_of_fy` (or of today). A **close match** has `match_score >= 3`.
- `rating_breakdown(global_practice, region, as_of_fy, exclude_project_id)`: counts by outcome (the base rate).
- `get_project(project_id)`: the profile row.

Python wrapper: `search_evidence(query, project_ids, successful=None, source_types=None, k=8, as_of_fy=None)`
calls AI Search, traced as a RETRIEVER span (so MLflow's groundedness judge can see the retrieved text).

### 4b. Implementation history (ISRs)
**Source hierarchy:** use structured data where it exists (IEG ratings, project metadata); use AI
extraction only for ISR ratings and explanations that exist nowhere else in structured form.

1. **Extract** a small schema from each ISR's text (`ai_extract` if enabled on Free Edition, otherwise
   an LLM call with a JSON schema), including the page each value came from.
2. **Normalize** to fixed enums (progress: HS, S, MS, MU, U, HU; risk: Low, Moderate, Substantial, High).
   Anything that doesn't map is stored with `valid = false`, never guessed.
3. **Validate:**
   - Field accuracy against hand-verified reference ISRs (`reference/isr_reference.json`).
   - Self-consistency: an ISR's "previous" value should equal the prior ISR's "current" value. Disagreements are flagged, not silently fixed.
4. **Detect changes** with deterministic code (`src/history/change_detector.py`): compare consecutive
   reports per project and field; record up/down/appeared/disappeared. No LLM is involved in deciding what changed.
5. **Explain** with retrieval: ISR narrative sections, the restructuring paper and the cancellation note
   are chunked into `gold_knowledge_chunks` (`source_type` = isr / restructuring / nco) so the agent can
   cite the reasons the reports give.

Tools:
- `find_related_projects(country_iso2, global_practice, as_of_fy)`: closed or cancelled projects in the same country and Global Practice (suggestions the user confirms).
- `get_project_history(project_id, as_of_date)`: the timeline and change events up to `as_of_date` only.

### 4c. Procurement lens (structured, descriptive)
- **Procurement precedents:** for the similar projects, how they procured (categories, methods, review types, contract sizes), from `gold_procurement_profile`.
- **Timeline benchmark:** time from board approval to first signed contract, by Global Practice and
  region, as a **cumulative incidence curve with competing risks** (Aalen-Johansen). Three outcomes are
  kept apart: first contract signed (the event), closed or cancelled with no contract (a competing
  event, since it prevents a contract), and still active with no contract (censored). Only projects
  approved since FY2020 are used (the data starts in FY2020, so older projects would be
  left-truncated). Reported as "X% had signed a first contract by 6 / 12 / 18 months, from N projects
  (k closed or cancelled with none, m still waiting)", never as a prediction for a specific project.
- **Not by procurement method:** method belongs to individual contracts, not whole projects, so method
  and category are shown only as a descriptive mix of the precedents' contracts.
- **Coverage check (preflight):** confirm whether the contracts data includes post-review and small
  contracts or only larger ones (look at `review_type` and amounts per project) and say so on screen.
- **As-of aware:** benchmarks use only contracts signed before `as_of_date`, and censor at that date.
- Not built (proposal only): predicting tender duration, amendments or re-bids, which needs notice-level data the public datasets don't link to contracts.

Tools:
- `procurement_profile(project_ids, as_of_date)`: precedent profile for a list of projects.
- `time_to_contract_benchmark(global_practice, region, as_of_date)`: cumulative incidence at 6/12/18 months plus the curve, n per outcome group (computed in Python with `lifelines.AalenJohansenFitter` on rows from `gold_time_to_first_contract`, with outcomes re-derived as of `as_of_date`).

### 5. Agent (LangGraph state graph with two bounded loops)

```mermaid
flowchart TD
  S{filters provided?} -->|no| A[understand<br/>LLM to JSON filters + in_scope]
  S -->|yes| C
  A -->|out of scope| X[respond: outside scope]
  A --> C[find_similar<br/>SQL tool]
  C -->|fewer than 5 close matches, not yet relaxed| C2[relax once:<br/>drop country, keep region + GP]
  C2 --> C
  C --> P[procurement<br/>precedent profile + timeline benchmark]
  P --> D[retrieve<br/>AI Search, balanced by outcome]
  D -->|fewer than 2 projects with evidence| I[respond: evidence thin,<br/>show what exists]
  D --> HI[history<br/>timeline + change events for related projects,<br/>plus passages explaining them; skipped if none]
  HI --> E[synthesize<br/>LLM to findings with citations]
  E --> F[verify<br/>deterministic citation checks]
  F -->|fails, first attempt| E
  F -->|passes| G[respond]
  F -->|fails on second attempt| H[respond with verified claims only<br/>+ note on what was dropped]
```

**Loops and stop conditions (same numbers everywhere):**
- Relax filters at most **once**.
- Synthesize runs at most **twice** (one retry with the list of bad citations).
- Thin evidence: fewer than 2 distinct projects with evidence overall stops early; if one side
  (successful or unsuccessful) has fewer than 2 projects, the answer skips the contrast and says why.
- Hard `recursion_limit` passed in the invoke config.

**State:** `description, filters, in_scope, relaxed, related_project_ids[], similar_projects[], base_rates, procurement,
evidence_chunks[], history[], draft, verification, attempts, as_of_fy, as_of_date, exclude_project_id, events[]`.

**Finding labels:** each finding has a `basis`: **observed** (comes straight from ratings data or a change
event), **documented** (stated in a cited report), or **interpretation** (the agent's synthesis across
sources; must say so). Verify checks that observed findings match the data exactly.

**Answer coverage:** `supported` (enough evidence on all parts), `incomplete` (some parts lack evidence),
`conflicting` (sources disagree; both shown), `unavailable` (a tool or source failed). `events` is declared with an
additive reducer (`Annotated[list, operator.add]`) and nodes return partial updates.

**Entry points:** `understand_only(description)` (for the UI's filter-editing step), `run(description,
filters=None, as_of_fy=None, exclude_project_id=None)`, and `stream(...)` (yields events, then the output).

**Output schema (what the UI renders):**
```json
{
  "in_scope": true,
  "filters": {"global_practice": "Water", "region": "South Asia", "country_iso2": "NP", "instrument": "IPF"},
  "relaxed": false,
  "similar_projects": [{"project_id": "P...", "name": "...", "country_iso2": "..", "outcome": "Satisfactory", "outcome_score": 5, "evaluation_fy": 2021}],
  "base_rates": {"n": 41, "share_successful": 0.68},
  "procurement": {"precedents": {"n_projects": 0, "by_category": {}, "by_method": {}}, "benchmark": {"share_contracted_by_months": {"6": null, "12": null, "18": null}, "n": 0, "n_competing": 0, "n_censored": 0}},
  "history": [{"project_id": "P...", "timeline": [{"report_date": "YYYY-MM-DD", "sequence_number": 1, "pdo_progress": "S", "implementation_progress": "MS", "overall_risk": "Substantial", "doc_id": "..."}],
               "change_events": [{"field": "implementation_progress", "previous_value": "S", "current_value": "MS", "current_date": "YYYY-MM-DD", "current_doc_id": "..."}]}],
  "findings": [
    {"type": "recurring_lesson | success_factor | predecessor_history | procurement | risk | design_question",
     "basis": "observed | documented | interpretation",
     "text": "...",
     "citations": ["chunk_id or change_event_id"]}
  ],
  "coverage": "supported | incomplete | conflicting | unavailable",
  "evidence": [{"chunk_id": "...", "project_id": "P...", "source_type": "icrr", "section": "Lessons", "text": "...", "url": "..."}],
  "thin_evidence": false,
  "verification": {"first_draft_passed": true, "dropped_findings": 0},
  "trace_id": "..."
}
```
(The numbers above are placeholders for the shape, not results.)

**Why a graph and not a free tool-calling loop:**
- The workflow has a known order (understand, find, retrieve, write, check), so fixed nodes make runs predictable and each node testable.
- Free Edition may only allow smaller open models (Llama, gpt-oss), which are less reliable at long free-form tool loops.
- Loops exist only where they add value, with explicit caps and stop conditions.

### 6. Model
Chosen in preflight from what actually responds on Free Edition (community reports say frontier-model
endpoints may be rate-limited to 0 there; Llama and gpt-oss reportedly work). Requirements: JSON output
and a long enough context window. Recorded in DECISIONS D12.

### 7. Observability and evaluation (MLflow 3)
- Every node is traced; `search_evidence` is a RETRIEVER span. Traces are tagged with model and prompt versions.
- Where traces live (D48): notebook and laptop runs log to `wb-lessons-experiment` (workspace storage). The deployed app
  cannot reach the workspace storage host its exporter uploads spans to, so its traces go to the second experiment
  `wb-lessons-app-traces`, backed by the Unity Catalog `lessons_copilot_traces_*` tables, once the app's service
  principal has CAN_EDIT on it; reading spans from those tables needs `MLFLOW_TRACING_SQL_WAREHOUSE_ID`.
- Evaluation (`mlflow.genai.evaluate`, notebook `06_eval`):
  - Deterministic: **first-draft** citation pass rate and the share of findings dropped by verify (the
    final answer always passes, because verify removes failing claims, so the final pass rate proves nothing).
  - Built-in judges (confirmed on Free Edition in preflight B8, MLflow 3.17.2: `Safety`, `RelevanceToQuery`, `RetrievalGroundedness`, `Correctness`, `Guidelines` all import and run when `model="databricks:/databricks-gpt-oss-120b"` is passed; the default judge model isn't available here): retrieval groundedness and relevance, plus a guidelines judge ("never states a rating not in the data").
  - Point-in-time data: every rating used in a backtest run must have been assigned before the simulated date. Chunks carry `rating_evaluation_fy`, and tools hide `outcome`/`successful` (set to unknown) when `rating_evaluation_fy >= as_of_fy`. The IEG ratings dataset keeps only the latest evaluation per project, so a project whose rating was revised after the simulated date drops out of the pool (conservative).
  - Backtest: 30 in-scope projects evaluated FY2023 or later; query = their PDO; `exclude_project_id` =
    the target and `as_of_fy` = the target's evaluation FY, passed into every tool (filtering at the
    source, not after). A judge scores whether the agent anticipated IEG's actual lessons (0 to 2); 10 cases hand-checked.
  - Ablation: baseline = plain search over all chunks (still with `as_of_fy` and `exclude_project_id`),
    no SQL similarity, no outcome balance, no verify. Same sets.
  - ISR extraction: field-level exact-match accuracy against the hand-verified reference ISRs, the
    self-consistency rate, and whether the change detector reproduces the reference change events.
  - Temporal check: a question with an as-of date before a known event (e.g. "as of April 2023") must not cite anything dated later.

### 8. App (one Databricks App)
- **Backend:** FastAPI. `POST /api/understand` (filters for editing), `POST /api/ask` (streams step events
  as SSE, then a final `result` event), `GET /api/health`. Headers `Cache-Control: no-cache`,
  `X-Accel-Buffering: no`, and a heartbeat comment every 15 seconds. Static files mounted **after** the API routes.
- **Frontend:** React + TypeScript + Vite, built into `src/app/static/` (committed or built before deploy;
  not gitignored, so the deploy picks it up). Streaming uses `fetch` + `ReadableStream` (EventSource only supports GET).
  - Description box, then editable filter chips (human in the loop).
  - Live step list from streamed events.
  - Findings with citation chips; evidence drawer with source text and a document link.
  - Similar projects table plus a world map (react-simple-maps + world-atlas TopoJSON, which keys countries by ISO numeric codes, so map ISO2 to numeric).
  - Procurement panel: precedent mix (categories, methods, review types) for similar projects and the cumulative-incidence curve with n per outcome group, clearly labeled "benchmark, not a prediction."
  - Predecessor history: a timeline of ISR ratings per related project (progress ratings and overall risk as step lines or labeled chips), change events marked, each linked to the source report page and the passage that explains it.
  - "How this answer was made": filters, relaxed or not, counts, base rate, verification result, coverage, model, prompt versions, trace link.
- **App source:** the app folder includes `src/agent` so the graph imports work.
- **Auth:** the app's service principal gets SELECT on gold tables, EXECUTE on the UC functions, query on the index, CAN QUERY on the model endpoint, CAN USE on the warehouse, and access to the experiment.
- **Free Edition:** 3 apps max; each auto-stops 24 hours after start/redeploy. Redeploy on demo morning.

**Agent Bricks (D13, closed):** the current Agent Bricks is a code-first CLI (Beta) that scaffolds
LangGraph agents and deploys them to Agent Runtime. Its `doctor` command only inspects local files, so
it can't prove Free Edition support, and it adds a second deploy target. Decision: run the graph inside
the FastAPI app. Mention Agent Bricks as the production path in the demo ("in a paid workspace I'd
deploy this graph with the Agent Bricks CLI to Agent Runtime").

### 9. Optional extras (only if ahead of schedule)
- AI/BI dashboard: portfolio map of outcome ratings by country and Global Practice (click-built, about 1 hour).
- Genie Agent over `gold_project_profile` for ad-hoc portfolio questions.

## Security and responsible-use notes
- Retrieved text is untrusted input: it goes inside delimited blocks and the prompt says to treat it as data.
- The agent is read-only: no writes, no external calls besides the model and AI Search.
- The UI states that this supports design work and doesn't rate projects or make decisions.
