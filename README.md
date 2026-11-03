# World Bank Lessons Copilot

A Databricks agent for the person designing a new World Bank project. Paste a draft project description and it finds
similar completed projects, contrasts what the Bank's Independent Evaluation Group (IEG) rated successful against what it did not, shows how a predecessor
project's implementation ratings moved over time and what its reports said, puts a contract-timing benchmark next to
it, and writes findings that cite every source. Built between October 30 and November 2, 2026 on Databricks Free Edition as a take-home for an AI
engineering role; everything here is public data.

![The Nepal digital run: steps, filters and the first findings](docs/screenshots/02_steps_and_findings.jpg)

A 30-frame recording of the Nepal run in the deployed app, from the preset to the "How this answer was made" panel:
[docs/screenshots/demo.gif](docs/screenshots/demo.gif) (5 MB).

## The problem

IEG found that Bank staff treat completion reports as compliance tools rather than learning tools, and that learning
from past projects depends on chance discoveries, which hurts small countries most
([IEG, Learning in World Bank Lending](https://ieg.worldbankgroup.org/evaluations/learning-world-bank-lending/overview)).
IEG also says consistent classification of knowledge is what AI needs to be useful
([recommendations](https://ieg.worldbankgroup.org/evaluations/learning-world-bank-lending/chapter-4-conclusions-and-recommendations)),
and that more than a third of operations have inadequate monitoring frameworks
([RAP 2024](https://ieg.worldbankgroup.org/evaluations/results-and-performance-world-bank-group-2024/overview)).
The demo case is real: Digital Nepal Acceleration (P176543) was approved in 2022, its ratings fell through 2023, and
it was cancelled with nothing disbursed; a reworked Nepal Digital Transformation project was approved in 2026. The
copilot answers the question a team leader would ask while designing the second: what did similar digital projects
learn, and what went wrong with the project this one replaces, as of the design period, with nothing later leaking in.

## What it does

1. **Understand.** The description becomes filters (Global Practice, region, country, instrument), a scope decision,
   and suggested predecessor projects. The user edits them before anything runs.
2. **Find similar projects** with a SQL function over IEG ratings and project metadata, with the outcome each
   project had *as of the chosen date*. Filters relax once (country dropped) when fewer than five close matches exist.
3. **Procurement lens.** How those projects procured (categories, methods, prior review, contract sizes) and a
   time-to-first-contract benchmark from a competing-risk estimator, labelled as a benchmark, not a prediction.
4. **Retrieve evidence** from an AI Search index of IEG lessons, completion reports and their reviews: a balanced
   search over the similar projects (successful and unsuccessful sides searched separately) plus an open search
   across all projects, tagged so the reader knows which is which.
5. **Predecessor history.** For each related project, the rating timeline from its Implementation Status and Results
   reports (ISRs) and the rating changes, detected by
   code, with the passages from the reports that explain them.
6. **Synthesize and verify.** Findings are typed (recurring lesson, success factor, predecessor history, procurement,
   risk, design question) and labelled by basis: observed, documented or interpretation. A deterministic verifier
   checks every citation id, every rating word, every quoted number and date against the data; one retry, then
   findings that still fail those checks are dropped and the answer says so. It does not check that a cited passage
   supports the prose: by one judge model about half of the passage-cited findings are fully supported, a measured
   limitation; a blind hand check by two readers of 8 of the judge's labels found the same overall share and agreed
   with it on half the individual labels (`eval/RESULTS.md`, "Citation support").
7. **Show the work.** Step stream, citation drawer with the passage and the document link, and a "How this answer
   was made" panel with filters, counts, verification and the trace id.

Not built: the map of similar projects from the original plan was cut (decision D40, cut-list item 3); the table and
its country column carry the same information.

## Architecture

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

**How a request flows.** The React form posts the description to `/api/understand`; the model proposes filters and
the user edits them. `/api/ask` then streams Server-Sent Events: the LangGraph graph runs in a worker thread inside
the FastAPI app, each node emits a step event, a heartbeat comment keeps the proxy connection open while the model
thinks, and one `result` event carries the full output. The graph is fixed-order with two bounded loops (relax the
filters once; synthesize at most twice), because the work has a known shape and open models on Free Edition are
less reliable in free-form tool loops. Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Evaluation (as measured, `eval/RESULTS.md`)

Run of November 1, 2026 on serverless; model and judge `databricks-gpt-oss-120b`. The baseline is an ablation: plain
hybrid search over all chunks, no SQL similarity, no outcome balance, no history, no verify, same synthesize prompt,
judged by the same verifier.

| set / system | n | errors | first-draft citation pass | findings dropped | scope acc. | filter acc. (all fields) | anticipation (0–2) | leakage violations | target leaked | thin evidence | mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| design/full | 20 | 0 | 60% | 3% | 90% | 65% | n/a | n/a | n/a | 0% | 19.41 |
| design/baseline | 20 | 0 | 84% | 0% | 85% | n/a | n/a | n/a | n/a | 0% | 10.88 |
| backtest/full | 30 | 0 | 57% | 2% | n/a | n/a | 0.73 | 0 | 0 | 0% | 28.38 |
| backtest/baseline | 30 | 0 | 86% | 0% | n/a | n/a | 0.60 | 0 | 0 | 0% | 13.05 |

Design set rerun on its own with nothing else calling the model endpoint (the two scope misses above were HTTP 429s
during the first pass, not scoping decisions):

| set / system | n | errors | first-draft citation pass | findings dropped | scope acc. | filter acc. (all fields) | mean s |
|---|---:|---:|---:|---:|---:|---:|---:|
| design/full (run 5) | 20 | 0 | 81% | 3% | 100% | 70% | 21.40 |
| design/baseline (run 5) | 20 | 0 | 84% | 0% | 85% | n/a | 13.79 |

- **Backtest:** 30 IEG-evaluated projects, run as of the fiscal year before their evaluation with the target project
  excluded at the source; an LLM judge scores how far the findings anticipate the lessons IEG actually wrote (0 to 2).
  Full agent 0.73 in run 4 (the table above) and 0.63 in run 6 (Nov 2, after the citation repair); baseline 0.60 in
  both; the second judge scores a tie. Per case in run 4: tie in 20, full agent higher in 7, baseline higher in 3. The first eval on October 31 had the baseline
  ahead (0.70 to 0.63); what changed is in decision D43, and both runs are kept because a 0.1 move on 30 cases
  judged by a model is suggestive, not proof.
- **A second judge disagrees with the ranking.** The same 60 sets of findings re-judged by `llama-3-3-70b` score
  the full agent and the baseline at 0.77 each (24 ties, 3 each way), with 77% exact agreement and a weighted kappa
  of 0.47 against the first judge. Read the anticipation number as "both systems anticipate about three quarters of
  a point out of two", not as a ranking, until the hand check is scored. What the agent adds (citations checked for
  existence, date, rating words and numbers,
  the as-of discipline, the predecessor history, the benchmark) is not what this judge measures.
- **Temporal check:** 5 cases of a predecessor's history as of a date before a known later event: 0 citations after
  the as-of date, 0 forbidden later-event terms.
- **Rerun of November 2 (run 6, after D46, the citation repair):** first-draft pass 63% (19 of 30) against 57%, but 14
  cases flipped either way and the untouched baseline fell from 86% to 60% the same day, so the day's model variance is
  larger than the change; anticipation 0.63 against the baseline's 0.60. The headline numbers above stay run 4's.
- **Citation support** (Nov 2, one judge model, not yet calibrated by a person): does a cited passage say what the
  finding says? Full agent, questions left out: 50% of passage-cited findings fully supported, 65% at least partly;
  the plain-search baseline 63% and 71%. The weak group is the success-factor findings, which attribute outcomes to
  causes the passages describe without the attribution. The verifier does not catch this; the fix is a prompt change
  after the hand check, not a hidden number. Details and caveats in `eval/RESULTS.md`. The prompt rule was tried
  (v1.2, causal wording only where the passage states the cause; two repeats each on frozen inputs, `eval/GROUNDING.md`):
  it halved unlabelled causal claims but moved support only within the judge's run-to-run noise and cost reliability,
  so v1.1 stays live.
- **ISR extraction** (`eval/ISR_RESULTS.md`, run of November 2): the deterministic parser matches the 13-record
  reference set on 65 of 65 values and 65 of 65 page numbers, the LLM on 65 of 65 values, and the two agree with each
  other on 205 of 205 values across 43 ISRs; 9 of 9 change events between consecutive reference reports are reproduced.
  Read that as agreement, not accuracy: the records were entered from the PDF pages by two agents (four on October 30,
  nine on November 2, each before reading the parser's output) and no person has confirmed them yet, and the parser's
  rating rule was tuned on the first four and its page rule on one of the nine. One self-consistency disagreement
  remains, on P158364, and it is the Bank's own reports disagreeing: the September 2022 ISR prints the previous
  political-and-governance risk as Substantial where the March 2022 ISR rated it High. Two earlier flags were one ISR
  filed twice in the document catalogue, now dropped. Decision D17 keeps the feature provisional until Abhiyan has
  confirmed the 13 records (`reference/VERIFY_CHECKLIST.md`).
- **Procurement:** the tool's benchmark counts match an independent SQL recomputation for all three cohorts checked.

Limitations of this eval, as written in the results file:

- The anticipation judge is an LLM. A 10-case hand check (`eval/hand_check.csv`) exists for measuring its agreement with a human; until it is scored, the judge is uncalibrated.
- The backtest ground truth is the IEG lesson text, which is often one paragraph per evaluation; partial anticipation is common and scored 1.
- Design-query expectations were written by the builder and are still to be reviewed by Abhiyan; they test scoping, not answer quality.
- The leakage check verifies that the tools' outputs respect the as-of and exclusion parameters the filters set (no similar project, passage or history row dated after the as-of date; the target project absent). It is a consistency check of the pipeline against its own parameters, not an independent audit of the data; the temporal check is deterministic term matching, without a judge.
- The headline design/full row of run 4 has 15 first-draft values, not 20: dq10 and dq12 failed on a rate limit and the three out-of-scope queries have no draft. Two more rows ended with 0 findings: dq20 (first draft failed, nothing survived) and dq04, which the verifier of that build counted as a pass with 0 findings because the model call itself had failed; that reporting bug was fixed after the run (DATA_NOTES, Nov 1). The clean design rerun (run 5) is the row to quote for scope and filters.
- Document text covers three Global Practices evaluated FY2015+; evidence outside that is lessons-only by construction.
- Procurement benchmarks use contracts signed since FY2020 only (left truncation handled by the approval cutoff, not by data).

## Key decisions ([docs/DECISIONS.md](docs/DECISIONS.md))

- **D6, D7: SQL first, then search, balanced by outcome.** Similar projects come from a deterministic similarity score over
  ratings metadata; evidence is then searched separately for successful and unsuccessful projects so one side cannot
  crowd out the other, and the contrast is only drawn when both sides have at least two projects.
- **D14, D20, D24: leakage control lives in the tools.** Every search and SQL call takes an as-of date and an excluded
  project id; a rating assigned in or after the as-of year is shown as unknown. The backtest is clean because the source is.
- **D18, D35: ISR ratings by a text parser, changes by code.** The LLM is a fallback for extraction, never the source
  of a change event, and every event carries the report, page and method.
- **D15, D19, D42: honest reporting.** First-draft pass rates, not final ones; every finding labelled observed,
  documented or interpretation; the verifier stays strict on numbers the model derived rather than copied.
- **D43: open search beside the balanced one.** After the first eval showed plain search anticipating IEG's lessons
  slightly better, the agent gained an open search for breadth, a copy-exact list of outcomes, and a verifier that
  reads rating words as claims about the nearest project id. The second eval measured the effect.

## How it relates to existing Bank tools

OpsChat (the SCCI program's assistant over the lessons in Implementation Completion Report (ICR) Reviews and Project
Performance Assessment Reports) is the closest overlap and is named first in the demo; IEG's Lessons Explorer,
Knowledge 360 on Databricks and the Development Impact Evaluation department's ImpactAI are the others. This copilot is a
complement: it takes a draft project description rather than a chat question, is rating-aware (it contrasts outcomes
instead of listing lessons), reconstructs a predecessor's implementation history with an as-of date, and ships with a
an as-of-consistent backtest and an extraction agreement check. It is built the way the Bank already builds on Databricks:
Unity Catalog tables, AI Search, SQL functions, a traced agent in a Databricks App. Sources for each tool are in
[docs/PROJECT_BRIEF.md](docs/PROJECT_BRIEF.md).

## How to run it

Prerequisites: Python 3.11, Node 20, the Databricks CLI authenticated to a workspace as profile `wb`
(`export DATABRICKS_CONFIG_PROFILE=wb`), one SQL warehouse, one AI Search endpoint named `wb-lessons`.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt requests pandas openpyxl pytest
```

(`requirements.txt` is the app's runtime list; the extra packages are the download scripts' and the tests'. The
repository root is the import root, so run everything from it.)

```bash
.venv/bin/python -m pytest -q
```

1. **Download** the public data on the laptop (polite paging, disk cache):
   `scripts/download_ratings.py`, `download_projects.py`, `download_contracts.py`, `download_documents.py`,
   `download_history.py`, then `scripts/manifest.py`. Upload with `scripts/upload.sh` to the Volume
   `workspace.wb_lessons.raw`.
2. **Sync the repo** to the workspace so notebooks can import `src/`:
   `databricks sync . /Workspace/Users/<you>/wb-lessons-copilot`.
3. **Run the notebooks** as one-time serverless jobs, in order, with the specs in `scripts/jobs/`:
   `databricks jobs submit --json @scripts/jobs/01_bronze_run.json`, then `02_silver_gold`, `03_index` (creates the
   index and exits; the first embedding sync of 43,418 chunks took about 12 hours on Free Edition), `03b_isr_history`,
   `04_tools`, `05_agent`, `06_eval`.
4. **Build and deploy the app:** `cd frontend && npm install && npm run build && cd ..`, sync again, then
   `databricks apps deploy wb-lessons-copilot --source-code-path /Workspace/Users/<you>/wb-lessons-copilot --mode SNAPSHOT`.
   The app's service principal needs the grants in `scripts/grant_app_sp.sh`. Free Edition stops the app 24 hours after
   each start.
5. **Develop the UI locally:** `cd frontend && npm run dev` with the FastAPI app running
   (`uvicorn src.app.main:app --reload`, `WB_AGENT_MODE=fake` for the stand-in agent, `real` with `DATABRICKS_HOST`
   and `DATABRICKS_TOKEN` set). `npm test` runs the component tests.

Names of tables, index, Volume and experiment are fixed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ("Naming").
Run-by-run numbers and every quirk met on the way are in [docs/DATA_NOTES.md](docs/DATA_NOTES.md).

## Screenshots and demo

Screenshots of the deployed app are in [docs/screenshots](docs/screenshots): the empty state, the brief with presets
and editable filters, the results column filling in while a run streams, the step stream and findings, the verify loop with the problems it found, the summary of counts and lead findings, the passages split successful beside unsuccessful, the similar-projects table, the predecessor timeline, the benchmark
curve, the "How this answer was made" panel, the evidence drawer and the phone layout. The three-minute demo flow is in [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

## What I would do next

- Extract status from ISRs of **active** projects too, so the history view can follow a project that is still running.
- Cover **all Global Practices** with completion-document text (the index holds three practices evaluated FY2015+ by
  design; the rest are lessons-only).
- A **Genie space** for portfolio questions ("how many Water projects in South Asia were rated below the line since
  2018") next to the design-time agent.
- A **Data360 tool** for country context (governance and capacity indicators) so the comparison can weigh country
  conditions, not only sector and region.
- Store app traces in **Unity Catalog** so the deployed app's traces keep their spans (the app cannot reach the
  workspace storage host that the default exporter uses).
- A human-scored set and a third judge model, so the anticipation number rests on more than two models' views; the second judge already showed the ranking between the two systems is not stable.

The technical proposal sent to the reviewer is the short, plain-language version in
[docs/TECHNICAL_PROPOSAL.md](docs/TECHNICAL_PROPOSAL.md) (exported as `TECHNICAL_PROPOSAL.pdf`). The full design across
the four modules of the reference brief, with what is built, prototyped and proposed marked as such, is in
[docs/TECHNICAL_PROPOSAL_FULL.md](docs/TECHNICAL_PROPOSAL_FULL.md).

## Data attribution and licences

- IEG project lessons and IEG project performance ratings: World Bank Independent Evaluation Group, Finances One
  dataset DS00053, CC BY 4.0.
- Projects and Operations metadata: World Bank Projects API, CC BY 4.0.
- Contract Awards in Investment Project Financing: Finances One DS00005, CC BY 4.0 (contracts signed since FY2020).
- Implementation Completion and Results Reports, ICR Reviews, Implementation Status and Results Reports, restructuring
  papers and the Note on Cancelled Operation: World Bank Documents and Reports, public under the Bank's Access to
  Information Policy. Every passage the app shows links to its source document.
- The IEG findings quoted above are from the reports linked in that section.

This is a personal, non-commercial project and is not affiliated with the World Bank Group.
