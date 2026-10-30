"""Filter validation against `gold_filter_values` (phase 04).

The agent's `understand` step may only choose values that exist in the data. This module turns a loose
filter dict ({"country": "Nepal", "global_practice": "Agriculture and Food"}) into the exact stored values
({"country_iso2": "NP", "global_practice": "Farming and Agribusiness"}) and reports what it couldn't map.
Pure Python over a list of rows, so tests need no database.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.etl.clean import current_global_practice

FIELDS = ("global_practice", "region", "country", "instrument")

# Common ways a user names an instrument; ratings use IPF / DPF / PforR.
INSTRUMENT_ALIASES = {
    "ipf": "IPF", "investment project financing": "IPF", "investment": "IPF", "sil": "IPF",
    "dpf": "DPF", "development policy financing": "DPF", "development policy": "DPF", "dpl": "DPF", "budget support": "DPF",
    "pforr": "PforR", "program-for-results": "PforR", "program for results": "PforR", "p4r": "PforR",
}
REGION_ALIASES = {
    "sar": "South Asia", "south asia": "South Asia",
    "eap": "East Asia and Pacific", "east asia": "East Asia and Pacific", "pacific": "East Asia and Pacific",
    "eca": "Europe and Central Asia", "lac": "Latin America and Caribbean", "latin america": "Latin America and Caribbean",
    "mena": "Middle East, North Africa, Afghanistan, and Pakistan", "middle east": "Middle East, North Africa, Afghanistan, and Pakistan",
    "afe": "Eastern and Southern Africa", "afw": "Western and Central Africa",
    "east africa": "Eastern and Southern Africa", "west africa": "Western and Central Africa",
}


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


@dataclass
class FilterValues:
    """In-memory copy of gold_filter_values: rows of {field, value, label, n_projects}."""
    rows: list[dict]
    by_field: dict[str, dict[str, dict]] = field(init=False)
    country_by_name: dict[str, str] = field(init=False)

    def __post_init__(self):
        self.by_field = {f: {} for f in FIELDS}
        self.country_by_name = {}
        for row in self.rows:
            self.by_field.setdefault(row["field"], {})[row["value"]] = row
            if row["field"] == "country":
                self.country_by_name[_key(row["label"])] = row["value"]
                self.country_by_name[_key(row["value"])] = row["value"]

    def allowed(self, field_name: str) -> list[str]:
        return sorted(self.by_field.get(field_name, {}))

    def match_global_practice(self, text: str | None) -> str | None:
        if not text:
            return None
        candidate = current_global_practice(text)
        if candidate in self.by_field["global_practice"]:
            return candidate
        key = _key(text)
        for value in self.by_field["global_practice"]:
            if _key(value) == key or key in _key(value) or _key(value) in key:
                return value
        return None

    def match_region(self, text: str | None) -> str | None:
        if not text:
            return None
        if text in self.by_field["region"]:
            return text
        key = _key(text)
        if key in REGION_ALIASES and REGION_ALIASES[key] in self.by_field["region"]:
            return REGION_ALIASES[key]
        for value in self.by_field["region"]:
            if _key(value) == key or key in _key(value):
                return value
        return None

    def match_country(self, text: str | None) -> str | None:
        """Accepts an ISO2 code or a country name; returns the ISO2 code."""
        if not text:
            return None
        code = str(text).strip().upper()
        if len(code) == 2 and code in self.by_field["country"]:
            return code
        key = _key(text)
        if key in self.country_by_name:
            return self.country_by_name[key]
        # 'Republic of India' / 'Viet Nam' style variants: match on the longest shared word
        for name, iso2 in self.country_by_name.items():
            if len(name) > 3 and (key in name or name in key):
                return iso2
        return None

    def match_instrument(self, text: str | None) -> str | None:
        if not text:
            return None
        if text in self.by_field["instrument"]:
            return text
        mapped = INSTRUMENT_ALIASES.get(_key(text))
        return mapped if mapped in self.by_field["instrument"] else None


@dataclass
class NormalizedFilters:
    filters: dict            # exact stored values: global_practice, region, country_iso2, instrument (only those set)
    unmatched: dict          # input values that mapped to nothing, per field
    in_scope: bool           # at least a Global Practice is set


def normalize_filters(raw: dict | None, values: FilterValues) -> NormalizedFilters:
    """Map user/LLM filter text to allowed values. Unknown values are reported, never guessed."""
    raw = raw or {}
    out, unmatched = {}, {}
    mapping = {
        "global_practice": ("global_practice", values.match_global_practice),
        "region": ("region", values.match_region),
        "country": ("country_iso2", values.match_country),
        "country_iso2": ("country_iso2", values.match_country),
        "instrument": ("instrument", values.match_instrument),
    }
    for key, (target, matcher) in mapping.items():
        if raw.get(key) in (None, "", []):
            continue
        matched = matcher(raw[key])
        if matched is None:
            unmatched[key] = raw[key]
        else:
            out[target] = matched
    return NormalizedFilters(filters=out, unmatched=unmatched, in_scope="global_practice" in out)
