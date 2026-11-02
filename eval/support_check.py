"""Citation support: does the cited passage back the finding? (Step 3 of Abhiyan's Nov 2 brief.)

The live verifier checks that every cited id exists, is dated on or before the as-of date, and that rating words and
numbers in a finding are in the data. It does not check that the passage *says* what the finding says. This script
measures that on an existing results file, for the full agent and the baseline, with a judge model that is not the
generator, and writes a 10-finding sheet for a hand check.

    .venv/bin/python eval/support_check.py data/logs/results_20261101T212926Z.json databricks-meta-llama-3-3-70b-instruct [limit]

Passage citations (lesson / icr / icrr / isr / restructuring / nco) are judged against the passage text fetched from
`gold_knowledge_chunks`. Structured citations (proc rows, the benchmark row, change events) are not passages; the
verifier already checks their numbers and ratings, so findings that cite only those are counted as "structured only"
and not judged here. Output: data/logs/support_<judge>_<results>.json and eval/support_hand_check.csv.
"""
from __future__ import annotations

import csv
import json
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from src.agent.llm import Llm  # noqa: E402

PASSAGE_KINDS = {"lesson", "icr", "icrr", "isr", "restructuring", "nco"}
WAREHOUSE = "d6ec87fe0ec1a87c"
PASSAGE_CACHE = REPO / "data" / "logs" / "support_passages.json"


class Support(BaseModel):
    label: Literal["supported", "partial", "unsupported"]
    reasoning: str


SYSTEM = ("You are a strict auditor of citations. You are given one finding written by an assistant and the passages it cites. "
          "Judge only whether the passages say what the finding says. Answer in json.")


def judge_prompt(finding: str, passages: list[tuple[str, str]]) -> str:
    quoted = "\n\n".join(f'<passage id="{cid}">\n{text[:3500]}\n</passage>' for cid, text in passages)
    return (
        "Finding:\n" + finding + "\n\nCited passages:\n" + quoted + "\n\n"
        "Labels: 'supported' = the passages state what the finding claims (paraphrase is fine; a project id or a rating word "
        "that the finding takes from elsewhere does not count against it); 'partial' = the passages back part of the finding and "
        "the rest is added, generalised or stretched; 'unsupported' = the passages do not say it or say something else. "
        "Return json: {\"label\": \"supported\" | \"partial\" | \"unsupported\", \"reasoning\": \"one or two sentences naming what is or is not in the passages\"}."
    )


def fetch_passages(ids: set[str]) -> dict[str, dict]:
    """Chunk text by id from the lakehouse, cached on disk (the texts do not change)."""
    cache = json.loads(PASSAGE_CACHE.read_text()) if PASSAGE_CACHE.exists() else {}
    missing = sorted(i for i in ids if i not in cache)
    if missing:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient(profile=os.environ.get("DATABRICKS_CONFIG_PROFILE", "wb"))
        for start in range(0, len(missing), 150):
            batch = missing[start:start + 150]
            in_list = ", ".join("'" + i.replace("'", "''") + "'" for i in batch)
            statement = (f"SELECT chunk_id, project_id, source_type, section, text FROM workspace.wb_lessons.gold_knowledge_chunks "
                         f"WHERE chunk_id IN ({in_list})")
            resp = w.statement_execution.execute_statement(warehouse_id=WAREHOUSE, statement=statement, wait_timeout="50s")
            for row in (resp.result.data_array or []):
                cache[row[0]] = {"project_id": row[1], "source_type": row[2], "section": row[3], "text": row[4]}
            print(f"fetched {len(resp.result.data_array or [])} of {len(batch)} passages", flush=True)
        PASSAGE_CACHE.parent.mkdir(parents=True, exist_ok=True)
        PASSAGE_CACHE.write_text(json.dumps(cache))
    return cache


def split_citations(citations: list[str]) -> tuple[list[str], list[str]]:
    passages = [c for c in citations if c.split(":")[0] in PASSAGE_KINDS]
    structured = [c for c in citations if c not in passages]
    return passages, structured


