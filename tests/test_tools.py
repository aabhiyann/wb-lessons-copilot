"""Agent tools (src/agent/tools.py) with a fake SQL runner and a fake search index: leakage parameters are
passed through, outcomes are masked as of a year, balanced evidence counts sides, the benchmark re-derives
outcomes as of a date and handles all three event types."""

from datetime import date

from src.agent import tools


class FakeRunner:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.statements = []

    def run(self, statement, timeout_seconds=50):
        self.statements.append(" ".join(statement.split()))
        return self.rows


class FakeIndex(tools.EvidenceIndex):
    def __init__(self, hits):
        super().__init__(searcher=None)
        self.hits = hits
        self.calls = []

    def query(self, query, filters, k):
        self.calls.append({"query": query, "filters": filters, "k": k})
        ids = (filters or {}).get("project_id")
        return [h for h in self.hits if not ids or h["project_id"] in ids][:k]


# --- SQL tools: leakage parameters reach the SQL -------------------------------------------------

def test_find_similar_passes_leakage_parameters_and_sentinels():
    runner = FakeRunner([{"project_id": "P1", "is_close_match": True}, {"project_id": "P2", "is_close_match": False}])
    result = tools.find_similar_projects(runner, "Water", "South Asia", "NP", "IPF", max_rows=10, as_of_fy=2020, exclude_project_id="P9")
    assert result.ok and result.data["n_close"] == 1
    assert runner.statements[0] == "SELECT * FROM find_similar_projects('Water', 'South Asia', 'NP', 'IPF', 10, 2020, 'P9')"
    tools.find_similar_projects(runner, "Water")
    assert runner.statements[1].endswith("('Water', NULL, NULL, NULL, 25, 0, '')")   # sentinels: 0 and ''


def test_rating_breakdown_and_get_project_statements():
    runner = FakeRunner([{"scope": "ALL", "n": 10}])
    assert tools.rating_breakdown(runner, "Water", None, 2021, None).data["by_scope"]["ALL"]["n"] == 10
    assert runner.statements[-1] == "SELECT * FROM rating_breakdown('Water', NULL, 2021, '')"
    assert tools.get_project(FakeRunner([]), "P000001").ok is False
    assert tools.get_project(FakeRunner([{"project_id": "P000001"}]), "P000001", as_of_fy=2019).ok


def test_sql_failure_becomes_error_result():
    class Broken(FakeRunner):
        def run(self, statement, timeout_seconds=50):
            raise RuntimeError("warehouse asleep")
    result = tools.find_similar_projects(Broken(), "Water")
    assert result.ok is False and "warehouse asleep" in result.error


def test_sql_literal_escapes_quotes():
    assert tools.sql_literal("Cote d'Ivoire") == "'Cote d''Ivoire'"
    assert tools.sql_literal(None) == "NULL" and tools.sql_literal(date(2023, 6, 30)) == "DATE '2023-06-30'"


# --- outcome masking (D24) ------------------------------------------------------------------------

def test_mask_outcome_hides_ratings_assigned_on_or_after_as_of_year():
    chunk = {"chunk_id": "c", "outcome": "Satisfactory", "outcome_score": 5, "successful": True, "rating_evaluation_fy": 2023}
    masked = tools.mask_outcome(chunk, as_of_fy=2022)
    assert masked["outcome"] == "unknown" and masked["successful"] == "unknown" and masked["outcome_score"] is None
    assert tools.mask_outcome(chunk, as_of_fy=2024) == chunk            # rated before the as-of year: visible
    assert tools.mask_outcome(chunk, as_of_fy=None) == chunk
    assert tools.mask_outcome({**chunk, "rating_evaluation_fy": None}, 2030)["outcome"] == "unknown"


