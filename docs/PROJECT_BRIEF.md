# Project brief: World Bank Lessons Copilot

## One line
A Databricks agent that helps a World Bank team leader design a new project. It finds similar
completed projects and contrasts what the successful ones did differently (IEG lessons and ratings),
it reconstructs what went wrong in the predecessor or related projects from their implementation
reports (ISRs), and it shows how similar projects procured and how long contracting took. Every claim
is cited.

## The user
A **Task Team Leader (TTL)** writing a Concept Note or Project Appraisal Document (PAD) for a new
operation. They know their country and sector but don't have time to read dozens of old completion
reports or a predecessor project's full reporting history.

## The problem (with evidence)
_Quotes and figures below come from research; check the wording on the linked pages before putting them on a slide._
- IEG found staff treat Implementation Completion Reports (ICRs) as "compliance tools rather than
  learning tools," and that learning from past projects depends on "chance discoveries," which hurts
  small countries most. Only 2% of references in PADs cite core advisory work.
  Source: [IEG, Learning in World Bank Lending](https://ieg.worldbankgroup.org/evaluations/learning-world-bank-lending/overview)
- IEG says consistent classification of knowledge is what AI needs to be useful.
  Source: [IEG recommendations](https://ieg.worldbankgroup.org/evaluations/learning-world-bank-lending/chapter-4-conclusions-and-recommendations)
- Results frameworks are weak: more than a third of operations have inadequate M&E.
  Source: [IEG RAP 2024](https://ieg.worldbankgroup.org/evaluations/results-and-performance-world-bank-group-2024/overview)

## The demo case (real)
- **Digital Nepal Acceleration (P176543)** was approved in June 2022 (IDA, $140M). Its ISRs show ratings
  falling over 2023, and it was cancelled. Kathmandu Post, citing the Bank's "Note on Cancelled
  Operation," reports that "not a single rupee had been spent" 18 months after approval, the project
  was left out of the FY2023/24 budget, and there was a loan-vs-grant dispute.
  Source: [Kathmandu Post, May 2026](https://kathmandupost.com/money/2026/05/21/digital-transformation-projects-trapped-in-a-cycle-of-loans-delays-and-structural-uncertainty)
- **Nepal Digital Transformation (P511767)** was approved February 9, 2026: $50M IDA, with $40M from ADB.
  It's described as a reworked version of the earlier project, without the connectivity component.
  Source: [World Bank press release](https://www.worldbank.org/en/news/press-release/2026/02/09/nepal-world-bank-approves-50-million-digital-transformation-project)
- **Demo question:** "We're designing Nepal Digital Transformation. What did similar digital projects
  learn, and what went wrong with the project it replaces?" Set the as-of date to the design period
  (2025) so nothing after that leaks in.

## What already exists (and how this is different)
- **OpsChat (SCCI program):** an AI virtual assistant that answers from lessons learned in public ICR Reviews and PPARs, aimed at project implementation units and client government staff. Source: [SCCI About](https://www.worldbank.org/en/scci/about). This is the closest overlap; name it first in the demo.
- **IEG Lessons Explorer:** piloted in FY25. Source: [IEG FY27 work program](https://ieg.worldbankgroup.org/sites/default/files/Data/reports/FY27-IEG_Work_Program_Budget.pdf)
- **Knowledge 360 / Data 360 on Databricks:** a general Genie + document-search assistant with an intent router over project documents. Source: [Databricks blog, May 2026](https://databricks.com/blog/how-world-bank-group-uses-databricks-eradicate-poverty-through-shared-knowledge)
- **ImpactAI (DIME):** external impact-evaluation evidence, not internal project lessons.

**How this is different:**
1. **Design time, for a TTL:** the input is a draft project description, not a chat question.
2. **Rating-aware:** it contrasts successful vs unsuccessful similar projects instead of listing lessons.
3. **Implementation history over time:** for predecessor or related projects, it shows how ISR ratings
   changed, when, and the reasons the reports gave, with an as-of date so later documents can't leak in.
4. **Evaluated:** a leakage-free backtest for lessons, and an extraction accuracy check for ISR ratings
   against hand-verified reports.
5. **Built the way the Bank already builds:** Unity Catalog, AI Search, SQL tools, an agent with tracing.

## What it does (demo flow)
1. The TTL pastes a short project description and, optionally, a predecessor/related project ID. The
   agent proposes filters (Global Practice, region, country, instrument) and suggests related projects
   (closed or cancelled projects in the same country and sector). The user edits them. Out-of-scope requests get a clear answer.
2. It finds similar closed, IEG-rated projects with SQL and shows their outcome ratings on a map and table.
3. It retrieves lessons and completion-report evidence, balanced between successful and unsuccessful projects.
   It also shows how those similar projects procured (categories, methods, review types, contract sizes) and a
   a time-to-first-contract benchmark (share of similar projects that had signed a first contract by 6, 12 and 18 months, from N projects), labeled as a benchmark, not a prediction.
4. For the related project, it loads the ISR rating timeline and change events (deterministic), and
   retrieves the report passages that explain them.
5. It writes: recurring lessons, what successful projects did differently, the predecessor's history,
   risks to design for, and questions for the PAD. Each finding is labeled **observed** (from ratings
   data), **documented** (stated in a cited report) or **interpretation** (the agent's synthesis).
6. It verifies citations and reports coverage honestly (supported, incomplete, conflicting, unavailable).
7. A "How this answer was made" panel shows the steps, filters, counts, checks and the trace.

## Data (all public)
- IEG project lessons dataset and IEG project performance ratings
- Projects API (metadata for all projects, including cancelled ones)
- Contract Awards in Investment Project Financing (since FY2020)
- Documents & Reports API: ICR / ICR Review text (scoped), ISRs and cancellation notes for a small set of projects
Details: [DATA_SOURCES.md](DATA_SOURCES.md)

## Stack
Databricks Free Edition: Unity Catalog, AI Search, Foundation Model APIs, AI Functions (`ai_extract` /
`ai_query`, if enabled), UC SQL functions as tools, LangGraph agent with MLflow 3 tracing and evaluation,
React + TypeScript on Databricks Apps. Details: [ARCHITECTURE.md](ARCHITECTURE.md)

## Success criteria (checkable)
- Final answers cite only retrieved sources (guaranteed by verify). Reported: first-draft citation pass rate and share of findings dropped.
- Lessons backtest on 30 held-out projects, with a baseline for comparison, reported honestly.
- ISR extraction: field-level accuracy on hand-verified ISRs (target: the 6 reference reports plus at
  least 6 more checked by hand), plus a self-consistency rate (each ISR's "previous rating" should equal
  the prior ISR's "current rating"). Reported as measured.
- Procurement benchmark numbers recomputed independently in SQL match what the app shows; competing risks, censoring and the FY2020 cutoff are applied.
- End-to-end answer in under about 60 seconds on Free Edition.
- Demo app running on Databricks Apps on demo day (redeploy that morning; apps auto-stop after 24 hours).

## Alignment with the Z2one reference brief
The Z2one contact shared a sample brief for a procurement intelligence platform ([REFERENCE_BRIEF_PROCUREMENT.md](REFERENCE_BRIEF_PROCUREMENT.md)).
We build a working slice of it (grounded retrieval, conflict handling between ISRs and completion
reports, procurement precedents and benchmarks, temporal leakage control) and cover all four of its
modules in a written technical proposal that marks each part Built / Prototype / Proposed
(`docs/TECHNICAL_PROPOSAL.md`, phase 08b).

## Out of scope
Rating or scoring projects, predicting failure, making funding decisions, non-public data, writing back
to any system. Rating changes are shown as observed facts, not risk predictions.

## Timeline
Demo-ready by Thursday, November 5, 2026. See [PLAN.md](PLAN.md).
