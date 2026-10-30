"""Preflight Part A: check the World Bank APIs and the IEG lessons file from the laptop.

# Plan
1. One shared HTTP session (retries with backoff, timeout, short delay between calls) and a
   tiny disk cache in data/preflight/, so re-running doesn't hit the APIs again.
2. One function per check. Each prints what it saw and returns a small dict of facts.
3. All facts go to data/preflight/summary.json, which docs/PREFLIGHT.md is written from.

Run:   .venv/bin/python scripts/verify_apis.py            (all checks)
       .venv/bin/python scripts/verify_apis.py wds icr    (only some checks)
       add --refresh to ignore the cache.
Needs: requests, pandas, openpyxl (pip install -e ".[scripts]").
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

REPO_ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT_DIR = REPO_ROOT / "data" / "preflight"  # outside data/raw/, so never uploaded
LESSONS_DIR = REPO_ROOT / "data" / "raw" / "lessons"

PROJECTS_API = "https://search.worldbank.org/api/v2/projects"
WDS_V3 = "https://search.worldbank.org/api/v3/wds"
WDS_V2 = "https://search.worldbank.org/api/v2/wds"
FINANCES_ONE = "https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice"

# Exact docty strings, confirmed from the WDS facet call (see check_wds_doctypes).
ICR = "Implementation Completion and Results Report"
ICR_REVIEW = "Implementation Completion Report Review"

# Global Practices in scope for completion-document text (DATA_SOURCES.md "Scope for the build").
# The Bank renamed GPs: DS00053 (as of Oct 2026) uses the new names, the lessons file mixes old and
# new. So each scope GP lists every name we've seen for it.
SCOPE_GPS = {
    "Water": ("Water",),
    "Agriculture": ("Agriculture and Food", "Farming and Agribusiness"),
    "Digital": ("Digital Development", "Digital & AI"),
}
SCOPE_MIN_EVALUATION_FY = 2015

DELAY_SECONDS = 0.5   # be polite: World Bank APIs are shared public infrastructure
TIMEOUT_SECONDS = 30
REFRESH = "--refresh" in sys.argv


def make_session() -> requests.Session:
    """Session that retries transient failures (429/5xx) with exponential backoff."""
    retry = Retry(total=4, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=("GET",))
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = "wb-lessons-copilot preflight (non-commercial research)"
    return session


SESSION = make_session()


def cache_path(url: str, params: dict, suffix: str) -> Path:
    key = hashlib.sha256((url + "?" + urlencode(sorted(params.items()))).encode()).hexdigest()[:16]
    return PREFLIGHT_DIR / "raw" / f"{key}{suffix}"


def fetch(url: str, params: dict | None = None, *, as_json: bool = True):
    """GET with cache. Returns parsed JSON (or text). Raises on HTTP errors after retries."""
    params = params or {}
    path = cache_path(url, params, ".json" if as_json else ".txt")
    if path.exists() and not REFRESH:
        text = path.read_text(encoding="utf-8")
    else:
        time.sleep(DELAY_SECONDS)
        response = SESSION.get(url, params=params, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        text = response.text
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return json.loads(text) if as_json else text


def full_url(url: str, params: dict) -> str:
    return f"{url}?{urlencode(params)}"


def header(title: str) -> None:
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")


# ---------------------------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------------------------

PROJECT_FIELDS = ("id,project_name,pdo,project_abstract,sector,mjsector_namecode,theme_list,countrycode,"
                  "regionname,lendinginstr,totalcommamt,boardapprovaldate,closingdate,status")


def check_project_fields(project_ids=("P123513", "P176543", "P160274")) -> dict:
    """Which of the requested fields come back non-empty for a few known projects."""
    header("1. Projects API: field availability for single projects")
    requested = PROJECT_FIELDS.split(",")
    result = {}
    for project_id in project_ids:
        params = {"format": "json", "id": project_id, "fl": PROJECT_FIELDS}
        project = fetch(PROJECTS_API, params)["projects"].get(project_id, {})
        present = [f for f in requested if project.get(f) not in (None, "", [], {})]
        missing = [f for f in requested if f not in present]
        print(f"{project_id}: non-empty={present}\n{'':9}missing/empty={missing}")
        result[project_id] = {"present": present, "missing": missing}
    return result


def check_closed_water_projects() -> dict:
    """Find a filter that returns closed water projects; print the URL that worked."""
    header("2. Projects API: a page of 5 closed Water projects")
    params = {"format": "json", "rows": 5, "status_exact": "Closed",
              "mjsector_exact": "Water, Sanitation and Waste Management",
              "fl": "id,project_name,closingdate,mjsector_namecode"}
    data = fetch(PROJECTS_API, params)
    print("URL:", full_url(PROJECTS_API, params))
    print("total matching:", data["total"])
    for project_id, project in data["projects"].items():
        sectors = sorted({s["name"] for s in project.get("mjsector_namecode", [])})
        print(f"  {project_id}  {project['project_name'][:60]!r}  major sectors={sectors}")
    # mjsector_exact matches a project if ANY of its sectors is Water, so multi-sector DPFs show up.
    return {"url": full_url(PROJECTS_API, params), "total": int(data["total"])}


def facet_items(facet: dict) -> list[tuple[str, int]]:
    return [(item["name"], int(item["count"])) for item in facet.values()]


def check_wds_doctypes() -> dict:
    """Exact document-type strings and counts for completion/review/appraisal documents."""
    header("3. Documents API (WDS): document-type strings")
    params = {"format": "json", "rows": 0, "fct": "docty_exact,majdocty_exact"}
    version = "v3"
    try:
        data = fetch(WDS_V3, params)
    except requests.RequestException as error:
        print("v3 failed:", error, "-> trying v2")
        version, data = "v2", fetch(WDS_V2, params)
    # v3 nests facets inside "documents" (next to the documents themselves), not at the top level.
    facets = data["documents"]["facets"]
    print(f"WDS {version} OK, total documents: {data['total']}")
    keywords = ("Completion", "ICR", "Review", "Appraisal", "Implementation Status", "Cancel")
    result = {"version": version, "total_documents": int(data["total"]), "doctypes": {}}
    for facet_name, facet in facets.items():
        items = facet_items(facet)
        print(f"{facet_name}: {len(items)} values returned (the facet list is capped, so rarer types are missing)")
        for name, count in items:
            if facet_name == "majdocty_exact" or any(k in name for k in keywords):
                print(f"  {count:>8,}  {name}")
                result["doctypes"][f"{facet_name}:{name}"] = count
    # The cancellation note is too rare to appear in the capped facet list, so count it directly.
    cancelled = fetch(WDS_V3, {"format": "json", "rows": 0, "docty_exact": "Note on Cancelled Operation"})
    print(f"  {int(cancelled['total']):>8,}  Note on Cancelled Operation (direct docty_exact query)")
    result["doctypes"]["docty_exact:Note on Cancelled Operation"] = int(cancelled["total"])
    return result


def wds_documents(data: dict) -> list[dict]:
    """WDS returns documents as a dict keyed by 'D<id>' plus a 'facets' entry to skip."""
    return [doc for key, doc in data["documents"].items() if key != "facets"]


def check_icr_text(project_id: str = "P123513") -> dict:
    """List a closed project's ICR / ICR Review documents and fetch the first txturl."""
    header(f"4. ICR / ICR Review documents and full text for {project_id}")
    params = {"format": "json", "rows": 20, "proid": project_id, "docty_exact": f"{ICR}^{ICR_REVIEW}",
              "fl": "id,display_title,docdt,docty,projectid,pdfurl,txturl"}
    docs = wds_documents(fetch(WDS_V3, params))
    for doc in docs:
        print(f"  {doc['docdt'][:10]}  {doc['docty']:<45}  {doc['display_title'][:50]!r}")
    result = {"project_id": project_id, "documents": len(docs), "text": {}}
    for doc in docs:
        url = doc.get("txturl")
        try:
            text = fetch(url, as_json=False)
        except (requests.RequestException, TypeError) as error:
            print(f"txturl failed for {doc['docty']}: {error}\n  pdfurl: {doc.get('pdfurl')}")
            result["text"][doc["docty"]] = {"ok": False, "error": str(error), "pdfurl": doc.get("pdfurl")}
            continue
        print(f"\n--- {doc['docty']}: txturl OK, {len(text):,} characters. First 1,500:\n")
        print(text[:1500])
        result["text"][doc["docty"]] = {"ok": True, "length": len(text), "url": url}
    return result


