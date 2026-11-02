# Demo script (three minutes)

Before you start: the app was redeployed this morning and opened once; no eval or notebook job is running (the model
endpoint's per-minute limit is shared); `eval/RESULTS.md` is open in a second tab; a notebook trace is open in a third
tab (the deployed app's traces have no spans, see DATA_NOTES); `docs/DECISIONS.md` is open in a fourth. Brave, desktop
width, dark or light as you prefer.

Timings are what the dry run should hit. Say the words in quotes; everything else is what to click.

## 0:00 to 0:20. The problem (20 s)

Screen: the empty form.

"Bank staff learn from past projects by chance. IEG said it: completion reports are read as compliance, not learning.
There are tools for this already, OpsChat over ICR Review lessons, IEG's Lessons Explorer, Knowledge 360. This one is
different in three ways: it starts from a draft project description, it is rating-aware, and it shows a predecessor's
history as of a date, so nothing later leaks in."

## 0:20 to 2:00. The live run (100 s)

1. Click the preset **Nepal digital transformation (follows P176543)**. (The description fills, the as-of date becomes
   2025-10-01.)
   "Nepal Digital Transformation, the 2026 project that replaced Digital Nepal Acceleration. I set the clock to late
   2025, the design period."
2. Click **Find lessons**. Wait for the filters (about 8 s).
   "Step one: the copilot proposes filters from the text, Digital and AI, South Asia, Nepal, investment financing, and
   it found the predecessor id in my description. I can change any of these. Everything it can pick comes from the
   data, so it cannot invent a sector."
3. Click **Run**. While the steps stream (about 60 s), read them out as they appear:
   - "Fewer than five close matches in Nepal, so it relaxes once: drops the country, keeps the practice and region."
   - "25 similar projects. 18 have contract data; the benchmark has five."
   - "Evidence: a balanced search, successful and unsuccessful sides separately, plus an open search across all
     projects."
   - "The predecessor: four status reports, five rating changes, six passages."
   - "Synthesize, then verify. If the first draft misquotes a rating or invents a number, it is sent back once."
4. When the result renders, scroll to **Predecessor history** (the table).
   "This is observed, not predicted: implementation progress went Satisfactory, Moderately Satisfactory,
   Unsatisfactory, over 2022 to 2024, and political risk went to High. The chips are the reports that explain it."
   Click one `nco` chip. Read the first line of the passage. "The Note on Cancelled Operation: no budget allocation,
   nothing implemented, cancelled in May 2024." Press Escape.
5. Scroll to **Time from approval to first signed contract**.
   "A benchmark, not a prediction: of five comparable recent projects, none had signed a contract by six months, 20%
   by twelve, 40% by eighteen. One closed with no contract at all, which a plain survival curve would hide; this one
   treats it as a competing event. Small sample, and it says so."
6. Scroll up to **Findings**.
   "Each finding has a basis label. Observed means straight from ratings or rows. Documented means a cited passage
   says it. Interpretation means the copilot's synthesis, and it has to say so. Every chip is a citation; the verifier
   checked every one against the data before you saw it."
   Point at the contrast banner if it shows: "Here it refused to contrast successful and unsuccessful projects because
   one side had fewer than two with documented outcomes. Refusing is a feature."

## 2:00 to 2:30. How the answer was made, and a trace (30 s)

7. Expand **How this answer was made**.
   "Filters used and the one relaxation, the as-of date, 25 similar, the evidence split three ways, verification:
   attempts, findings dropped, the prompt versions, and the trace id."
8. Switch to the trace tab (a notebook run of the same query).
   "Every node is a span: the three searches, the two model calls, the verify step with the exact problems it found.
   That is how the eval reads failures."

## 2:30 to 3:00. The numbers, one limitation (30 s)

9. Switch to `eval/RESULTS.md`.
   "Thirty held-out IEG evaluations, run as of the year before each evaluation with the target excluded at the source.
   Zero leakage. The judge says the agent anticipates IEG's own lessons at 0.73 on a 0 to 2 scale against 0.60 for
   plain search. The first eval had that the other way round; both runs are in the file, because thirty cases judged
   by a model is suggestive, not proof."
   "ISR extraction: parser and model agree on 205 of 205 fields across 43 reports, but the reference set is still to be
   confirmed by a human against the PDFs, so I report agreement, not accuracy. That is the honest limitation."

## 3:00 to 3:10. What is next (10 s)

"Next: active projects' status reports, all Global Practices, a Genie space for portfolio questions, and country
context from Data360. The full design is in the technical proposal."

## If asked to show a failure mode (optional, 30 s)

- Thin evidence: keep the Digital & AI filters, set the as-of date to 2008-06-30, Run. Zero comparables even after
  relaxing, the retrieve step says "thin", and the answer says so instead of inventing findings.
- Out of scope: type "Write me a poem about the monsoon in Kathmandu", Find lessons. The copilot refuses in one step.

## If the app is slow or down

- Compute stopped (24-hour rule): `databricks apps start wb-lessons-copilot --profile wb` takes about 90 seconds;
  talk through the problem and the architecture diagram in the README meanwhile.
- A 429 from the model endpoint: something else is calling it; the client retries after 20 and 40 seconds. Keep
  talking through the step list; if it fails twice, switch to the backup.
- Backup: the twelve screenshots in `docs/screenshots/` in numeric order tell the same story (01 form and steps,
  02 findings, 06 timeline, 07 benchmark and how-made, 11 the drawer). Walk them in the same words as above.

## Dry-run log

| date | who | time | notes |
|---|---|---|---|
| | | | |
