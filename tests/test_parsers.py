"""Parsers for the API quirks in docs/DATA_SOURCES.md, and the pure helpers in scripts/wb_client.py."""

from datetime import date

import pytest

from scripts.download_documents import newest_per_type
from scripts.wb_client import flatten_projects, wds_documents
from src.etl.parsers import parse_amount, parse_date, parse_isr_sequence


@pytest.mark.parametrize("raw, expected", [
    ("280,000,000", 280_000_000.0),
    ("1,500,000.50", 1_500_000.5),
    (" 42 ", 42.0),
    (1000, 1000.0),
    ("", None),
    (None, None),
    ("N/A", None),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("2024-12-19T00:00:00Z", date(2024, 12, 19)),     # Projects API boardapprovaldate
    ("12/31/2030 12:00:00 AM", date(2030, 12, 31)),  # Projects API closingdate
    ("01-Aug-2019", date(2019, 8, 1)),               # Finances One contract_signing_date
    ("2022-09-21", date(2022, 9, 21)),
    ("", None),
    (None, None),
    ("not a date", None),
])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_flatten_projects_keeps_every_project_once():
    page = {"total": "2", "projects": {"P000001": {"project_name": "A"}, "P000002": {"id": "P000002", "project_name": "B"}}}
    rows = flatten_projects(page)
    assert [row["id"] for row in rows] == ["P000001", "P000002"]
    assert len({row["id"] for row in rows}) == len(rows)
    assert rows[0]["project_name"] == "A"


def test_wds_documents_skips_facets():
    page = {"documents": {"D1": {"id": "D1", "docty": "x"}, "facets": {}, "D2": {"id": "D2", "docty": "y"}}}
    assert [doc["id"] for doc in wds_documents(page)] == ["D1", "D2"]


def test_newest_per_type_picks_latest_docdt_then_largest_id():
    docs = [
        {"id": "D10", "docty": "ICR", "docdt": "2019-01-01T00:00:00Z"},
        {"id": "D20", "docty": "ICR", "docdt": "2020-06-01T00:00:00Z"},
        {"id": "D19", "docty": "ICR", "docdt": "2020-06-01T00:00:00Z"},   # same day, smaller id
        {"id": "D05", "docty": "Review", "docdt": "2021-01-01T00:00:00Z"},
    ]
    chosen = newest_per_type(docs)
    assert chosen["ICR"]["id"] == "D20"
    assert chosen["Review"]["id"] == "D05"


@pytest.mark.parametrize("title, expected", [
    ("Disclosable Version of the ISR - Digital Nepal Acceleration (DNA) Project - P176543 - Sequence No : 04", 4),
    ("Disclosable Version of the ISR - X - P181456 - Sequence No: 12", 12),
    ("Nepal - Digital Nepal Acceleration (DNA) Project", None),
    (None, None),
])
def test_parse_isr_sequence(title, expected):
    assert parse_isr_sequence(title) == expected
