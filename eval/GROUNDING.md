# Grounding of causal claims: prompt v1.1 against v1.2 on frozen inputs

Source: `data/logs/frozen_states_run4.json` (30 run-4 backtest cases, pre-synthesize state replayed from the run-4 traces; 25 of 30 replayed prompts byte-identical to the trace, mean similarity 0.999). Generator `databricks-gpt-oss-120b`; anticipation judges `databricks-gpt-oss-120b`, `databricks-meta-llama-3-3-70b-instruct`; support judge `databricks-meta-llama-3-3-70b-instruct`. Versions: v1.1 = `1.1 (2026-11-01)`, v1.2 = `1.2 (2026-11-02, candidate: causal wording only where the passage states the cause)`. Wall time 3675.8 s on the laptop.

Retrieval, ranking and verify untouched: each draft is normalised and verified exactly as the live node does. Two repeats per version, interleaved per case in one session. **The support judge's level is backed by the Nov 2 hand check (two readers, 8 single-passage findings, both call half supported as the judge does); its per-finding labels agree with the readers on half, so the shares below read as a level, not as per-finding verdicts (`eval/RESULTS.md`, Citation support).**

| run | cases (errors) | first-draft pass | findings / case | interpretation share | causal wording share | causal, not interpretation | synthesis s | support: supported | supported or partial | supported, questions out | anticipation gpt-oss | anticipation llama |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| v1.1 rep 1 | 30 (0) | 67% (20) | 7.57 | 21% | 8% | 17 | 18.9 | 46% | 60% | 55% | 0.6 | 0.733 |
| v1.1 rep 2 | 30 (0) | 73% (22) | 7.83 | 22% | 8% | 17 | 16.8 | 42% | 54% | 50% | 0.667 | 0.733 |
| v1.2 rep 1 | 27 (3) | 74% (20) | 8.3 | 18% | 4% | 8 | 19.5 | 50% | 61% | 62% | 0.519 | 0.741 |
| v1.2 rep 2 | 30 (0) | 53% (16) | 7.53 | 21% | 6% | 11 | 17.5 | 44% | 52% | 52% | 0.7 | 0.8 |

Support by finding type (supported / partial / unsupported):

- v1.1 rep 1: design_question 16 / 8 / 29; recurring_lesson 28 / 8 / 9; risk 23 / 2 / 9; success_factor 7 / 4 / 16
- v1.1 rep 2: design_question 16 / 8 / 35; procurement 0 / 0 / 1; recurring_lesson 27 / 4 / 15; risk 25 / 6 / 7; success_factor 3 / 2 / 19
- v1.2 rep 1: design_question 12 / 5 / 34; recurring_lesson 33 / 5 / 9; risk 29 / 1 / 6; success_factor 6 / 7 / 14
- v1.2 rep 2: design_question 16 / 3 / 36; recurring_lesson 35 / 3 / 6; risk 17 / 1 / 16; success_factor 2 / 5 / 19

## Where the run-4 support failures are (Nov 2, `eval/support_failures.py`, existing files only)

With design questions and success factors left out, run 4 reads 57% fully supported for the full agent against 77% for
the baseline, so the success-factor type carries the gap. Findings citing two or more projects are supported 26% of the
time against 57% for one project (baseline 55% against 67%). Of the full agent's 104 partial or unsupported findings,
34 quote an outcome-facts rating or cite a structured row the judge never saw. The AI assistant's reading of the 104
(`eval/support_failure_taxonomy.csv`, `judge_disagreement` column left for Abhiyan): 36 are design questions whose
premise the passage states, 28 topic-matches with an unstated conclusion, 23 outcomes attributed to an activity, 12
true facts joined into a link no passage states, 5 the judge's blind spot, 0 claims that should have been questions.
The 35 attribution and combined-link cases are what the v1.2 rule aimed at; it halved the wording without moving the
judge. Full tables in `eval/RESULTS.md`.

## Ship rule (Abhiyan, Nov 2)

Deploy v1.2 only if support improves in both repeats, anticipation does not drop beyond the run-to-run spread, the interpretation share stays reasonable, and the hand check has been scored. _Verdict written by hand below after reading the table._

## Verdict (written by hand, Nov 2, 15:40 local)

**Not shipped. Prompt v1.1 stays live.** The rule is not met on three of its four parts, and the fourth (the hand
check) is still pending, so this is measured, not deployed.

- **Support does not improve beyond the run-to-run spread.** Supported share: v1.1 46% and 42%; v1.2 50% and 44%.
  Each v1.2 repeat beats the v1.1 repeat it ran beside by 2 to 4 points, but v1.2's second repeat (44%) sits inside
  v1.1's own range (42 to 46%), and on "supported or partial" the second repeat is the worst of the four (52%).
  Paired on the 27 cases all four runs completed: v1.1 47.5% / 42.2%, v1.2 49.7% / 44.0%. Same picture.
- **Anticipation drops beyond the spread for one judge.** gpt-oss: v1.1 0.60 and 0.67 (spread 0.07); v1.2 0.52 and
  0.70. The 0.52 is 8 points below v1.1's low repeat; on the 27 common cases it is 14 of 27 against 15 and 17. llama
  does not move (0.73, 0.73 against 0.74, 0.80).
- **Reliability got worse.** v1.2's first repeat lost 3 of 30 cases to generator errors (two empty responses, one
  invalid finding type, each after the retry); v1.1 lost none in 60 calls. Whether the two empty responses were
  length cut-offs (`finish_reason` "length") cannot be determined after the fact: the LLM wrapper keeps the message
  content and the token usage, not the finish reason, and a failed call records neither; the log for the two cases
  shows only that each took 25 to 41 s for two calls against 12 to 20 s for one normal call. With a reasoning model
  and `max_tokens` 3000, reasoning that consumed the budget would present exactly as an empty content string, so a
  cut-off is plausible and unproven. Recording `finish_reason` on every call is a one-line change in `src/agent/llm.py`
  that waits for the code freeze to lift. v1.2's second repeat passed verification on
  the first draft 16 of 30 times against 20 and 22 for v1.1 (its first repeat: 20 of 27).
- **The rule did what it was written to do.** Findings with causal wording that are not labelled interpretation
  fell from 17 and 17 (v1.1) to 8 and 11 (v1.2), and the causal-wording share from 8% to 4 to 6%, while the
  interpretation share stayed in range (21 to 22% against 18 to 21%): the model rephrased rather than relabelled.
  Findings per case and synthesis latency are unchanged (7.5 to 8.3 per case; 17 to 20 s).
- **Reading.** Fewer unlicensed causal claims did not turn into a measurable support gain by this judge, which
  reads whole findings and still finds the success-factor type mostly unsupported under both prompts (2 to 7
  supported of 25 to 27). The weak spot is what success-factor findings assert (a practice tied to a rating), not
  only how they word the tie. The judge's own noise is visible in the v1.1 repeats: the same prompt on the same
  inputs moved 4 points on supported share and 6 on supported-or-partial.

What would change the verdict: a hand check showing the judge systematically wrong on success factors (the Nov 2
hand check did not: on the three success-factor findings it covered, judge and readers agreed twice and differed by
one level once, in no fixed direction), or a v1.2 rerun with no generator errors and a gpt-oss
anticipation inside 0.60 to 0.67 in both repeats. Neither is planned before Thursday. Recorded in `docs/DECISIONS.md`
D47; the comparison file is `eval/results/grounding_20261102T203446Z.json`.
