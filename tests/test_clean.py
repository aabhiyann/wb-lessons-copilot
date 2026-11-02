"""Silver-layer cleaning rules (src/etl/clean.py)."""

import json
from datetime import date

import pytest

from src.etl import clean


# --- outcome mapping ---------------------------------------------------------------------------

@pytest.mark.parametrize("outcome, score, successful", [
    ("Highly Satisfactory", 6, True),
    ("Satisfactory", 5, True),
    ("Moderately Satisfactory", 4, True),
    ("Moderately Unsatisfactory", 3, False),
    ("Unsatisfactory", 2, False),
    ("Highly Unsatisfactory", 1, False),
    ("Not Rated", None, None),
    (None, None, None),
    ("  Satisfactory ", 5, True),
])
def test_outcome_score_and_success(outcome, score, successful):
    assert clean.outcome_score(outcome) == score
    assert clean.is_successful(outcome) is successful


# --- amounts, dates, fiscal years --------------------------------------------------------------

def test_usd_millions():
    assert clean.usd_millions("280,000,000") == 280.0
    assert clean.usd_millions("1,503,750,000") == 1503.75
    assert clean.usd_millions("0") == 0.0
    assert clean.usd_millions("") is None


def test_both_project_date_formats_parse():
    assert clean.parse_date("2024-12-19T00:00:00Z") == date(2024, 12, 19)
    assert clean.parse_date("12/31/2030 12:00:00 AM") == date(2030, 12, 31)


@pytest.mark.parametrize("day, fy", [
    (date(2023, 6, 30), 2023),
    (date(2023, 7, 1), 2024),
    (date(2024, 1, 15), 2024),
    (None, None),
])
def test_fiscal_year_starts_in_july(day, fy):
    assert clean.fiscal_year(day) == fy


def test_to_int_handles_strings_and_floats():
    assert clean.to_int("2010") == 2010
    assert clean.to_int(2017.0) == 2017
    assert clean.to_int("") is None
    assert clean.to_int(None) is None


# --- country handling ----------------------------------------------------------------------------

def test_first_and_flag_country_codes():
    assert clean.first_and_flag(["NP"]) == ("NP", False)
    assert clean.first_and_flag(["KE", "TZ", "UG"]) == ("KE", True)
    assert clean.first_and_flag("MX") == ("MX", False)
    assert clean.first_and_flag(None) == (None, False)
    assert clean.first_and_flag([]) == (None, False)


def test_cdata_text():
    assert clean.cdata_text({"cdata!": " The objective is X. "}) == "The objective is X."
    assert clean.cdata_text("plain") == "plain"
    assert clean.cdata_text(None) is None
    assert clean.cdata_text({"cdata!": ""}) is None


# --- lesson splitting (D30) ----------------------------------------------------------------------

LONG = "This part of the lesson is long enough to count as a real lesson on its own merits."


def test_split_numbered_in_parentheses_drops_short_intro():
    text = f"The ICR Review selected the following lessons: (1) {LONG} (2) {LONG} second. (3) {LONG} third."
    parts = clean.split_lessons(text)
    assert len(parts) == 3
    assert parts[0].startswith("This part") and parts[2].endswith("third.")


def test_split_roman_numerals():
    text = f"(i) {LONG} (ii) {LONG} (iii) {LONG}"
    assert len(clean.split_lessons(text)) == 3


def test_split_number_dot_requires_sequence():
    text = f"1. {LONG} 2. {LONG} 3. {LONG}"
    assert len(clean.split_lessons(text)) == 3
    # "2." alone (an amount like 2.5 or an out-of-order number) must not split
    text = f"{LONG} It cost 2. {LONG} 5. {LONG}"
    assert clean.split_lessons(text) == [text]


def test_split_lesson_word_and_bullets():
    assert len(clean.split_lessons(f"Lesson 1: {LONG} Lesson 2: {LONG}")) == 2
    assert len(clean.split_lessons(f"• {LONG} • {LONG} • {LONG}")) == 3


def test_unstructured_cell_is_one_lesson():
    text = "The use of waivers can provide flexibility.Using disbursement-linked indicators can sharpen focus."
    assert clean.split_lessons(text) == [text]


def test_split_keeps_long_intro_as_a_lesson():
    intro = "A" * 220
    text = f"{intro} (1) {LONG} (2) {LONG}"
    parts = clean.split_lessons(text)
    assert len(parts) == 3 and parts[0] == intro


def test_split_lessons_empty():
    assert clean.split_lessons(None) == []
    assert clean.split_lessons("   ") == []


def test_split_never_edits_text():
    text = f"(1) {LONG} (2) {LONG} again"
    assert "".join(clean.split_lessons(text)).replace(" ", "") == text.replace("(1)", "").replace("(2)", "").replace(" ", "")


# --- time to first contract (D21, D25) ---------------------------------------------------------

TODAY = date(2026, 10, 30)


def test_time_to_first_contract_signed():
    days, event = clean.time_to_first_contract(date(2021, 3, 1), date(2021, 9, 1), date(2026, 12, 31), "Active", TODAY)
    assert (days, event) == (184, 1)


