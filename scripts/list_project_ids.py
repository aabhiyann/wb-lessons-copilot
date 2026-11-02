"""Completeness check of the projects download (step 4 of Abhiyan's Nov 2 brief): one more polite, cached listing
pass in a deterministic order (sorted by id), ids only, compared with data/raw/projects/projects.jsonl.

    .venv/bin/python scripts/list_project_ids.py

Prints how many ids the API lists, how many the download holds, which ids are missing, whether P511767 is one, and
which missing ids would matter for the demo: IEG-rated ones (comparables) and ones with contract awards (benchmark).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from wb_client import configure_logging, fetch_json  # noqa: E402

API_V3 = "https://search.worldbank.org/api/v3/projects"
API_V2 = "https://search.worldbank.org/api/v2/projects"
PAGE = 500


def list_ids(api: str) -> list[str]:
    ids: list[str] = []
    offset = 0
    while True:
        page = fetch_json(api, {"format": "json", "rows": PAGE, "os": offset, "fl": "id", "srt": "id", "order": "asc"})
        projects = page.get("projects") or {}
        if not projects:
            break
        ids += [p.get("id") or k for k, p in projects.items()]
        offset += len(projects)
    return ids


def main() -> None:
    configure_logging()
    downloaded = {json.loads(l)["id"] for l in (REPO / "data" / "raw" / "projects" / "projects.jsonl").read_text().splitlines() if l.strip()}
    out = {"downloaded": len(downloaded)}
    for name, api in (("v2", API_V2), ("v3", API_V3)):
        listed = list_ids(api)
        unique = set(listed)
        missing = sorted(unique - downloaded)
        extra = sorted(downloaded - unique)
        out[name] = {"listed": len(listed), "unique": len(unique), "missing_from_download": len(missing), "in_download_not_listed": len(extra),
                     "P511767_listed": "P511767" in unique, "P511767_missing": "P511767" in missing, "missing_ids": missing}
    # which missing ids would matter: IEG-rated (comparables) or with contract awards (benchmark cohort)
    rated: dict[str, dict] = {}
    ratings_path = REPO / "data" / "raw" / "ratings" / "ieg_ratings.jsonl"
    if ratings_path.exists():
        for line in ratings_path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                rated[row.get("project_id") or row.get("Project ID") or ""] = row
    contracts_ids: set[str] = set()
    contracts_path = REPO / "data" / "raw" / "contracts" / "contract_awards.jsonl"
    if contracts_path.exists():
        for line in contracts_path.read_text().splitlines():
            if line.strip():
                contracts_ids.add(json.loads(line).get("project_id") or "")
    union_missing = sorted(set(out["v2"]["missing_ids"]) | set(out["v3"]["missing_ids"]))
    out["missing_rated"] = {pid: {k: rated[pid].get(k) for k in ("project_name", "global_practice", "wb_region", "country", "outcome", "evaluation_fy", "lending_instrument_type")} for pid in union_missing if pid in rated}
    out["missing_with_contracts"] = [pid for pid in union_missing if pid in contracts_ids]
    out["rated_total"] = len(rated)
    (REPO / "data" / "logs" / "project_listing_check.json").write_text(json.dumps(out, indent=1))
    summary = {k: v for k, v in out.items() if k not in ("missing_rated",)}
    for name in ("v2", "v3"):
        summary[name] = {k: v for k, v in out[name].items() if k != "missing_ids"}
    summary["missing_rated_n"] = len(out["missing_rated"])
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
