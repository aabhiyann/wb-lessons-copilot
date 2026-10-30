"""Export 10 backtest cases to eval/hand_check.csv for Abhiyan to score by hand (phase 06 step 5).

Columns: case id, project, target lessons, the agent's findings, the judge's score and reasoning, and two
empty columns (`human_score`, `human_note`) to fill in. Agreement with the judge is computed by
`eval/write_results.py` once the file has human scores.

Run:  .venv/bin/python eval/export_hand_check.py data/logs/eval_results.json
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT = REPO_ROOT / "eval" / "hand_check.csv"


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "data" / "logs" / "eval_results.json"
    report = json.loads(source.read_text())
    if "notebook_output" in report:
        report = json.loads(report["notebook_output"]["result"])
    targets = {c["id"]: c for c in (json.loads(l) for l in (REPO_ROOT / "eval" / "backtest.jsonl").read_text().splitlines() if l.strip())}
    rows = [r for r in report["sets"]["backtest"]["rows"] if isinstance(r.get("full"), dict) and r["full"].get("findings")]
    # every third case keeps the spread of GPs and outcomes
    chosen = rows[::max(1, len(rows) // 10)][:10]
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case_id", "project_id", "global_practice", "outcome", "as_of_fy", "target_lessons", "agent_findings",
                         "judge_score", "judge_reasoning", "human_score", "human_note"])
        for r in chosen:
            a = r["full"].get("anticipation") or {}
            writer.writerow([r["id"], r["project_id"], r["global_practice"], r["outcome"], r["as_of_fy"],
                             "\n\n".join(targets[r["id"]]["target_lessons"]),
                             "\n\n".join(f"[{f['type']}/{f['basis']}] {f['text']}" for f in r["full"]["findings"]),
                             a.get("score"), a.get("reasoning"), "", ""])
    print(f"wrote {OUT.relative_to(REPO_ROOT)} with {len(chosen)} cases")


if __name__ == "__main__":
    main()