def test_search_filters_carry_leakage_controls():
    filters = tools.build_search_filters(["P1", "P2"], successful=True, source_types=["lesson"], as_of_fy=2020,
                                         exclude_project_id="P9", as_of_date=date(2023, 6, 30))
    assert filters == {"project_id": ["P1", "P2"], "successful": True, "source_type": ["lesson"],
                       "evaluation_fy <": 2020, "project_id NOT": "P9", "doc_date <=": "2023-06-30"}


# --- balanced evidence -----------------------------------------------------------------------------

HITS = [
    {"chunk_id": "a", "project_id": "P1", "rating_evaluation_fy": 2018, "outcome": "Satisfactory", "successful": True},
    {"chunk_id": "b", "project_id": "P1", "rating_evaluation_fy": 2018, "outcome": "Satisfactory", "successful": True},
    {"chunk_id": "c", "project_id": "P2", "rating_evaluation_fy": 2019, "outcome": "Unsatisfactory", "successful": False},
    {"chunk_id": "d", "project_id": "P3", "rating_evaluation_fy": 2024, "outcome": "Unsatisfactory", "successful": False},
]
SIMILAR = [{"project_id": "P1", "successful": True}, {"project_id": "P2", "successful": False}, {"project_id": "P3", "successful": False}]


def test_balanced_evidence_searches_each_side_and_counts_projects():
    index = FakeIndex(HITS)
    result = tools.balanced_evidence(index, "water tariffs", SIMILAR, k_per_side=5, as_of_fy=2021, exclude_project_id="P9")
    assert result.ok
    assert result.data["projects_successful"] == 1 and result.data["projects_unsuccessful"] == 2
    assert {c["filters"]["project_id NOT"] for c in index.calls} == {"P9"}
    assert all(c["filters"]["evaluation_fy <"] == 2021 for c in index.calls)
    assert [c["filters"]["project_id"] for c in index.calls] == [["P1"], ["P2", "P3"]]
    # interleaved: a successful chunk first, then an unsuccessful one
    assert [r["chunk_id"] for r in result.rows][:2] == ["a", "c"]
    # P3's rating was assigned in FY2024, after the as-of year: masked
    assert next(r for r in result.rows if r["chunk_id"] == "d")["outcome"] == "unknown"


def test_balanced_evidence_with_one_empty_side():
    result = tools.balanced_evidence(FakeIndex(HITS), "q", [{"project_id": "P1", "successful": True}])
    assert result.ok and result.data["projects_unsuccessful"] == 0 and result.data["projects_successful"] == 1


# --- time to first contract benchmark -------------------------------------------------------------

ROWS = [
    {"project_id": "A", "approval_date": date(2020, 1, 1), "first_signing_date": date(2020, 7, 1), "closing_date": date(2025, 1, 1), "status": "Active"},
    {"project_id": "B", "approval_date": date(2020, 1, 1), "first_signing_date": None, "closing_date": date(2021, 1, 1), "status": "Closed"},
    {"project_id": "C", "approval_date": date(2021, 1, 1), "first_signing_date": None, "closing_date": date(2027, 1, 1), "status": "Active"},
    {"project_id": "D", "approval_date": date(2020, 1, 1), "first_signing_date": date(2023, 1, 1), "closing_date": None, "status": "Active"},
]


def test_rederive_outcomes_as_of_date():
    as_of = date(2022, 1, 1)
    out = {r["project_id"]: (r["days"], r["event_type"]) for r in tools.rederive_outcomes(ROWS, as_of)}
    assert out["A"] == (182, 1)          # signed before the as-of date
    assert out["B"] == (366, 2)          # closed without a contract before the as-of date (competing event)
    assert out["C"] == (365, 0)          # still waiting: censored at the as-of date
    assert out["D"] == (731, 0)          # its contract (2023) hasn't happened yet as of 2022: censored, not signed


