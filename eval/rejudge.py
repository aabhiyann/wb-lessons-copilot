"""Re-judge the backtest findings of an existing results file with a second judge model (D42's next experiment).

The findings are exactly the ones the first judge saw (they are stored per case in the results file), so the two
judges are compared on identical inputs. Output: a JSON next to the results file with both scores per case, and a
printed summary: mean per system under each judge, exact and within-one agreement, Cohen's kappa (linear weights),
and the full-vs-baseline split under the second judge.

Run (laptop, profile wb):
  .venv/bin/python eval/rejudge.py data/logs/results_20261101T212926Z.json databricks-meta-llama-3-3-70b-instruct
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from pydantic import BaseModel

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from eval import scorers  # noqa: E402
from src.agent.llm import Llm  # noqa: E402


class Score(BaseModel):
    score: int
    reasoning: str


def weighted_kappa(a: list[int], b: list[int], k: int = 3) -> float | None:
    """Cohen's kappa with linear weights on a 0..k-1 scale."""
    n = len(a)
    if n == 0:
        return None
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[x][y] += 1
    ra = [sum(obs[i]) for i in range(k)]
    rb = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    po = sum(obs[i][j] * (1 - abs(i - j) / (k - 1)) for i in range(k) for j in range(k)) / n
    pe = sum(ra[i] * rb[j] * (1 - abs(i - j) / (k - 1)) for i in range(k) for j in range(k)) / (n * n)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def main() -> None:
    source = Path(sys.argv[1])
    judge_model = sys.argv[2]
    results = json.loads(source.read_text())
    targets = {json.loads(line)["id"]: json.loads(line)["target_lessons"] for line in (REPO / "eval" / "backtest.jsonl").read_text().splitlines() if line.strip()}
    judge = Llm(model=judge_model)
    rows_out = []
    started = time.monotonic()
    for row in results["sets"]["backtest"]["rows"]:
        out = {"id": row["id"], "global_practice": row["global_practice"]}
        for system in ("full", "baseline"):
            findings = row[system].get("findings") or []
            first = (row[system].get("anticipation") or {}).get("score")
            if not findings:
                second = {"score": 0, "reasoning": "no findings"}
            else:
                try:
                    parsed, _ = judge.json(Score, "You are a careful evaluator. Answer in json.",
                                           scorers.anticipation_prompt("\n\n".join(targets[row["id"]]), scorers.findings_text(row[system])))
                    second = {"score": max(0, min(2, parsed.score)), "reasoning": parsed.reasoning}
                except Exception as exc:  # noqa: BLE001
                    second = {"score": None, "reasoning": f"judge failed: {exc}"}
            out[system] = {"judge1": first, "judge2": second["score"], "judge2_reasoning": second["reasoning"][:400]}
        rows_out.append(out)
        print(f"{row['id']}: full {out['full']['judge1']}->{out['full']['judge2']} | baseline {out['baseline']['judge1']}->{out['baseline']['judge2']}", flush=True)

    summary = {}
    pairs = [(r[s]["judge1"], r[s]["judge2"]) for r in rows_out for s in ("full", "baseline") if r[s]["judge1"] is not None and r[s]["judge2"] is not None]
    a, b = [p[0] for p in pairs], [p[1] for p in pairs]
    summary["n_judgements"] = len(pairs)
    summary["exact_agreement"] = round(sum(x == y for x, y in pairs) / len(pairs), 3) if pairs else None
    summary["within_one"] = round(sum(abs(x - y) <= 1 for x, y in pairs) / len(pairs), 3) if pairs else None
    summary["weighted_kappa"] = weighted_kappa(a, b)
    for system in ("full", "baseline"):
        s1 = [r[system]["judge1"] for r in rows_out if r[system]["judge1"] is not None]
        s2 = [r[system]["judge2"] for r in rows_out if r[system]["judge2"] is not None]
        summary[f"{system}_mean_judge1"] = round(sum(s1) / len(s1), 3) if s1 else None
        summary[f"{system}_mean_judge2"] = round(sum(s2) / len(s2), 3) if s2 else None
    both = [(r["full"]["judge2"], r["baseline"]["judge2"]) for r in rows_out if r["full"]["judge2"] is not None and r["baseline"]["judge2"] is not None]
    summary["judge2_full_vs_baseline"] = {"tie": sum(f == b for f, b in both), "full_higher": sum(f > b for f, b in both), "baseline_higher": sum(f < b for f, b in both)}
    summary["judge2_dist_full"] = {str(v): sum(1 for r in rows_out if r["full"]["judge2"] == v) for v in (0, 1, 2)}
    summary["judge2_dist_baseline"] = {str(v): sum(1 for r in rows_out if r["baseline"]["judge2"] == v) for v in (0, 1, 2)}
    summary["seconds"] = round(time.monotonic() - started, 1)
    output = {"source": str(source), "judge1": results.get("model"), "judge2": judge_model, "summary": summary, "rows": rows_out}
    target = source.with_name(f"rejudge_{judge_model.replace('databricks-', '')}_{source.stem}.json")
    target.write_text(json.dumps(output, indent=1))
    print(json.dumps(summary, indent=1))
    print("wrote", target)


if __name__ == "__main__":
    main()
