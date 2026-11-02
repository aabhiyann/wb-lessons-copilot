# Reference ISRs: confirmation checklist for Abhiyan (D17)

Thirteen ISR records in `reference/isr_reference.json`. Four were hand-entered by another research agent on Oct 30, nine by
an AI assistant on Nov 2 from the PDF page images, each without looking at the parser's output first. None is confirmed by you yet.
The gate (D17) closes when you have checked each record against the PDF and set `verified_by` on it.

## How to check one record (about two minutes)
1. Open the PDF (local path below, or the URL). Page 1 "Overall Ratings": the **Current** column gives PDO progress, IP and
   overall risk. Page 2 "Systematic Operations Risk-rating Tool": the **Current Rating** (or **Proposed Rating** in the
   Samoa template) row for Political and Governance and for Sector Strategies and Policies.
2. Compare with the five values and the two page numbers in the table. The date is the "Archived on" date in the PDF header.
3. If everything matches, set `"verified_by": "Abhiyan Sainju, <date>"` on the record. If not, correct the record and note it here.

## Things to look at while you are there
- **P176543 seq 2:** the PDF header says archived 24-Apr-2023; the WDS catalogue dates the document 2023-04-25. The record and
  the parser use the header date. Nothing to fix, just confirm the header reads 24.
- **P158364 seq 5 (2020-05-14):** WDS holds this ISR twice (doc ids 32035479 and 32038189). Two of the three self-consistency
  flags in `eval/ISR_RESULTS.md` came from comparing the duplicate with itself. The detector now drops duplicate filings.
- **P158364 seq 11 (2022-09-26):** the ISR prints Political and Governance risk **Previous = Substantial**, but seq 10
  (2022-03-28) rated it **High**. That is an inconsistency in the Bank's own reports; the check flags it and the app keeps
  both values. Confirm you see the same two values.

## Records

| # | Project | Seq | Date | Report | PDF (local) | Pages (ratings / risk) | PDO | IP | Overall risk | Political and governance | Sector strategies | Entered by | Verified by |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | P176543 | 1 | 2022-09-21 | ISR52926 | `data/raw/history/pdf/P176543__33904000.pdf` | 1 / 2 | Satisfactory | Satisfactory | Substantial | Substantial | Moderate | research agent (Oct 30) |  |
| 2 | P176543 | 2 | 2023-04-24 | ISR55701 | `data/raw/history/pdf/P176543__34049047.pdf` | 1 / 2 | Satisfactory | Moderately Satisfactory | Substantial | High | Moderate | research agent (Oct 30) |  |
| 3 | P176543 | 3 | 2023-08-28 | ISR57460 | `data/raw/history/pdf/P176543__34151610.pdf` | 1 / 2 | Unsatisfactory | Unsatisfactory | Substantial | High | Substantial | research agent (Oct 30) |  |
| 4 | P176543 | 4 | 2024-03-05 | ISR60040 | `data/raw/history/pdf/P176543__34275450.pdf` | 1 / 2 | Unsatisfactory | Unsatisfactory | Substantial | High | Substantial | research agent (Oct 30) |  |
| 5 | P181456 | 1 | 2025-02-20 | ISR03256 | `data/raw/history/pdf/P181456__34458272.pdf` | 1 / 2 | Satisfactory | Satisfactory | Substantial | Moderate | Moderate | ai_assistant (Nov 2, 2026) |  |
| 6 | P181456 | 2 | 2026-01-28 | ISR06370 | `data/raw/history/pdf/P181456__40083382.pdf` | 1 / 2 | Satisfactory | Moderately Satisfactory | Substantial | Moderate | Moderate | ai_assistant (Nov 2, 2026) |  |
| 7 | P181456 | 3 | 2026-10-06 | ISR09062 | `data/raw/history/pdf/P181456__40131575.pdf` | 1 / 2 | Satisfactory | Moderately Satisfactory | Substantial | Moderate | Moderate | ai_assistant (Nov 2, 2026) |  |
| 8 | P158364 | 4 | 2019-11-08 | ISR39041 | `data/raw/history/pdf/P158364__31540918.pdf` | 1 / 2 | Moderately Unsatisfactory | Moderately Unsatisfactory | Substantial | High | Moderate | ai_assistant (Nov 2, 2026) |  |
| 9 | P158364 | 5 | 2020-05-14 | ISR41516 | `data/raw/history/pdf/P158364__32035479.pdf` | 1 / 2 | Moderately Satisfactory | Moderately Unsatisfactory | Substantial | Substantial | Moderate | ai_assistant (Nov 2, 2026) |  |
| 10 | P158364 | 10 | 2022-03-28 | ISR50620 | `data/raw/history/pdf/P158364__33773471.pdf` | 1 / 2 | Moderately Satisfactory | Moderately Unsatisfactory | Substantial | High | Moderate | ai_assistant (Nov 2, 2026) |  |
| 11 | P158364 | 11 | 2022-09-26 | ISR50877 | `data/raw/history/pdf/P158364__33905617.pdf` | 1 / 2 | Moderately Satisfactory | Moderately Unsatisfactory | Substantial | Substantial | Moderate | ai_assistant (Nov 2, 2026) |  |
| 12 | P143036 | 4 | 2016-03-30 | ISR22932 | `data/raw/history/pdf/P143036__26147962.pdf` | 1 / 2 | Moderately Satisfactory | Moderately Satisfactory | Substantial | Substantial | Moderate | ai_assistant (Nov 2, 2026) |  |
| 13 | P143036 | 10 | 2018-06-25 | ISR33004 | `data/raw/history/pdf/P143036__30198975.pdf` | 1 / 2 | Moderately Satisfactory | Moderately Satisfactory | Substantial | Substantial | Moderate | ai_assistant (Nov 2, 2026) |  |

Source URLs are in the JSON (`source_url`). After checking, run `scripts/upload.sh` (copies `reference/` to the Volume) and
the 03b job so `eval/ISR_RESULTS.md` reports accuracy against a verified set, then close D17 in `docs/DECISIONS.md`.
