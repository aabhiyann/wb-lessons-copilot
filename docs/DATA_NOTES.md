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
_Filled from the `02_silver_gold` run (see below)._

### Sample: Water projects in South Asia (`gold_project_profile`)
_Filled from the run._