def fetch_finances_one(dataset_id: str, resource_id: str, top: int, skip: int = 0) -> dict:
    params = {"datasetId": dataset_id, "resourceId": resource_id, "type": "json", "top": top, "skip": skip}
    return fetch(FINANCES_ONE, params)


def fetch_all_ratings() -> list[dict]:
    """All of DS00053 (about 13 calls of 1,000 rows; the API caps a page at 1,000)."""
    first = fetch_finances_one("DS00053", "RS00055", 1000, 0)
    rows = list(first["data"])
    while len(rows) < first["count"]:
        page = fetch_finances_one("DS00053", "RS00055", 1000, len(rows))["data"]
        if not page:
            break
        rows.extend(page)
    return rows


def check_ieg_ratings() -> dict:
    """DS00053 columns and the exact outcome strings."""
    header("5. Finances One DS00053 (IEG ratings)")
    small = fetch_finances_one("DS00053", "RS00055", 5)
    columns = sorted(small["data"][0].keys())
    print(f"reported row count: {small['count']:,}")
    print("columns:", columns)
    page = fetch_finances_one("DS00053", "RS00055", 1000)["data"]
    print("outcome values in first 1,000 rows:", dict(Counter(r.get("outcome") for r in page).most_common()))
    rows = fetch_all_ratings()
    outcomes = Counter(r.get("outcome") for r in rows)
    print(f"outcome values in all {len(rows):,} rows:", dict(outcomes.most_common()))
    print("evaluation_type:", dict(Counter(r.get("evaluation_type") for r in rows).most_common()))
    print("as_of_date:", dict(Counter(r.get("as_of_date") for r in rows).most_common(3)))
    print("evaluation_fy python types:", dict(Counter(type(r.get("evaluation_fy")).__name__ for r in rows)))
    return {"count": small["count"], "rows_fetched": len(rows), "columns": columns,
            "outcomes": dict(outcomes.most_common()),
            "global_practices": dict(Counter(r.get("global_practice") for r in rows).most_common())}