def test_cumulative_incidence_three_event_types_and_small_sample_flag():
    rows = tools.rederive_outcomes(ROWS, date(2026, 1, 1))
    result = tools.cumulative_incidence(rows)
    assert result["n"] == 4 and result["n_signed"] == 2 and result["n_closed_without"] == 1 and result["n_still_waiting"] == 1
    assert result["small_sample"] is True
    assert 0 < result["by_horizon"]["6m"] <= result["by_horizon"]["12m"] <= result["by_horizon"]["18m"] <= 1
    assert result["curve"] and result["curve"][-1]["share"] >= result["by_horizon"]["18m"]


def test_cumulative_incidence_no_signed_contracts():
    rows = [{"days": 100, "event_type": 2}, {"days": 50, "event_type": 0}]
    result = tools.cumulative_incidence(rows)
    assert result["n_signed"] == 0 and result["by_horizon"] == {} and result["small_sample"]


def test_benchmark_tool_parses_strings_and_passes_filters():
    runner = FakeRunner([{"project_id": "A", "approval_date": "2020-01-01", "first_signing_date": "2020-07-01", "closing_date": None,
                          "status": "Active", "days": "182", "event_type": "1", "global_practice": "Water", "region": "South Asia"},
                         {"project_id": "B", "approval_date": "2020-01-01", "first_signing_date": None, "closing_date": "2021-01-01",
                          "status": "Closed", "days": "366", "event_type": "2", "global_practice": "Water", "region": "South Asia"}])
    result = tools.time_to_contract_benchmark(runner, "Water", "South Asia", as_of_date=date(2020, 9, 1))
    assert result.ok and "global_practice = 'Water'" in runner.statements[0] and "region = 'South Asia'" in runner.statements[0]
    assert result.data["n_signed"] == 1 and result.data["n_still_waiting"] == 1   # B's closing is after the as-of date


# --- history --------------------------------------------------------------------------------------

def test_get_project_history_builds_timeline_and_cuts_at_as_of_date():
    runner = FakeRunner([
        {"project_id": "P1", "doc_id": "D1", "report_date": "2022-09-21", "sequence_number": 1, "field": "pdo_progress", "value_norm": "Satisfactory", "previous_value_in_report": None, "source_page": 1, "method": "llm"},
        {"project_id": "P1", "doc_id": "D1", "report_date": "2022-09-21", "sequence_number": 1, "field": "pdo_progress", "value_norm": "Satisfactory", "previous_value_in_report": None, "source_page": 1, "method": "parser"},
        {"project_id": "P1", "doc_id": "D2", "report_date": "2023-04-24", "sequence_number": 2, "field": "pdo_progress", "value_norm": "Unsatisfactory", "previous_value_in_report": "Satisfactory", "source_page": 1, "method": "parser"},
    ])
    result = tools.get_project_history(runner, "P1", as_of_date=date(2023, 6, 30))
    assert result.ok and result.data["n_reports"] == 2
    assert "report_date <= DATE '2023-06-30'" in runner.statements[0] and "current_date <= DATE '2023-06-30'" in runner.statements[1]
    assert result.data["timeline"][0]["method"]["pdo_progress"] == "parser"   # parser wins over llm for the same field


# --- AI Search credentials: the client has no SDK fallback, so pick them from the environment ------------

def test_ai_search_credentials_prefers_app_service_principal():
    env = {"DATABRICKS_HOST": "https://x.cloud.databricks.com", "DATABRICKS_CLIENT_ID": "cid",
           "DATABRICKS_CLIENT_SECRET": "sec", "DATABRICKS_TOKEN": "pat"}
    assert tools.ai_search_credentials(env) == {"workspace_url": "https://x.cloud.databricks.com",
                                                "service_principal_client_id": "cid",
                                                "service_principal_client_secret": "sec"}


