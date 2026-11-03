# Demo script (three minutes)

Before you start: `scripts/demo_morning.sh` has run (app up, one warm run done); no eval or notebook job is running
(the model endpoint's per-minute limit is shared); `eval/RESULTS.md` is open in a second tab; a notebook trace is open
in a third (the deployed app's traces have no spans, see DATA_NOTES); `docs/DECISIONS.md` in a fourth. Brave, desktop
width. The left column stays pinned while you scroll the results, so the steps are always visible.

Say the words in quotes (about 430 words, 2:50 at a speaking pace, plus the run). Everything else is what to click.

## 0:00 to 0:20. The problem (20 s)

Screen: the empty state.

"Bank staff learn from past projects by chance. The Independent Evaluation Group said it: completion reports are read
as compliance, not learning. Tools exist, OpsChat over IEG lessons, the Lessons Explorer, Knowledge 360. This one
starts from a draft project description, is rating-aware, and shows a predecessor's history as of a date, so nothing
later leaks in."

## 0:20 to 2:00. The live run (100 s)

1. Click the preset **Nepal digital transformation (follows P176543)**. The description fills and the as-of date
   becomes 2025-10-01.
   "The new project, P511767: USD 50 million IDA plus 40 from ADB, data centre, GovCloud, cybersecurity, national ID;
   no connectivity. Its predecessor, Digital Nepal Acceleration: 140 million, broadband, cancelled in 2024. The as-of
   date simulates the design stage: October 2025, after the cancellation, before this project's approval in February
   2026, so the predecessor's whole history is visible and nothing about the new project is." (`docs/demo_facts.json`)
   "Nepal Digital Transformation, the 2026 project that replaced Digital Nepal Acceleration. The clock is set to late
   2025, the design period."
2. Click **Find lessons**. Wait for the filters (about 8 s).
   "Step one proposes filters from the text and found the predecessor id in it. Every value comes from the data, so
   it cannot invent a sector. I can change any of them."
3. Click **Run**. Read the steps as they appear (about 60 s):
   - "Fewer than five close matches in Nepal, so it relaxes once: drops the country, keeps practice and region."
   - "Twenty-five similar projects. A balanced search, successful and unsuccessful separately, plus an open search."
   - "The predecessor: four status reports, five rating changes, six passages."
   - "Synthesize, then verify. A misquoted rating or an invented citation sends the draft back once."
   - If the step list says "N of M findings cited evidence that did not match the data; rewriting with those problems
     listed", point at the problems under it: "This is the loop. The verifier is code, not a model: it found these,
     the model gets them back, and the second draft is checked the same way. Nothing with a bad citation id, a date
     after the as-of, a misquoted rating word or a number not in the data reaches the page. What it does not check is
     whether the passage supports the prose: by one judge model about half of the findings are fully supported. Two of
     us checked eight of its labels blind and got the same half, though we disagreed with it on which four."
     The clock beside "Steps" shows the cost of the loop; the How-made panel lists it attempt by attempt afterwards.
4. The result opens on the **Summary** (10 s). Read its first line as it stands: the counts of comparable projects,
   how many have passages on each side, how many findings passed the citation checks citing how many sources, the coverage,
   and the predecessor's reports and rating changes. "Every number in that paragraph is a count from this run; nothing
   in it is generated." Under it, the lead finding of each group with its chips.
5. **Successful beside unsuccessful** (10 s), directly under the summary: "The raw material of the contrast: the
   passages the balanced search found, successful projects on the left, unsuccessful on the right, each chip a source.
   Here one side has a single project, and the panel says so; the copilot only contrasts with two or more on each side."
6. **Findings** (15 s): "Each finding carries a basis: observed, straight from ratings or rows; documented, a cited
   passage states it; interpretation, the copilot's synthesis. Every chip is a citation the verifier checked exists, is
   dated on or before the as-of date, and quotes ratings and numbers that are in the data." Click one chip: the drawer
   names the document, links the project, gives the date and the link first, then the exact excerpt, and says which
   kind of finding cited it. Press Escape.
7. Open **Predecessor history** (the collapsed row says "P176543: 4 reports, 5 rating changes"; one click).
   "Observed, not predicted: implementation progress went Satisfactory, Moderately Satisfactory, Unsatisfactory over
   2022 to 2024, and political risk went to High." The changes are listed in words under the table; click one to open
   the report page. Then the chip **nco 2024-11-22 lessons**: "The Note on Cancelled Operation, in the Bank's own words:
   no budget allocation, nothing implemented, credit cancelled in May 2024." Press Escape.
8. Open **Procurement precedents** (the row says "18 of 25 with contract awards; 20% of 5 signed a first contract by
   12 months"). "A benchmark from five comparable projects, not a prediction: none signed by six months, 20% by twelve,
   40% by eighteen. One closed with no contract; a plain survival curve would hide that, this treats it as a competing
   event. Small sample, and it says so."

## 2:00 to 2:30. How the answer was made, and a trace (30 s)

9. Expand **How this answer was made**.
   "Filters, the one relaxation, the as-of date, the evidence split three ways, verification attempts and drops, the
   prompt versions, the trace id."
10. Switch to the notebook trace tab.
   "Every node is a span: three searches, the model calls, the verify step with the exact problems it found."

## 2:30 to 3:00. The numbers, two limitations (30 s)

11. Switch to `eval/RESULTS.md`.
   "Thirty IEG-evaluated projects, each run as of the year before its evaluation with the target excluded at the
   source; no citation after the as-of date in any run. A model judge scores how far the findings anticipate IEG's own
   lessons: 0.73 for the agent in run 4 and 0.63 in run 6, 0.60 for plain search in both. A second judge model
   scores both at 0.77. So the level is real; the ranking is not, and the file says so."
   "The predecessor timeline rests on a 13-report reference set read from the PDF pages, which I have not yet
   confirmed myself. I report agreement, not accuracy."

## 3:00 to 3:10. What is next (10 s)

"Next: status reports of active projects, all Global Practices, a Genie space for portfolio questions, country context
from Data360. The design is in the technical proposal."

## If asked to show a failure mode (optional, 30 s)

- Thin evidence: keep the Digital & AI, South Asia, Nepal, IPF filters, set the as-of date to 2008-06-30, Run. Zero
  comparables even after relaxing; the answer says so instead of inventing findings.
- Out of scope: type "Write me a poem about the monsoon in Kathmandu", Find lessons. Refused in one step.

## If the app is slow or down

- Compute stopped (24-hour rule): `scripts/demo_morning.sh` brings it back in two to four minutes; talk through the
  README's architecture diagram meanwhile.
- A 429 from the model endpoint: something else is calling it; the client retries after 20 and 40 seconds. Keep
  reading the step list; if it fails twice, switch to the backup.
- Backup: the screenshots in `docs/screenshots/` in numeric order tell the same story (01 brief and steps, 02
  findings, 05 similar projects, 06 timeline, 07 benchmark, 10 how-made, 11 the drawer), and `demo.gif` is a recording
  of a full run.

## Dry-run log

| date | who | time | notes |
|---|---|---|---|
| | | | |
