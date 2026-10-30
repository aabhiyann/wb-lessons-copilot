"""Build eval/backtest.jsonl from the downloaded data (phase 06, D9, D14).

Picks 30 in-scope projects (Water, Farming and Agribusiness, Digital & AI) evaluated in FY2023 or later
that have IEG lessons and a PDO or abstract in the Projects API. The query is the PDO / abstract (never
the lessons); the ground truth is the lessons text; `as_of_fy` is the target's evaluation FY and
`exclude_project_id` is the target, so the agent's tools cannot see the target or anything evaluated
after it (D14). Deterministic selection (sorted by project id, every k-th) so the set is reproducible.

Run:  .venv/bin/python eval/build_backtest.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

from scripts.wb_client import RAW_DIR, read_jsonl  # noqa: E402
from src.etl.clean import cdata_text, split_lessons  # noqa: E402

OUT = Path(__file__).resolve().parent / "backtest.jsonl"
SCOPE_GPS = ("Water", "Farming and Agribusiness", "Digital & AI")
MIN_EVAL_FY = 2023
TARGET_N = 30


def main() -> None:
    ratings = [r for r in read_jsonl(RAW_DIR / "ratings" / "ieg_ratings.jsonl")
               if r.get("global_practice") in SCOPE_GPS and int(r.get("evaluation_fy") or 0) >= MIN_EVAL_FY and r.get("outcome") != "Not Rated"]
    projects = {p["id"]: p for p in read_jsonl(RAW_DIR / "projects" / "projects.jsonl")}
    lessons = pd.read_csv(RAW_DIR / "lessons" / "ieg_lessons.csv", usecols=["project_id", "evaluation_fy", "evaluation_type", "lessons"])
    lessons_by_project = {pid: group for pid, group in lessons.dropna(subset=["lessons"]).groupby("project_id")}

    candidates = []
    for r in sorted(ratings, key=lambda r: r["project_id"]):
        project = projects.get(r["project_id"])
        group = lessons_by_project.get(r["project_id"])
        if project is None or group is None:
            continue
        query = cdata_text(project.get("pdo")) or cdata_text(project.get("project_abstract"))
        if not query or len(query) < 80:
            continue
        lesson_texts = [t for cell in group["lessons"] for t in split_lessons(cell)]
        candidates.append({
            "id": f"bt_{r['project_id']}", "project_id": r["project_id"], "project_name": r.get("project_name"),
            "global_practice": r["global_practice"], "region": r.get("wb_region"), "country": r.get("country"),
            "instrument": r.get("lending_instrument_type"), "outcome": r.get("outcome"),
            "evaluation_fy": int(r["evaluation_fy"]), "as_of_fy": int(r["evaluation_fy"]), "exclude_project_id": r["project_id"],
            "query": query[:2500], "target_lessons": lesson_texts, "n_target_lessons": len(lesson_texts),
        })
    # Even spread across the sorted candidates keeps all three GPs and both outcomes represented.
    step = max(1, len(candidates) // TARGET_N)
    chosen = candidates[::step][:TARGET_N]
    OUT.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in chosen) + "\n", encoding="utf-8")
    print(f"{len(candidates)} candidates -> {len(chosen)} cases written to {OUT.name}")
    print("by GP:", dict(Counter(c["global_practice"] for c in chosen)))
    print("by outcome:", dict(Counter(c["outcome"] for c in chosen)))
    print("by evaluation FY:", dict(Counter(c["evaluation_fy"] for c in chosen)))
    print("target lessons per case: median", sorted(c["n_target_lessons"] for c in chosen)[len(chosen) // 2])


if __name__ == "__main__":
    main()
