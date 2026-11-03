# World Bank Lessons Copilot: technical proposal

*Evidence from past projects to inform new project design.*

Abhiyan Sainju, November 2026. Companion to the working demo (Databricks App `wb-lessons-copilot`); the code can be walked through in the demo. A longer, module-by-module version can be shared on request.

Sections 2 and 6 carry markers. **Built** means it runs today in the demo and has a measured number. **Prototype** means it runs with stated limits. **Proposed** means it is designed and not built. Every number comes from the project's evaluation files.

## 1. Summary

Lessons Copilot helps a team designing a new World Bank project learn from similar past projects. You describe the proposed project. It finds comparable completed projects, shows how IEG (the Bank's Independent Evaluation Group) rated them, contrasts what the successful and unsuccessful ones did, adds the predecessor project's implementation history and how long similar projects took to sign a first contract, and links every finding to its source. It runs on Databricks Free Edition using World Bank open data.

The problem: evidence on what works sits in three places that don't connect: project and contract records (what happened), supervision reports (how it went), and completion evaluations and IEG lessons (why). This project joins them and puts an agent in front of them.

**What is built**

- A lakehouse over 22,569 projects, 12,641 IEG ratings, 13,388 IEG lessons, 296,096 contract awards and 1,126 completion documents, with a hybrid search index of 43,418 section-aware chunks.
- An agent with fixed steps and two bounded loops: it widens the search at most once and rewrites a failing draft at most once.
- Code checks on every answer: citations must exist, nothing may be dated after the chosen as-of date, and rating words and numbers must match the data.
- A predecessor-history view built from ISR ratings, and a time-to-first-contract benchmark that correctly handles projects closed without a contract.
- A React app on Databricks Apps that streams each step, and an evaluation suite.

**What the evaluation shows**

- No leakage: 0 violations in 30 backtests run as of the year before each project's IEG evaluation.
- On anticipating IEG's actual lessons, the agent and a plain-search baseline are about level: one judge model favors the agent, a second scores them equal.
- The checks stop invented citations and wrong rating words from reaching the user.
- The main limitation: by one judge, about half of the agent's passage-cited findings are fully supported by the passage they cite, fewer than plain search (63%). A small blind human check of 8 findings agrees with that overall level, though not finding by finding. A prompt fix was tested and not shipped because it did not improve this.
- ISR rating extraction matches all 65 values on a 13-report reference set; 0 of those reports have been confirmed against the PDFs by a person.

**What is proposed next**

- Predictive models for tender duration, amendments and re-bids, once procurement notice data is ingested.
- Follow-up questions and a draft PAD section, only once passage support is reliable.
- A weekly refresh job and a pilot with one Global Practice.

## 2. How it works (Built)

**Data.** Four public sources: the Projects API, the Finances One datasets for IEG ratings and contract awards, the Documents and Reports API for completion reports (ICRs), IEG's reviews of them, supervision reports (ISRs), restructuring papers and cancellation notes, and IEG's lessons spreadsheet. All of it is World Bank open data under its terms; the tool is for non-commercial use.

**Lakehouse.** Three layers in Unity Catalog: bronze holds the files as downloaded, silver cleans and types them, gold joins them by project ID. Every date is typed, so any join can be made as of a date.

**Search index.** Completion reports are long (a median ICR is about 207,000 characters). The chunker cuts at section boundaries, keeps the sections a designer reads (key factors, risk, Bank performance, monitoring quality, lessons) and drops contents pages, data sheets and annexes. Each chunk carries project ID, document date, section, Global Practice, region, country and outcome: 43,418 chunks in one hybrid (keyword plus embedding) index.

**The agent.** Eight fixed steps, run in the same order every time.

```mermaid
%%{init: {'flowchart': {'nodeSpacing': 24, 'rankSpacing': 34, 'padding': 6, 'wrappingWidth': 340}, 'themeVariables': {'fontSize': '24px'}}}%%
flowchart LR
    U["1 Understand<br/>propose filters"] --> S["2 Find similar<br/>projects"]
    S --> S2["fewer than 5 close matches:<br/>relax once, drop the country"]
    S2 --> P
    S --> P["3 Procurement<br/>benchmark, precedents"]
    P --> R["4 Retrieve passages<br/>successful, unsuccessful, open"]
```

```mermaid
%%{init: {'flowchart': {'nodeSpacing': 24, 'rankSpacing': 34, 'padding': 6, 'wrappingWidth': 340}, 'themeVariables': {'fontSize': '24px'}}}%%
flowchart LR
    H["5 Predecessor history<br/>ISR ratings as of the date"] --> Y["6 Synthesize<br/>one model call"]
    Y --> V["7 Verify in code<br/>ids, dates, ratings, numbers"]
    V -- "problems, once" --> Y
    V --> A["8 Respond<br/>drop what still fails"]
```

The steps run in the numbered order, continuing on the second row. Both loops are bounded: fewer than five close matches relaxes the search once by dropping the country, and a draft that fails the checks gets the problems back once; findings that still fail are dropped and the answer says so.

**The checks.** Every finding cites a passage, an ISR change event or a procurement row that was actually given to the model. Nothing cited may be dated after the as-of date. Every rating word and number must exist in the data. Each finding is labelled observed (from the data), documented (a cited passage states it) or interpretation (the agent's reading). Retrieved text is treated as data, never as instructions.

**The app.** A React app on Databricks Apps streams each step, then shows a summary of counts, the findings with citations, successful projects beside unsuccessful ones, the predecessor's rating timeline, the contract benchmark and a "how this answer was made" panel. One button copies the answer as draft notes for the Project Appraisal Document (PAD), with a note on what the checks do and do not cover. Every run is recorded in MLflow; full step-by-step traces come from notebook runs.

## 3. Key design decisions

**A fixed graph with bounded loops, not free tool use.** The work has a known shape: find comparables, get evidence, write, check. Fixed steps make every run traceable and testable step by step. Trade-off: no unplanned routes, and a question outside the shape is refused.

**An as-of date to prevent leakage.** Every retrieval, SQL function and benchmark is filtered at the source by document date and evaluation year, and outcome ratings are masked when the evaluation postdates the as-of year. This makes the backtest honest: each project runs as of the year before its evaluation, so the agent cannot read the answer. Trade-off: less evidence per run, and the backtest checks the pipeline against its own parameters, not an independent audit of the data.

**Checks in code, not by a model.** Citation existence, dates, rating words and numbers are checked deterministically: exact, cheap, the same every time. Trade-off: code cannot tell whether a passage supports the prose, so that is measured separately with a judge model and a human check, and it is the weakest result.

**Competing risks in the contract benchmark.** A project closed without ever signing a contract is an outcome, not missing data. The benchmark uses cumulative incidence with closure as a competing event, so the share signed by 6, 12 and 18 months is not inflated. Trade-off: contracts start in FY2020, earlier approvals are excluded, and small groups are flagged.

**ISR ratings read by a parser, changes detected in code.** ISRs print rating rows in a fixed pattern, so a deterministic parser reads the five ratings and their pages, and a model fills gaps only. Changes between consecutive reports are computed, not written by a model. Trade-off: the parser reads the five rating fields only, never indicator tables, which is also why its accuracy can be measured.

**No general chatbot.** The Bank already has conversational tools over lessons and documents (OpsChat, Knowledge 360). This tool's difference is structured, outcome-aware, point-in-time comparison, and free-form questions would lean hardest on passage support, the weakest measured part. Trade-off: no follow-up questions today; they are proposed, not built.

## 4. What we measured

The backtest: 30 IEG-evaluated projects, each run as of the year before its evaluation with the target excluded. The baseline: plain hybrid search over the same index with the same prompt, without similarity scoring, outcome balance, history or checks.

| What | Agent | Baseline | Note |
|---|---|---|---|
| Leakage | 0 violations, 0 target leaks in 30 backtests; 0 citations after the as-of date in 5 temporal cases | same | A consistency check of the pipeline against its own as-of parameters |
| Anticipation of IEG's lessons (0 to 2) | 0.73, and 0.63 in a rerun after a citation repair | 0.60 in both | First judge model. A second judge scores both at 0.77 with 24 ties in 30. Read as a level both reach, not a ranking |
| First-draft pass of the checks | 57%, with 2% of findings dropped after the one retry | 86% | The baseline is never retried or pruned, so its failures stay in its answer |
| Citation support (passage backs the finding) | 50% fully, 65% at least partly | 63% and 71% | One judge model, questions left out. Blind human check of 8 findings by two readers: same half fully supported; the judge agrees with the readers on 4 of the 8 labels |
| ISR rating extraction | 65 of 65 values and 65 of 65 pages on 13 reports; parser and model agree on 205 of 205 values across 43 ISRs | n/a | The 13 reference records were entered by two AI assistants from the PDF pages; 0 of 13 confirmed by a person yet |
| Latency | 22 s to 1 min 25 s across the recorded live runs (October 31 to November 3); the long ones include a retry. 28 s mean on the backtest | 13 s mean | Model calls take 60 to 85% of a run; the SQL tools and searches 5 to 16 s; the checks are free. Out-of-scope requests refused in under 4 s |

## 5. Limitations

- **Passage support is the weakest result.** By one judge, half of the agent's passage-cited findings are fully backed by what they cite, below plain search. Success-factor findings tend to attribute an outcome to a cause the passage only describes. The human check backs the judge's overall share but agrees with its individual labels only half the time, so the judge cannot gate single findings. A prompt rule tried twice on frozen inputs halved unlabelled causal claims but moved support only within the judge's own noise, dropped one judge's anticipation score in one repeat and lost three cases to generator errors, so it was not shipped.
- **The judges are not calibrated against people.** The anticipation judge is the same model that writes the findings. A second judge agreed with it on 77% of judgements and scored the two systems level. A 10-case human check of the anticipation judge is not yet done. The backtest's ground truth is IEG's lesson text, often one paragraph per evaluation, so partial anticipation is common.
- **Data coverage is partial.** Document text covers three Global Practices evaluated from FY2015. Contracts start in FY2020. For projects IEG has not rated, the Global Practice comes from the dominant sector and agrees with IEG's label 67% of the time, less for agriculture. The projects download is missing 160 of the 22,729 ids the API lists (60 IEG-rated) because of a paging defect; some queries' comparables are incomplete, and the tables were not rebuilt before the demo.
- **The reference set for ISR extraction is not yet person-confirmed.** The 13 records were read from the PDF pages by two AI assistants, independently of the parser. Until a person confirms them, the 65 of 65 is agreement between automated readings, not accuracy.
- **Platform and verification limits.** Free Edition gives one small warehouse, one search endpoint and apps that stop after 24 hours; a paid workspace removes the throttles, not the design. The deployed app's traces are recorded without their spans, so full traces come from notebook runs. The checks are strict and still have a false-positive rate on number formats, visible in the first-draft pass rate.

## 6. What's next (Proposed)

**Predictive models for tender duration, amendments and re-bids.** Not built by choice: the public contract dataset records the award, not the tender, so there is no duration to predict yet. Needed first: procurement notices (dates, method, category, estimated value, bid deadline), award summaries with bids received, the public subset of amendments and re-bids, and governance indicators by country-year. Then a survival model for duration (open tenders censored, cancelled ones a competing event) and calibrated classifiers for amendment and re-bid, validated on a time-based split, shown as a range beside the precedent rows, never as a single risk score.

**Follow-up questions and a draft PAD section, once support is reliable.** Actions on a finding or a source: summarize a report's documented lessons, ask a question answered from that report only, copy a finding into design notes with its label. Follow-up questions limited to the evidence retrieved for that run and its as-of date, with citations, the same code checks, a passage-support check, and an explicit "the evidence does not say" when it does not. A draft PAD section written only from findings that passed the checks, each sentence tied to a finding and support-checked before it is shown. All of this waits for a support judge that agrees with readers on more than half of single findings.

**The fix for the 160 missing projects.** After every download, reconcile the ids against a sorted listing of the same endpoint, re-fetch the missing ones, and fail the job if the counts differ.

**A weekly refresh.** One scheduled job: pull what is new since the last run, rebuild the tables and append new chunks only, sync the index and run a smoke evaluation that fails the job if it regresses. The lessons spreadsheet stays a manual download.

**A pilot with one Global Practice.** Eight weeks: five team leaders in Water first, then fifteen users across three practices with feedback buttons live, then a read-out. Measured: research time with and without the tool, retrieval precision and recall, the share of citations a reviewer confirms, extraction accuracy on a person-verified set, and repeat use. Targets are proposals, not results.

## 7. Where each area is addressed, and its weakest point

| Area | Where addressed | Weakest point |
|---|---|---|
| System and knowledge architecture | Section 2: lakehouse layers, keys, section-aware chunking, provenance on every chunk | Tables and annexes are not parsed; a document-to-project link table is proposed, not built |
| Analytical and AI methodology | Section 2 agent and checks; section 3 benchmark with competing risks; section 4 results | Predictive tender models are designed, not built; one model family on Free Edition |
| Domain alignment and data utilization | Four World Bank sources used; procurement lifecycle covered at the planning stage today; missing-data handling stated | No procurement notices or governance indicators ingested yet |
| Operationalization and scalability | Section 6: evaluation gate, incremental index, weekly job, pilot with measures | Scheduled job and feedback loop are proposed, not running |