def check_lessons_file() -> dict:
    """Open the IEG lessons file: sheets, columns, row count, 3 sample rows."""
    header("6. IEG lessons file")
    files = sorted(LESSONS_DIR.glob("*.xlsx")) + sorted(LESSONS_DIR.glob("*.csv"))
    if not files:
        print(f"No lessons file in {LESSONS_DIR}")
        return {"present": False}
    path = files[-1]
    print("file:", path.relative_to(REPO_ROOT))
    if path.suffix == ".xlsx":
        sheets = pd.read_excel(path, sheet_name=None)
        for name, sheet in sheets.items():
            print(f"sheet {name!r}: {len(sheet):,} rows x {len(sheet.columns)} columns")
        sheet_name, frame = max(sheets.items(), key=lambda item: len(item[1]))
    else:
        sheet_name, frame = None, pd.read_csv(path)
    print(f"\nusing sheet {sheet_name!r}\ncolumns: {list(frame.columns)}\nrows: {len(frame):,}")
    id_column = next((c for c in frame.columns if "project" in str(c).lower() and "id" in str(c).lower()), None)
    if id_column:
        print(f"distinct {id_column}: {frame[id_column].nunique():,} (rows per project tells us lesson vs project grain)")
    with pd.option_context("display.max_colwidth", 120, "display.width", 200):
        print("\n3 sample rows:")
        for _, row in frame.head(3).iterrows():
            print(json.dumps({k: str(v)[:200] for k, v in row.items()}, indent=2, ensure_ascii=False))
    return {"present": True, "file": path.name, "sheets": {n: len(s) for n, s in sheets.items()} if path.suffix == ".xlsx" else None,
            "sheet_used": sheet_name, "columns": [str(c) for c in frame.columns], "rows": len(frame),
            "distinct_projects": int(frame[id_column].nunique()) if id_column else None,
            "id_column": id_column}


def check_contracts_coverage(pages: int = 4, page_size: int = 500) -> dict:
    """DS00005 sample: review_type split, contract sizes, contracts per project (D21, D25)."""
    header(f"7. Finances One DS00005 (contract awards): {pages} pages of {page_size} spread across the dataset")
    total = fetch_finances_one("DS00005", "RS00005", 1)["count"]
    # The API returns rows in signing-date order, so the first 2,000 rows all come from late 2019.
    # Pages at evenly spaced offsets give a sample across the whole period instead.
    offsets = [int(total * i / pages) for i in range(pages)]
    rows: list[dict] = []
    for offset in offsets:
        rows.extend(fetch_finances_one("DS00005", "RS00005", page_size, offset)["data"])
    frame = pd.DataFrame(rows)
    print(f"reported row count: {total:,}; fetched {len(frame):,} at offsets {offsets}")
    print("columns:", sorted(frame.columns))
    review = frame["review_type"].value_counts(dropna=False)
    print("\nreview_type split:\n" + review.to_string())
    amounts = pd.to_numeric(frame["supplier_contract_amount_usd"], errors="coerce")
    print("\nsupplier_contract_amount_usd quantiles:")
    print(amounts.quantile([0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]).round(0).to_string())
    bands = pd.cut(amounts, [-1, 10_000, 100_000, 1_000_000, 10_000_000, float("inf")],
                   labels=["<=10k", "10k-100k", "100k-1M", "1M-10M", ">10M"]).value_counts().sort_index()
    print("\namount bands:\n" + bands.to_string())
    per_project = frame.groupby("project_id").size()
    print(f"\nprojects in sample: {per_project.size:,}; contracts per project: "
          f"median {per_project.median():.0f}, mean {per_project.mean():.1f}, max {per_project.max()}")
    print("procurement_method (top 8):\n" + frame["procurement_method"].value_counts().head(8).to_string())
    # Dates come as '01-Aug-2019' strings, which sort wrongly as text; parse before taking min/max.
    signed = pd.to_datetime(frame["contract_signing_date"], format="%d-%b-%Y", errors="coerce")
    print(f"contract_signing_date range: {signed.min():%Y-%m-%d} to {signed.max():%Y-%m-%d} "
          f"(unparseable: {signed.isna().sum()})")
    print("contracts by signing year:", signed.dt.year.value_counts().sort_index().to_dict())
    # A sample ordered by the API isn't random; note it so nobody reads these as population shares.
    return {"reported_rows": total, "sample_rows": len(frame),
            "review_type": {str(k): int(v) for k, v in review.items()},
            "amount_quantiles": {str(k): float(v) for k, v in amounts.quantile([0.1, 0.25, 0.5, 0.75, 0.9]).items()},
            "amount_bands": {str(k): int(v) for k, v in bands.items()},
            "projects": int(per_project.size), "contracts_per_project_median": float(per_project.median())}


