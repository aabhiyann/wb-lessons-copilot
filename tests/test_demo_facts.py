"""The demo case rests on two Nepal projects that are easy to confuse. These tests pin the facts (docs/demo_facts.json)
and check that every text that describes the new project does not carry the predecessor's attributes."""
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACTS = json.loads((ROOT / "docs" / "demo_facts.json").read_text())


def _new_project_sentence(text: str) -> str:
    """The part of a demo description that describes the project being designed (before 'Follows')."""
    return text.split("Follows")[0]


def test_facts_file_pins_the_two_projects():
    new, old = FACTS["projects"]["P511767"], FACTS["projects"]["P176543"]
    assert new["ida_usd"] == 50_000_000 and new["adb_cofinancing_usd"] == 40_000_000 and new["has_connectivity_component"] is False
    assert new["board_approval_date"] == "2026-02-09"
    assert old["ida_usd"] == 140_000_000 and old["has_connectivity_component"] is True and old["board_approval_date"] == "2022-06-16"
    assert "cancelled" in old["status"].lower()


def test_demo_as_of_date_sits_in_the_design_stage():
    as_of = date.fromisoformat(FACTS["demo_as_of_date"])
    assert date(2024, 11, 22) < as_of < date.fromisoformat(FACTS["projects"]["P511767"]["board_approval_date"])


def _demo_texts() -> dict[str, str]:
    app = (ROOT / "frontend" / "src" / "App.tsx").read_text()
    preset = re.search(r"label: 'Nepal digital transformation[^']*',\s*description:\s*'([^']+)'", app).group(1)
    sh = (ROOT / "scripts" / "demo_morning.sh").read_text()
    warm = re.search(r'"description":"([^"]+)"', sh).group(1)
    dq = [json.loads(l) for l in (ROOT / "eval" / "design_queries.jsonl").read_text().splitlines() if l.strip()]
    dq02 = next(r["description"] for r in dq if r["id"] == "dq02")
    return {"App.tsx preset": preset, "demo_morning.sh": warm, "dq02": dq02}


def test_every_demo_description_keeps_the_projects_apart():
    for name, text in _demo_texts().items():
        head = _new_project_sentence(text).lower()
        assert "broadband" not in head and "140" not in head and "150" not in head, name
        assert "50 million" in head and "40 million" in head and "no connectivity" in head, name
        assert "P176543" in text, name
        assert "P511767" not in text, f"{name}: the new project's own id must not be in the brief (it would be looked up as a predecessor)"


def test_preset_as_of_date_matches_the_facts():
    app = (ROOT / "frontend" / "src" / "App.tsx").read_text()
    assert f"asOfDate: '{FACTS['demo_as_of_date']}'" in app
    assert f'"as_of_date":"{FACTS["demo_as_of_date"]}"' in (ROOT / "scripts" / "demo_morning.sh").read_text()
