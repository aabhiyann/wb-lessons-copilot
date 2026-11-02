"""Controlled comparison of two synthesize prompts on frozen inputs (step 3c of Abhiyan's Nov 2 brief).

Same 30 frozen pre-synthesize states (eval/freeze_inputs.py), two templates, two repeats each, interleaved per case
in one session so drift hits both equally. Retrieval, ranking and verify are untouched: the draft from each call is
normalised and verified exactly as the live node does it. Per run and version: first-draft verification pass,
findings per case, share labelled interpretation, synthesis latency, anticipation by two judges, citation support by
the same judge as eval/support_check.py.

    .venv/bin/python eval/grounding_compare.py data/logs/frozen_states_run4.json [limit]

Writes data/logs/grounding_<stamp>.json and prints the summary table (rendered by eval/write_grounding.py).
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

from pydantic import BaseModel

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from eval import scorers  # noqa: E402
from eval.support_check import SYSTEM as SUPPORT_SYSTEM, Support, fetch_passages, judge_prompt, split_citations  # noqa: E402
from src.agent import nodes  # noqa: E402
from src.agent.graph import default_toolbox  # noqa: E402
from src.agent.llm import Llm, load_prompt  # noqa: E402
from src.agent.schemas import Draft  # noqa: E402

VERSIONS = {"v1.1": "synthesize", "v1.2": "synthesize_v1_2"}
REPEATS = (1, 2)
JUDGES = {"gpt-oss-120b": "databricks-gpt-oss-120b", "llama-3-3-70b": "databricks-meta-llama-3-3-70b-instruct"}
SUPPORT_JUDGE = "databricks-meta-llama-3-3-70b-instruct"
CAUSAL = re.compile(r"\b(because|led to|leads to|drove|driven by|key factor|key driver|contributed to|resulted in|enabled|caused|due to)\b", re.I)


class Score(BaseModel):
    score: int
    reasoning: str


def thaw(state: dict) -> dict:
    """The frozen state back into what the nodes expect (dates were written as strings)."""
    out = dict(state)
    if isinstance(out.get("as_of_date"), str):
        out["as_of_date"] = date.fromisoformat(out["as_of_date"])
    return out


def draft_stats(findings: list[dict]) -> dict:
    n = len(findings)
    interpretation = sum(1 for f in findings if f.get("basis") == "interpretation")
    causal = sum(1 for f in findings if CAUSAL.search(f.get("text", "")))
    causal_documented = sum(1 for f in findings if CAUSAL.search(f.get("text", "")) and f.get("basis") != "interpretation")
    return {"n_findings": n, "interpretation": interpretation, "interpretation_share": round(interpretation / n, 3) if n else None,
            "causal_wording": causal, "causal_wording_not_interpretation": causal_documented}


def summarize(runs: list[dict]) -> dict:
    """Per (version, repeat): means over cases. Shares are over judged findings; anticipation is the mean score."""
    out: dict = {}
    for key in sorted({(r["version"], r["repeat"]) for r in runs}):
        mine = [r for r in runs if (r["version"], r["repeat"]) == key and not r.get("error")]
        errors = sum(1 for r in runs if (r["version"], r["repeat"]) == key and r.get("error"))
        findings = [f for r in mine for f in r["findings"]]
        judged = [f for f in findings if f.get("support") in ("supported", "partial", "unsupported")]
        judged_nq = [f for f in judged if f.get("type") != "design_question"]
        entry = {
            "cases": len(mine), "errors": errors,
            "first_draft_pass": round(sum(1 for r in mine if r["verification"]["passed"]) / len(mine), 3) if mine else None,
            "first_draft_pass_n": sum(1 for r in mine if r["verification"]["passed"]),
            "findings_per_case": round(len(findings) / len(mine), 2) if mine else None,
            "interpretation_share": round(sum(1 for f in findings if f.get("basis") == "interpretation") / len(findings), 3) if findings else None,
            "causal_wording_share": round(sum(1 for f in findings if CAUSAL.search(f.get("text", ""))) / len(findings), 3) if findings else None,
            "causal_not_interpretation": sum(1 for f in findings if CAUSAL.search(f.get("text", "")) and f.get("basis") != "interpretation"),
            "synthesis_seconds_mean": round(sum(r["seconds"] for r in mine) / len(mine), 1) if mine else None,
            "support_judged": len(judged),
            "support_supported_share": round(sum(1 for f in judged if f["support"] == "supported") / len(judged), 3) if judged else None,
            "support_or_partial_share": round(sum(1 for f in judged if f["support"] in ("supported", "partial")) / len(judged), 3) if judged else None,
            "support_supported_share_no_questions": round(sum(1 for f in judged_nq if f["support"] == "supported") / len(judged_nq), 3) if judged_nq else None,
            "support_or_partial_share_no_questions": round(sum(1 for f in judged_nq if f["support"] in ("supported", "partial")) / len(judged_nq), 3) if judged_nq else None,
            "support_by_type": {t: dict(Counter(f["support"] for f in judged if f.get("type") == t)) for t in sorted({f.get("type") for f in judged})},
        }
        for judge in JUDGES:
            scores = [r["anticipation"][judge]["score"] for r in mine if r.get("anticipation", {}).get(judge, {}).get("score") is not None]
            entry[f"anticipation_{judge}"] = round(sum(scores) / len(scores), 3) if scores else None
            entry[f"anticipation_{judge}_dist"] = dict(Counter(scores))
        out[f"{key[0]} rep {key[1]}"] = entry
    return out


def main() -> None:
    frozen = json.loads(Path(sys.argv[1]).read_text())
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    cases = [c for c in frozen["cases"] if "state" in c]
    if limit:
        cases = cases[:limit]
    box = default_toolbox()
    templates = {v: load_prompt(name) for v, name in VERSIONS.items()}
    judges = {name: Llm(model=model) for name, model in JUDGES.items()}
    support_judge = Llm(model=SUPPORT_JUDGE)
    runs: list[dict] = []
    started = time.monotonic()
    # 1. synthesize + verify, interleaved per case
    for case in cases:
        state = thaw(case["state"])
        for repeat in REPEATS:
            for version, (prompt_version, template) in templates.items():
                system, user = nodes.synthesize_messages(state, template, [])
                run = {"id": case["id"], "version": version, "prompt_version": prompt_version, "repeat": repeat}
                try:
                    t0 = time.monotonic()
                    draft, call = box.llm.json(Draft, system, user)
                    dumped = draft.model_dump()
                    dumped["findings"] = nodes.normalize_citations(dumped["findings"], set(nodes.benchmark_rows_for(state)), nodes.citable_by_project(state))
                    verification = nodes.verify({**state, "draft": dumped, "attempts": 1}, box)["verification"]
                    run.update({"seconds": round(time.monotonic() - t0, 1), "llm_seconds": round(call.seconds, 1), "findings": dumped["findings"],
                                "verification": {k: v for k, v in verification.items() if k != "attempt_log"}, **draft_stats(dumped["findings"])})
                except Exception as exc:  # noqa: BLE001
                    run.update({"error": f"{type(exc).__name__}: {str(exc)[:200]}", "findings": [], "seconds": round(time.monotonic() - t0, 1)})
                runs.append(run)
                print(f"{case['id']} {version} rep {repeat}: {len(run['findings'])} findings, pass={run.get('verification', {}).get('passed')}, {run.get('seconds')}s | {time.monotonic() - started:.0f}s", flush=True)
    # 2. anticipation, both judges
    targets = {c["id"]: c["target_lessons"] for c in cases}
    for run in runs:
        run["anticipation"] = {}
        text = "\n".join(f.get("text", "") for f in run["findings"])
        for judge_name, judge in judges.items():
            if not run["findings"]:
                run["anticipation"][judge_name] = {"score": 0, "reasoning": "no findings"}
                continue
            try:
                parsed, _ = judge.json(Score, "You are a careful evaluator. Answer in json.", scorers.anticipation_prompt("\n\n".join(targets[run["id"]]), text))
                run["anticipation"][judge_name] = {"score": max(0, min(2, parsed.score)), "reasoning": parsed.reasoning[:300]}
            except Exception as exc:  # noqa: BLE001
                run["anticipation"][judge_name] = {"score": None, "reasoning": f"judge failed: {str(exc)[:120]}"}
    print(f"anticipation judged | {time.monotonic() - started:.0f}s", flush=True)
    # 3. citation support, same judge and prompt as support_check.py
    ids: set[str] = set()
    for run in runs:
        for f in run["findings"]:
            ids.update(split_citations(f.get("citations") or [])[0])
    passages = fetch_passages(ids)
    for i, run in enumerate(runs):
        for f in run["findings"]:
            cited, _ = split_citations(f.get("citations") or [])
            texts = [(c, passages[c]["text"]) for c in cited if c in passages]
            if not cited:
                f["support"] = "structured only"
            elif not texts:
                f["support"] = "missing passage"
            else:
                try:
                    parsed, _ = support_judge.json(Support, SUPPORT_SYSTEM, judge_prompt(f.get("text", ""), texts))
                    f["support"], f["support_reasoning"] = parsed.label, parsed.reasoning[:300]
                except Exception as exc:  # noqa: BLE001
                    f["support"] = "judge failed"
                    f["support_reasoning"] = str(exc)[:120]
        if i % 10 == 9:
            print(f"support judged {i + 1}/{len(runs)} runs | {time.monotonic() - started:.0f}s", flush=True)
    summary = summarize(runs)
    summary["seconds_total"] = round(time.monotonic() - started, 1)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = REPO / "data" / "logs" / f"grounding_{stamp}.json"
    out.write_text(json.dumps({"frozen": sys.argv[1], "generator": box.llm.model, "judges": JUDGES, "support_judge": SUPPORT_JUDGE,
                               "versions": {v: templates[v][0] for v in VERSIONS}, "summary": summary, "runs": runs}, indent=1, default=str))
    print(json.dumps(summary, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