def chunks(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def check_scope_counts(batch_size: int = 40) -> dict:
    """How many in-scope projects have an ICR / ICR Review document (sizes phase 01's download)."""
    header(f"8. In-scope document counts (GPs {list(SCOPE_GPS)}, evaluation FY >= {SCOPE_MIN_EVALUATION_FY})")
    ratings = fetch_all_ratings()
    gp_to_scope = {name: scope for scope, names in SCOPE_GPS.items() for name in names}
    in_scope: dict[str, list[str]] = {}
    recent_without_gp = 0
    for row in ratings:
        # evaluation_fy comes back as a string in DS00053.
        if int(row.get("evaluation_fy") or 0) < SCOPE_MIN_EVALUATION_FY:
            continue
        gp = row.get("global_practice") or ""
        if not gp:
            recent_without_gp += 1
        elif gp in gp_to_scope:
            in_scope.setdefault(gp_to_scope[gp], []).append(row["project_id"])
    print(f"rows evaluated FY{SCOPE_MIN_EVALUATION_FY}+ with no global_practice (can't be scoped by GP): {recent_without_gp:,}")
    result = {"_recent_rows_without_gp": recent_without_gp}
    for gp, project_ids in sorted(in_scope.items()):
        project_ids = sorted(set(project_ids))
        docs_by_type: Counter = Counter()
        projects_with: dict[str, set] = {ICR: set(), ICR_REVIEW: set()}
        # proid accepts several IDs joined with '^', so ~40 projects per call keeps this to a few dozen calls.
        for batch in chunks(project_ids, batch_size):
            params = {"format": "json", "rows": 500, "proid": "^".join(batch),
                      "docty_exact": f"{ICR}^{ICR_REVIEW}", "fl": "id,docty,projectid"}
            data = fetch(WDS_V3, params)
            if int(data["total"]) > 500:
                print(f"  warning: batch returned {data['total']} docs, more than one page; counts are low")
            for doc in wds_documents(data):
                docs_by_type[doc["docty"]] += 1
                ids = doc["projectid"] if isinstance(doc["projectid"], list) else [doc["projectid"]]
                projects_with.setdefault(doc["docty"], set()).update(i for i in ids if i in batch)
        print(f"\n{gp}: {len(project_ids):,} rated projects")
        for docty in (ICR, ICR_REVIEW):
            print(f"  {docty:<45} documents={docs_by_type[docty]:>5,}  projects with one={len(projects_with[docty]):>5,}")
        result[gp] = {"rated_projects": len(project_ids),
                      "documents": {k: int(v) for k, v in docs_by_type.items()},
                      "projects_with_doc": {k: len(v) for k, v in projects_with.items()}}
    total_docs = sum(sum(v["documents"].values()) for k, v in result.items() if not k.startswith("_"))
    print(f"\nTotal ICR + ICR Review documents in scope: {total_docs:,} (threshold in D11: about 1,500)")
    result["_total_documents"] = total_docs
    return result


CHECKS = {
    "fields": check_project_fields,
    "water": check_closed_water_projects,
    "wds": check_wds_doctypes,
    "icr": check_icr_text,
    "ratings": check_ieg_ratings,
    "lessons": check_lessons_file,
    "contracts": check_contracts_coverage,
    "scope": check_scope_counts,
}


def main() -> None:
    selected = [a for a in sys.argv[1:] if not a.startswith("--")] or list(CHECKS)
    summary_path = PREFLIGHT_DIR / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    for name in selected:
        try:
            summary[name] = {"ok": True, **CHECKS[name]()}
        except Exception as error:  # keep going: one failing API shouldn't hide the others' results
            print(f"\nCHECK {name} FAILED: {type(error).__name__}: {error}")
            summary[name] = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    PREFLIGHT_DIR.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nSummary written to {summary_path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