def test_time_to_first_contract_closed_without_contract_is_competing_event():
    days, event = clean.time_to_first_contract(date(2020, 1, 1), None, date(2022, 1, 1), "Closed", TODAY)
    assert (days, event) == (731, 2)
    # a passed closing date counts as closed even if status is stale
    days, event = clean.time_to_first_contract(date(2020, 1, 1), None, date(2022, 1, 1), "Active", TODAY)
    assert (days, event) == (731, 2)


def test_time_to_first_contract_active_is_censored():
    days, event = clean.time_to_first_contract(date(2025, 10, 30), None, date(2030, 6, 30), "Active", TODAY)
    assert (days, event) == (365, 0)


def test_time_to_first_contract_fy2020_cutoff():
    assert clean.time_to_first_contract(date(2019, 6, 30), date(2020, 1, 1), None, "Active", TODAY) == (None, None)
    assert clean.time_to_first_contract(date(2019, 7, 1), date(2020, 1, 1), None, "Active", TODAY) == (184, 1)
    assert clean.time_to_first_contract(None, None, None, None, TODAY) == (None, None)


def test_advance_contracting_is_day_zero():
    days, event = clean.time_to_first_contract(date(2021, 3, 1), date(2021, 2, 1), None, "Active", TODAY)
    assert (days, event) == (0, 1)


def test_normalize_label():
    assert clean.normalize_label("  Consultant   Services ") == "Consultant Services"
    assert clean.normalize_label("") is None


def test_current_global_practice_maps_old_names_only():
    assert clean.current_global_practice("Agriculture and Food") == "Farming and Agribusiness"
    assert clean.current_global_practice("Digital Development") == "Digital & AI"
    assert clean.current_global_practice("Water") == "Water"
    assert clean.current_global_practice(None) is None
    assert clean.current_global_practice("") is None


def test_dominant_major_sector_sums_shares_and_strips_fy_prefix():
    # P158364 as the v3 API returns it: irrigation 60 + extension 8 + admin 5 = 73 beats roads 19 and markets 8
    major_sectors = [
        {"major_sector": {"major_sector_name": "FY17 - Agriculture, Fishing and Forestry", "sectors": [
            {"sector_name": "FY17 - Agricultural Extension", "sector_percent": "8.0"},
            {"sector_name": "FY17 - Irrigation and Drainage", "sector_percent": "60.0"},
            {"sector_name": "FY17 - Public Administration - Agriculture", "sector_percent": "5.0"}]}},
        {"major_sector": {"major_sector_name": "FY17 - Transportation", "sectors": [{"sector_percent": "19.0"}]}},
        {"major_sector": {"major_sector_name": "FY17 - Industry, Trade and Services", "sectors": [{"sector_percent": "8.0"}]}},
    ]
    assert clean.dominant_major_sector(major_sectors) == ("Agriculture, Fishing and Forestry", 73.0)
    assert clean.dominant_major_sector(json.dumps(major_sectors))[0] == "Agriculture, Fishing and Forestry"
    assert clean.dominant_major_sector(None) == (None, None)
    assert clean.dominant_major_sector([]) == (None, None)
    assert clean.dominant_major_sector(float("nan")) == (None, None)
    # percentages missing: the name still wins over nothing
    assert clean.dominant_major_sector([{"major_sector": {"major_sector_name": "Health", "sectors": []}}]) == ("Health", 0.0)
    # the shape Spark -> pandas produces in the notebook: numpy arrays of Row-like objects (failed the first 02 run)
    import numpy as np

    class Row:   # stand-in for pyspark.sql.Row (not installed locally): a mapping exposed through asDict()
        def __init__(self, **kw):
            self._d = kw

        def asDict(self):
            return dict(self._d)

    spark_shape = np.array([Row(major_sector=Row(major_sector_name="FY17 - Water, Sanitation and Waste Management",
                                                 sectors=np.array([Row(sector_percent="70.0"), Row(sector_percent="30.0")], dtype=object)))], dtype=object)
    assert clean.dominant_major_sector(spark_shape) == ("Water, Sanitation and Waste Management", 100.0)


def test_global_practice_from_sectors_first_mapped_sector_wins():
    # projects API shape (JSON list string, as stored in silver_projects.major_sector_names)
    assert clean.global_practice_from_sectors('["Water, Sanitation and Waste Management","Public Administration"]') == "Water"
    assert clean.global_practice_from_sectors(["Public Administration", "Agriculture, Fishing and Forestry"]) == "Farming and Agribusiness"
    # contracts dataset shape (semicolon-separated, old spellings)
    assert clean.global_practice_from_sectors("Public Admin;Info & Communication") == "Digital & AI"
    assert clean.global_practice_from_sectors("Agriculture;Industry & Trade/Ser") == "Farming and Agribusiness"
    # unmapped on purpose, empty, NaN
    assert clean.global_practice_from_sectors("Public Admin") is None
    assert clean.global_practice_from_sectors(None) is None
    assert clean.global_practice_from_sectors(float("nan")) is None


def test_sector_to_gp_targets_are_real_global_practice_names():
    from src.etl.clean import SECTOR_TO_GP
    practices = {"Farming and Agribusiness", "Water", "Digital & AI", "Education", "Health, Nutrition & Population", "Energy",
                 "Transport and Logistics", "Social Policy", "Finance, Competitiveness and Innovation"}
    assert set(SECTOR_TO_GP.values()) <= practices
    assert "Public Administration" not in SECTOR_TO_GP   # D41: deliberately unmapped
