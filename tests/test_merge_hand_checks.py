import csv
import json

import pytest

from eval import merge_hand_checks as m
from eval.make_blind_sheets import split_passages

SCORED_COLS = ["case_id", "finding_index", "type", "basis", "finding_text", "citations", "cited_passages", "judge_label", "judge_reasoning", "human_label", "human_note"]
BLIND_COLS = ["n", "case_id", "finding_index", "type", "basis", "finding", "cited_passages", "your_label", "your_note"]


def test_split_passages_keeps_ids_and_text():
    cited = "[lesson:P1_ICRR_2020_01:0] First passage text.\n\n[icrr:123:4] Second one\nwith a newline."
    assert split_passages(cited) == [("lesson:P1_ICRR_2020_01:0", "First passage text."), ("icrr:123:4", "Second one\nwith a newline.")]


def test_md_answers_reads_filled_sections_only():
    text = "## 1. bt_P1, finding 0 (risk)\nYour label: supported\nYour note: fine\n\n## 2. bt_P2, finding 3 (risk)\nYour label: \nYour note: skipped\n"
    assert m.md_answers(text, m.SUPPORT_HEADING, "Your label") == {("bt_P1", "0"): ("supported", "fine")}


def _write(path, cols, rows):
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        w.writerows(rows)


def _setup(tmp_path, monkeypatch, md_label="partial", csv_label=""):
    e = tmp_path / "eval"; e.mkdir(exist_ok=True)
    (tmp_path / "reference").mkdir(exist_ok=True)
    _write(e / "support_hand_check.csv", SCORED_COLS, [["bt_P1", "0", "risk", "documented", "f", "c", "[c] p", "supported", "r", "", ""],
                                                      ["bt_P1", "2", "risk", "documented", "g", "c", "[c] p", "unsupported", "r", "", ""]])
    _write(e / "support_hand_check_blind.csv", BLIND_COLS, [[1, "bt_P1", "0", "risk", "documented", "f", "[c] p", csv_label, ""],
                                                           [2, "bt_P1", "2", "risk", "documented", "g", "[c] p", "", ""]])
    (e / "support_hand_check_blind.md").write_text(f"## 1. bt_P1, finding 0 (risk, documented)\nYour label: {md_label}\nYour note: n\n\n## 2. bt_P1, finding 2 (risk, documented)\nYour label: \nYour note: \n")
    monkeypatch.setattr(m, "SUPPORT_SCORED", {1: e / "support_hand_check.csv", 2: e / "support_hand_check_2.csv"})
    monkeypatch.setattr(m, "SUPPORT_BLIND", {1: (e / "support_hand_check_blind.md", e / "support_hand_check_blind.csv"), 2: (e / "b2.md", e / "b2.csv")})
    monkeypatch.setattr(m, "READINGS", e / "readings.csv")
    monkeypatch.setattr(m, "ANTICIPATION", e / "hand_check.csv")
    monkeypatch.setattr(m, "ANTICIPATION_BLIND", (e / "hand_check_blind.md", e / "hand_check_blind.csv"))
    ref = tmp_path / "reference" / "isr_reference.json"
    ref.write_text(json.dumps({"records": [{"project_id": "P176543", "sequence_number": 1, "verified_by": None}]}))
    monkeypatch.setattr(m, "REFERENCE", ref)
    monkeypatch.setattr(m, "CHECKLIST", tmp_path / "reference" / "VERIFY_CHECKLIST_short.md")
    return e, ref


def test_merge_support_records_one_reader_and_keeps_judge_out(tmp_path, monkeypatch):
    e, _ = _setup(tmp_path, monkeypatch)
    assert m.merge_support("second_reader", 1, "human", "blind") == 1
    rows = list(csv.DictReader((e / "readings.csv").open()))
    assert rows == [{"set": "1", "n": "1", "case_id": "bt_P1", "finding_index": "0", "reader": "second_reader", "reader_kind": "human",
                     "pass_note": "blind", "label": "partial", "note": "n"}]
    scored = list(csv.DictReader((e / "support_hand_check.csv").open()))
    assert scored[0]["judge_label"] == "supported" and scored[0]["human_label"] == ""   # untouched
    # a second merge for the same reader replaces, not duplicates
    assert m.merge_support("second_reader", 1, "human", "blind again") == 1
    assert len(list(csv.DictReader((e / "readings.csv").open()))) == 1


def test_merge_support_refuses_a_bad_label_and_a_conflict(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, md_label="maybe")
    with pytest.raises(SystemExit):
        m.merge_support("x")
    _setup(tmp_path, monkeypatch, md_label="partial", csv_label="supported")
    with pytest.raises(SystemExit):
        m.merge_support("x")


def test_agreement_per_reader_hides_judge_until_reveal(tmp_path, monkeypatch):
    e, _ = _setup(tmp_path, monkeypatch)
    _write(e / "readings.csv", m.READINGS_COLUMNS, [
        [1, 1, "bt_P1", "0", "abhiyan", "human", "", "supported", ""], [1, 2, "bt_P1", "2", "abhiyan", "human", "", "partial", ""],
        [1, 1, "bt_P1", "0", "friend", "human", "", "supported", ""], [1, 2, "bt_P1", "2", "friend", "human", "", "unsupported", ""],
        [1, 1, "bt_P1", "0", "ai_assistant", "ai", "", "partial", ""], [1, 2, "bt_P1", "2", "ai_assistant", "ai", "", "partial", ""]])
    a = m.support_agreement()
    assert a["readers"]["abhiyan"] == {"kind": "human", "n_by_set": {"1": 2}, "labels": {"supported": 1, "partial": 1}}
    hh = a["human_vs_human"]["set 1: abhiyan vs friend"]
    assert hh["n"] == 2 and hh["exact"] == 1 and hh["within_one"] == 2 and hh["differ_on"] == [("bt_P1", "2")]
    assert a["ai_vs_human"]["set 1: ai_assistant vs abhiyan"]["exact"] == 1
    assert isinstance(a["judge_vs_reader"], str)   # hidden
    r = m.support_agreement(reveal=True)["judge_vs_reader"]
    assert r["set 1: judge vs abhiyan (human)"]["exact"] == 1 and r["set 1: judge vs friend (human)"]["exact"] == 2


def test_merge_reference_copies_confirmed_by_only(tmp_path, monkeypatch):
    _, ref = _setup(tmp_path, monkeypatch)
    m.CHECKLIST.write_text("## 1. P176543 seq 1, 2022-09-21 (ISR52926, Digital Nepal Acceleration)\nConfirmed by: Abhiyan Sainju, Nov 3 2026\nDiffers: \n")
    assert m.merge_reference() == 1
    assert json.loads(ref.read_text())["records"][0]["verified_by"] == "Abhiyan Sainju, Nov 3 2026"
    m.CHECKLIST.write_text("## 1. P176543 seq 1, 2022 (x)\nConfirmed by: \nDiffers: \n")
    assert m.merge_reference() == 0


def test_kappa_perfect_and_none():
    assert m._kappa_linear([(0, 0), (1, 1), (2, 2)]) == 1.0
    assert m._kappa_linear([]) is None
