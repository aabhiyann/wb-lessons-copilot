"""Render eval/RESULTS.md from a 06_eval results JSON (the file the notebook writes to the Volume, downloaded
with `databricks fs cp`). Numbers are copied as produced; the narrative sections are templates to fill by hand
where they say so (project rules: real numbers only).

Run:  .venv/bin/python eval/write_results.py data/logs/eval_results.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT = REPO_ROOT / "eval" / "RESULTS.md"


def fmt(value, pct=False) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value * 100:.0f}%" if pct else f"{value:.2f}"
    return str(value)


def render(report: dict) -> str:
    summary = report.get("summary", {})
    sets = report.get("sets", {})
    lines = ["# Evaluation results", "",
             f"Run `{report['run_at']}` on serverless (`notebooks/06_eval.py`); model `{report['model']}`; judge `databricks-gpt-oss-120b`.",
             f"Results file: `{report.get('results_path')}`. MLflow experiment: `/Users/<your-email>/wb-lessons-experiment`"
             + (f"; MLflow run id `{report['mlflow_runs']['summary']}`" if report.get("mlflow_runs", {}).get("summary") else "; no MLflow run was logged by this eval version, only traces")
             + " (trace ids per case are in the results file).", "",
             "## Full agent vs baseline", "",
             "Baseline (ablation): plain hybrid search over all chunks with the description as the query, same leakage parameters,",
             "no SQL similarity, no outcome balance, no history, no verify, same synthesize prompt.", "",
             "| set / system | n | errors | first-draft citation pass | findings dropped | scope acc. | filter acc. (all fields) | anticipation (0–2) | leakage violations | target leaked | thin evidence | mean s |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key, s in summary.items():
        if key.startswith("temporal"):
            continue
        lines.append(f"| {key} | {s['n']} | {s['errors']} | {fmt(s.get('first_draft_citation_pass'), True)} | {fmt(s.get('dropped_findings_share'), True)} | "
                     f"{fmt(s.get('scope_accuracy'), True)} | {fmt(s.get('filter_accuracy_all'), True)} | {fmt(s.get('anticipation_mean'))} | "
                     f"{fmt(s.get('leakage_violations_total'))} | {fmt(s.get('target_leaked'))} | {fmt(s.get('thin_evidence_share'), True)} | {fmt(s.get('mean_seconds'))} |")
    for key, s in summary.items():
        if key.startswith("backtest") and s.get("anticipation_dist"):
            lines.append(f"\nAnticipation score distribution ({key}): {s['anticipation_dist']}")
    if "temporal/full" in summary:
        t = summary["temporal/full"]
        lines += ["", "## Temporal check (history as of a date before a known later event)", "",
                  f"{t['n']} cases; citations dated after the as-of date: **{t['cited_after_as_of_total']}**; cases whose findings mention a forbidden later-event term: **{t['cases_with_forbidden_mentions']}**; errors: {t['errors']}.", ""]
        for r in sets.get("temporal", {}).get("rows", []):
            lines.append(f"- {r.get('id')} (as of {r.get('as_of_date')}; {r.get('note')}): latest history date returned {r.get('history_latest')}, "
                         f"cited after as-of {r.get('cited_after_as_of')}, forbidden mentions {r.get('forbidden_mentions')}, coverage {r.get('coverage')}" + (f", error {r['error']}" if r.get("error") else ""))
    if report.get("procurement_checks"):
        lines += ["", "## Procurement checks (3c)", ""]
        for c in report["procurement_checks"]:
            if "as_of_2021_check" in c:
                lines.append(f"- As-of 2021-01-01 re-derivation: {c['as_of_2021_check']}")
            else:
                lines.append(f"- {c['global_practice']} / {c['region'] or 'all regions'}: tool counts match SQL = **{c['counts_match']}**; SQL by event {c['sql_counts_by_event']}; "
                             f"naive share signed within 365 days {c['naive_share_signed_within_365d']}; rows approved before FY2020 in the table: {c['rows_approved_before_fy2020']} (must be 0)")
    lines += ["", "## ISR extraction (phase 03b)", "", "See `eval/ISR_RESULTS.md`.", "",
              "## Judge vs human agreement", "", "_Fill after Abhiyan scores `eval/hand_check.csv` (10 backtest cases)._", "",
              "## Examples (good, bad, thin evidence)", "", "_Pick from the results file; include trace ids._", "",
              "## Error analysis (5 worst backtest cases)", ""]
    backtest_rows = sorted([r for r in sets.get("backtest", {}).get("rows", []) if isinstance(r.get("full"), dict)],
                           key=lambda r: ((r["full"].get("anticipation") or {}).get("score") or 0, -(r["full"].get("n_findings") or 0)))[:5]
    for r in backtest_rows:
        a = r["full"].get("anticipation") or {}
        lines.append(f"- {r['id']} ({r['global_practice']}, {r['outcome']}, as of FY{r['as_of_fy']}): anticipation {a.get('score')}, coverage {r['full'].get('coverage')}, "
                     f"thin={r['full'].get('thin')}, relaxed={r['full'].get('relaxed')}, findings {r['full'].get('n_findings')}. Judge: {str(a.get('reasoning', ''))[:220]} _Label the failure: wrong filters / retrieval miss / generation error / thin evidence._")
    lines += ["", "## Limitations of this eval", "",
              "- The anticipation judge is an LLM. A 10-case hand check (`eval/hand_check.csv`) exists for measuring its agreement with a human; until it is scored, the judge is uncalibrated.",
              "- The backtest ground truth is the IEG lesson text, which is often one paragraph per evaluation; partial anticipation is common and scored 1.",
              "- Design-query expectations were written by the builder and are still to be reviewed by Abhiyan; they test scoping, not answer quality.",
              "- Document text covers three Global Practices evaluated FY2015+; evidence outside that is lessons-only by construction.",
              "- Procurement benchmarks use contracts signed since FY2020 only (left truncation handled by the approval cutoff, not by data)."]
    return "\n".join(lines) + "\n"


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "data" / "logs" / "eval_results.json"
    report = json.loads(source.read_text())
    if "notebook_output" in report:
        report = json.loads(report["notebook_output"]["result"])
    # the Volume file is written before the notebook records its own path, so name the file we were given
    report.setdefault("results_path", f"/Volumes/workspace/wb_lessons/raw/eval/{source.name}" if source.name.startswith("results_") else str(source))
    OUT.write_text(render(report), encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
