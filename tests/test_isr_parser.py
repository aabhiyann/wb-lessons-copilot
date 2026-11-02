"""Deterministic ISR ratings parser (src/history/isr_parser.py), on fixtures shaped like the WDS text."""

from datetime import date

from src.history import isr_parser as p

B = ""

PAGE1 = (
    "Digital Nepal Acceleration (DNA) Project (P176543)\n\n"
    "SOUTH ASIA | Nepal | Digital Development Global Practice |\n"
    " IBRD/IDA | Investment Project Financing | FY 2022 | Seq No: 2 | ARCHIVED on 24-Apr-2023 | ISR55701 |\n\n"
    "                                          Previous Rating                          Current Rating\n\n"
    f" Progress towards achievement of PDO                                        {B}Satisfactory                            {B}Satisfactory\n"
    f" Overall Implementation Progress (IP)                                       {B}Satisfactory                            {B}Moderately Satisfactory\n"
    f" Overall Risk Rating                                                        {B}Substantial                             {B}Substantial\n\n"
)
PAGE2 = (
    "                 Rating at Approval                Previous Rating                Current Rating\n\n"
    f"  Political and Governance                                     {B}Substantial                      {B}Substantial                   {B}High\n"
    f"  Macroeconomic                                                {B}Substantial                      {B}Substantial                   {B}Substantial\n"
    f"  Sector Strategies and Policies                               {B}Moderate                         {B}Moderate                      {B}Moderate\n"
)
TEXT = PAGE1 + "\f" + PAGE2 + "\f" + "narrative page\n"


def test_header():
    assert p.parse_header(TEXT) == (2, date(2023, 4, 24), "ISR55701")


def test_header_wrapped_date_and_em_dashes():
    text = "FY 2025—Seq No: 3—Archived on 06-\nOct-2026—ISR09062\n"
    assert p.parse_header(text) == (3, date(2026, 10, 6), "ISR09062")
    text = "FY 2025 | Seq No: 1 | Archived on 20-\nFeb-2025 | ISR03256\n"
    assert p.parse_header(text) == (1, date(2025, 2, 20), "ISR03256")


def test_ratings_previous_current_and_pages():
    extraction = p.parse_isr(TEXT)
    assert extraction.sequence_number == 2 and extraction.report_date == date(2023, 4, 24)
    assert extraction.pdo_progress.model_dump() == {"current": "Satisfactory", "previous": "Satisfactory", "page": 1}
    assert extraction.implementation_progress.current == "Moderately Satisfactory"
    assert extraction.implementation_progress.previous == "Satisfactory"
    assert extraction.overall_risk.model_dump() == {"current": "Substantial", "previous": "Substantial", "page": 1}
    # risk rows have three cells: at approval, previous, current
    assert extraction.political_governance_risk.model_dump() == {"current": "High", "previous": "Substantial", "page": 2}
    assert extraction.sector_strategy_risk.current == "Moderate"


def test_first_isr_prints_dashes_for_previous():
    text = (f" Progress towards achievement of PDO       --                                         {B}Satisfactory\n"
            f"  Political and Governance                 {B}Substantial                      --                             {B}Substantial\n")
    extraction = p.parse_isr(text)
    assert extraction.pdo_progress.current == "Satisfactory" and extraction.pdo_progress.previous is None
    assert extraction.political_governance_risk.current == "Substantial"
    assert extraction.political_governance_risk.previous is None


def test_single_space_cells_newest_template():
    text = f"Progress towards achievement of PDO {B}Satisfactory {B}Satisfactory\nPolitical and Governance {B}Moderate {B}Moderate {B}Moderate\n"
    extraction = p.parse_isr(text)
    assert extraction.pdo_progress.current == "Satisfactory"
    assert extraction.political_governance_risk.previous == "Moderate"


def test_missing_rows_stay_none():
    extraction = p.parse_isr("Nothing that looks like a ratings table.\n")
    assert extraction.pdo_progress.current is None and extraction.pdo_progress.page is None
    assert extraction.sequence_number is None and extraction.report_date is None


def test_pages_fall_back_to_footers_when_text_has_no_form_feeds():
    from src.history.isr_parser import find_row, split_pages
    filler = "Project Development Objective text. " * 15  # a real first page is long; the marker comes after it
    text = (filler + "Overall Ratings\nProgress towards achievement of PDO \uf06c Satisfactory \uf06c Satisfactory\nPage 1 of 3\n"
            "Risks\nPolitical and Governance \uf06c Moderate \uf06c Moderate \uf06c Moderate\nPage 2 of 3\nResults\nPage 3 of 3\n")
    assert len(split_pages(text)) == 3
    assert find_row(text, "Progress towards achievement of PDO").page == 1
    assert find_row(text, "Political and Governance").page == 2
    # the same report with the marker printed at the top of each page (P181456 seq 3's text)
    top = ("The World Bank\nPage 1 of 3\nOverall Ratings\nProgress towards achievement of PDO \uf06c Satisfactory\n"
           "Page 2 of 3\nRisks\nPolitical and Governance \uf06c Moderate\nPage 3 of 3\nResults\n")
    assert len(split_pages(top)) == 3
    assert find_row(top, "Progress towards achievement of PDO").page == 1
    assert find_row(top, "Political and Governance").page == 2
