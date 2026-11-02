import csv
import json
from pathlib import Path

from eval.support_failures import analyse, cited_projects, mentions_rating, write_csv

PASSAGES = {"icrr:1:0": {"project_id": "P000001"}, "icrr:2:0": {"project_id": "P000002"}}


def row(system, typ, label, citations, text="x", structured=None, case="c1", index=0):
    return {"case_id": case, "index": index, "system": system, "type": typ, "basis": "documented", "text": text,
            "citations": citations, "structured": structured or [], "label": label, "reasoning": "r"}


def test_cited_projects_from_passages_proc_and_lesson_ids():
    r = row("full", "risk", "supported", ["icrr:1:0", "proc:P000003", "bench:time_to_first_contract", "lesson:P000004_ICRR_2020_01:0"])
    assert cited_projects(r, PASSAGES) == {"P000001", "P000003", "P000004"}


def test_mentions_rating_only_counts_rating_words():
    assert mentions_rating("led to a Highly Satisfactory outcome")
    assert mentions_rating("efficacy was rated Modest")
    assert not mentions_rating("high standards for effluent quality")   # 'high' as an ordinary word
    assert not mentions_rating("a substantial investment in roads")


def test_analyse_subsets_and_taxonomy():
    rows = [
        row("full", "design_question", "unsupported", ["icrr:1:0"], case="c1", index=0),
        row("full", "success_factor", "unsupported", ["icrr:1:0", "icrr:2:0"], text="drove a Satisfactory outcome", case="c1", index=1),
        row("full", "risk", "supported", ["icrr:1:0"], case="c1", index=2),
        row("full", "recurring_lesson", "partial", ["proc:P000003"], structured=["proc:P000003"], case="c1", index=3),
        row("baseline", "risk", "supported", ["icrr:1:0"], case="c1", index=0),
        {"case_id": "c1", "index": 9, "system": "full", "type": "risk", "basis": "observed", "text": "x", "citations": [],
         "structured": ["proc:P1"], "label": "structured only", "reasoning": ""},
    ]
    labels = {"c1:0": "question_premise_stated", "c1:1": "outcome_attribution"}
    a = analyse({"rows": rows}, PASSAGES, labels)
    full = a["by_system"]["full"]
    assert full["all"]["n"] == 4 and full["questions_out"]["n"] == 3 and full["questions_and_success_factors_out"]["n"] == 2
    assert full["questions_and_success_factors_out"]["share_supported"] == 0.5
    assert full["two_or_more_projects"]["n"] == 1 and full["one_project"]["n"] == 3
    assert full["blind_spot"] == {"partial_or_unsupported": 3, "cite_structured_row": 1, "quote_outcome_rating": 1, "either": 2,
                                  "either_by_type": {"success_factor": 1, "recurring_lesson": 1}}
    assert a["taxonomy"]["n"] == 3
    assert a["taxonomy"]["categories"]["unlabelled"] == 1 and a["taxonomy"]["categories"]["outcome_attribution"] == 1
    assert a["by_system"]["baseline"]["all"]["share_supported"] == 1.0


def test_write_csv_leaves_judge_disagreement_empty(tmp_path):
    rows = [row("full", "risk", "unsupported", ["icrr:1:0"], case="c1", index=0), row("full", "risk", "supported", ["icrr:1:0"], case="c1", index=1)]
    out = tmp_path / "t.csv"
    assert write_csv({"rows": rows}, PASSAGES, {"c1:0": "topic_not_conclusion"}, out) == 1
    rec = list(csv.DictReader(out.open()))
    assert len(rec) == 1 and rec[0]["ai_category"] == "topic_not_conclusion" and rec[0]["judge_disagreement"] == ""