def summarize(rows: list[dict]) -> dict:
    """Counts per system, overall and by basis; the share is over judged findings only."""
    out: dict = {}
    for system in ("full", "baseline"):
        mine = [r for r in rows if r["system"] == system]
        judged = [r for r in mine if r["label"] in ("supported", "partial", "unsupported")]
        labels = Counter(r["label"] for r in mine)
        by_basis = {}
        for basis in ("observed", "documented", "interpretation"):
            sub = [r for r in judged if r["basis"] == basis]
            by_basis[basis] = {"n": len(sub), **{k: sum(1 for r in sub if r["label"] == k) for k in ("supported", "partial", "unsupported")}}
        out[system] = {
            "findings": len(mine), "judged": len(judged),
            "structured_only": labels.get("structured only", 0), "missing_passage": labels.get("missing passage", 0),
            "judge_failed": labels.get("judge failed", 0),
            "supported": labels.get("supported", 0), "partial": labels.get("partial", 0), "unsupported": labels.get("unsupported", 0),
            "share_supported": round(labels.get("supported", 0) / len(judged), 3) if judged else None,
            "share_supported_or_partial": round((labels.get("supported", 0) + labels.get("partial", 0)) / len(judged), 3) if judged else None,
            "by_basis": by_basis,
        }
    return out


def main() -> None:
    source = Path(sys.argv[1])
    judge_model = sys.argv[2]
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    results = json.loads(source.read_text())
    cases = results["sets"]["backtest"]["rows"]
    if limit:
        cases = cases[:limit]
    ids: set[str] = set()
    for case in cases:
        for system in ("full", "baseline"):
            for f in case[system].get("findings") or []:
                ids.update(split_citations(f.get("citations") or [])[0])
    passages = fetch_passages(ids)
    judge = Llm(model=judge_model)
    rows: list[dict] = []
    started = time.monotonic()
    for case in cases:
        for system in ("full", "baseline"):
            for index, f in enumerate(case[system].get("findings") or []):
                cited, structured = split_citations(f.get("citations") or [])
                row = {"case_id": case["id"], "system": system, "index": index, "type": f.get("type"), "basis": f.get("basis"),
                       "text": f.get("text", ""), "citations": f.get("citations") or [], "structured": structured}
                texts = [(c, passages[c]["text"]) for c in cited if c in passages]
                if not cited:
                    row.update(label="structured only", reasoning="")
                elif not texts:
                    row.update(label="missing passage", reasoning="cited passage ids not found in the chunk table")
                else:
                    try:
                        parsed, _ = judge.json(Support, SYSTEM, judge_prompt(row["text"], texts))
                        row.update(label=parsed.label, reasoning=parsed.reasoning[:500])
                    except Exception as exc:  # noqa: BLE001
                        row.update(label="judge failed", reasoning=str(exc)[:300])
                rows.append(row)
        done = sum(1 for r in rows if r["case_id"] == case["id"])
        print(f"{case['id']}: {done} findings judged so far {len(rows)}, {time.monotonic() - started:.0f}s", flush=True)

    summary = summarize(rows)
    summary["seconds"] = round(time.monotonic() - started, 1)
    output = {"source": str(source), "generator": results.get("model"), "judge": judge_model, "summary": summary, "rows": rows}
    target = source.with_name(f"support_{judge_model.replace('databricks-', '')}_{source.stem}.json")
    target.write_text(json.dumps(output, indent=1))
    print(json.dumps(summary, indent=1))
    print("wrote", target)

    # the hand-check sheet: 10 full-agent findings with passages, mixed bases, fixed seed
    pool = [r for r in rows if r["system"] == "full" and r["label"] in ("supported", "partial", "unsupported")]
    random.Random(1).shuffle(pool)
    picked: list[dict] = []
    for basis, want in (("documented", 5), ("interpretation", 3), ("observed", 2)):
        picked += [r for r in pool if r["basis"] == basis][:want]
    picked += [r for r in pool if r not in picked][: 10 - len(picked)]
    sheet = REPO / "eval" / "support_hand_check.csv"
    with sheet.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator='\n')
        writer.writerow(["case_id", "finding_index", "type", "basis", "finding_text", "citations", "cited_passages", "judge_label", "judge_reasoning", "human_label", "human_note"])
        for r in picked:
            texts = "\n\n".join(f"[{c}] {passages[c]['text'][:1500]}" for c in split_citations(r["citations"])[0] if c in passages)
            writer.writerow([r["case_id"], r["index"], r["type"], r["basis"], r["text"], " ".join(r["citations"]), texts, r["label"], r["reasoning"], "", ""])
    print("wrote", sheet, len(picked), "rows")


if __name__ == "__main__":
    main()
