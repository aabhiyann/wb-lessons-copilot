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
US$0 total commitment next to 1,285 contracts); treat zero commitments as unknown in the tools.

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

## Phase 03b: implementation history (Oct 30)
`silver_isr_reports` 53 rows (43 ISRs, 9 restructuring papers, 1 cancellation note over P176543, P181456, P143036, P158364);
`silver_isr_observations` 450 rows (215 parser, 215 llm, 20 reference); `gold_change_events` 37 rows (21 worsened,
14 improved, 2 appeared). History chunks added to `gold_knowledge_chunks`: 151 (89 ISR, 54 restructuring, 8 NCO), table
total now **43,418**. Full accuracy and self-consistency numbers: `eval/ISR_RESULTS.md`. LLM extraction took 359 s for 43 ISRs (about 8 s each).
