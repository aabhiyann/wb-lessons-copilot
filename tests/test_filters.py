"""Filter normalization against gold_filter_values rows (src/agent/filters.py)."""

from src.agent.filters import FilterValues, normalize_filters

ROWS = [
    {"field": "global_practice", "value": "Water", "label": "Water", "n_projects": 500},
    {"field": "global_practice", "value": "Farming and Agribusiness", "label": "Farming and Agribusiness", "n_projects": 600},
    {"field": "global_practice", "value": "Digital & AI", "label": "Digital & AI", "n_projects": 60},
    {"field": "region", "value": "South Asia", "label": "South Asia", "n_projects": 1000},
    {"field": "region", "value": "East Asia and Pacific", "label": "East Asia and Pacific", "n_projects": 2000},
    {"field": "country", "value": "NP", "label": "Nepal", "n_projects": 80},
    {"field": "country", "value": "IN", "label": "India", "n_projects": 400},
    {"field": "country", "value": "VN", "label": "Vietnam", "n_projects": 200},
    {"field": "instrument", "value": "IPF", "label": "IPF", "n_projects": 9000},
    {"field": "instrument", "value": "DPF", "label": "DPF", "n_projects": 1500},
]
VALUES = FilterValues(ROWS)


def test_old_gp_name_maps_to_current_one():
    result = normalize_filters({"global_practice": "Agriculture and Food"}, VALUES)
    assert result.filters == {"global_practice": "Farming and Agribusiness"} and result.in_scope


def test_country_name_or_iso2_gives_iso2():
    assert normalize_filters({"country": "Nepal"}, VALUES).filters == {"country_iso2": "NP"}
    assert normalize_filters({"country": "np"}, VALUES).filters == {"country_iso2": "NP"}
    assert normalize_filters({"country_iso2": "IN"}, VALUES).filters == {"country_iso2": "IN"}
    assert normalize_filters({"country": "Republic of India"}, VALUES).filters == {"country_iso2": "IN"}


def test_region_and_instrument_aliases():
    result = normalize_filters({"region": "SAR", "instrument": "investment project financing"}, VALUES)
    assert result.filters == {"region": "South Asia", "instrument": "IPF"}


def test_unknown_values_are_reported_not_guessed():
    result = normalize_filters({"global_practice": "Space Exploration", "country": "Atlantis"}, VALUES)
    assert result.filters == {} and result.unmatched == {"global_practice": "Space Exploration", "country": "Atlantis"}
    assert result.in_scope is False


def test_empty_values_are_ignored():
    assert normalize_filters({"region": "", "country": None}, VALUES).filters == {}
    assert normalize_filters(None, VALUES).filters == {}


def test_digital_matches_by_substring():
    assert normalize_filters({"global_practice": "digital"}, VALUES).filters == {"global_practice": "Digital & AI"}