def test_ai_search_credentials_laptop_token_and_empty_fallback():
    env = {"DATABRICKS_HOST": "https://x.cloud.databricks.com", "DATABRICKS_TOKEN": "pat"}
    assert tools.ai_search_credentials(env) == {"workspace_url": "https://x.cloud.databricks.com",
                                                "personal_access_token": "pat"}
    assert tools.ai_search_credentials({"DATABRICKS_HOST": "https://x"}) == {}   # OAuth profile only
    assert tools.ai_search_credentials({}) == {}


def test_ai_search_credentials_adds_scheme_to_bare_host():
    # Databricks Apps set DATABRICKS_HOST without https://, which made the token URL invalid (Nov 1 2026)
    env = {"DATABRICKS_HOST": "dbc-123.cloud.databricks.com", "DATABRICKS_CLIENT_ID": "cid", "DATABRICKS_CLIENT_SECRET": "sec"}
    assert tools.ai_search_credentials(env)["workspace_url"] == "https://dbc-123.cloud.databricks.com"


# --- Nov 2 review: SQL literals, history masking ----------------------------------------------------------

def test_sql_literal_escapes_quotes_and_backslashes():
    assert tools.sql_literal("O'Neil\\") == "'O''Neil\\\\'"
    assert tools.sql_literal(date(2024, 3, 5)) == "DATE '2024-03-05'"
    assert tools.sql_literal(None) == "NULL" and tools.sql_literal(True) == "TRUE" and tools.sql_literal(3) == "3"


def test_search_history_evidence_masks_outcomes_assigned_after_the_as_of_year():
    hit = {"chunk_id": "nco:1:0", "project_id": "P176543", "source_type": "nco", "section": "lessons", "text": "x",
           "outcome": "Highly Unsatisfactory", "outcome_score": 1, "successful": False, "rating_evaluation_fy": 2025, "evaluation_fy": 2025}
    index = FakeIndex([hit])
    masked = tools.search_history_evidence(index, "q", "P176543", as_of_date=date(2023, 6, 30))
    assert masked.ok and masked.rows[0]["outcome"] == "unknown" and masked.rows[0]["successful"] == "unknown"
    unmasked = tools.search_history_evidence(index, "q", "P176543", as_of_date=date(2025, 10, 1))
    assert unmasked.rows[0]["outcome"] == "Highly Unsatisfactory"


# --- Nov 2 review: rules that had no test ------------------------------------------------------------------

def test_procurement_profile_cutoff_is_inclusive_and_ids_are_quoted():
    runner = FakeRunner()
    tools.procurement_profile(runner, ["P000001", "P000002"], as_of_date=date(2021, 1, 1))
    statement = runner.statements[-1]
    assert "signing_date <= DATE '2021-01-01'" in statement and "'P000001'" in statement and "'P000002'" in statement
    runner2 = FakeRunner()
    tools.procurement_profile(runner2, ["P000001"])
    assert "signing_date" not in runner2.statements[-1] or "<=" not in runner2.statements[-1].split("signing_date")[-1][:4]


def test_find_related_projects_passes_the_as_of_fy_sentinel():
    runner = FakeRunner()
    tools.find_related_projects(runner, "NP", "Water", as_of_fy=2020)
    assert runner.statements[-1] == "SELECT * FROM find_related_projects('NP', 'Water', 2020)"
    tools.find_related_projects(runner, "NP")
    assert runner.statements[-1] == "SELECT * FROM find_related_projects('NP', NULL, 0)"


def test_merge_balanced_interleaves_dedupes_and_counts_projects():
    good = [{"chunk_id": "a", "project_id": "P1"}, {"chunk_id": "b", "project_id": "P1"}, {"chunk_id": "c", "project_id": "P2"}]
    bad = [{"chunk_id": "d", "project_id": "P3"}, {"chunk_id": "a", "project_id": "P1"}]
    merged = tools.merge_balanced(good, bad)
    assert [r["chunk_id"] for r in merged["rows"]] == ["a", "d", "b", "c"]
    assert merged["projects_successful"] == 2 and merged["projects_unsuccessful"] == 2 and merged["projects_total"] == 3
