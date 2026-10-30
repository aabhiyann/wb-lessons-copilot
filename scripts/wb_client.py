"""Shared HTTP helper for every laptop download script (phase 01).

# Plan
1. One `requests.Session` with retries and exponential backoff on 429/5xx, a 30 s timeout and a
   short delay before every live call. World Bank APIs are shared public infrastructure.
2. An on-disk cache in data/cache/ (outside data/raw/, so it is never uploaded) keyed by the full
   URL. Re-running a script after a crash re-reads from disk instead of hitting the API again.
3. Every live call is logged: URL, status, bytes, seconds. Cache hits are logged too, marked.
4. Small shared helpers the scripts and tests use: Finances One paging, WDS document listing,
   flattening the Projects API dict, per-source manifests.

Usage from a script:
    from scripts.wb_client import fetch_json, fetch_text, iter_finances_one, wds_documents
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "data" / "raw"       # everything here is uploaded to the Volume
CACHE_DIR = REPO_ROOT / "data" / "cache"   # never uploaded

PROJECTS_API = "https://search.worldbank.org/api/v2/projects"
WDS_API = "https://search.worldbank.org/api/v3/wds"
FINANCES_ONE_API = "https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice"

# Exact docty strings, confirmed in preflight (docs/DATA_SOURCES.md section 4) and by listing
# P176543's documents (restructuring papers are filed as "Project Paper").
DOCTY_ICR = "Implementation Completion and Results Report"
DOCTY_ICR_REVIEW = "Implementation Completion Report Review"
DOCTY_ISR = "Implementation Status and Results Report"
DOCTY_PROJECT_PAPER = "Project Paper"
DOCTY_CANCELLED = "Note on Cancelled Operation"

DELAY_SECONDS = 0.6     # between live calls; the prompt asks for 0.5 to 1 s
TIMEOUT_SECONDS = 30
USER_AGENT = "wb-lessons-copilot (non-commercial research; <your-email>)"

log = logging.getLogger("wb_client")


def configure_logging(level: int = logging.INFO) -> None:
    """Call once from each script's main(). One line per HTTP call is the whole point."""
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")


def make_session() -> requests.Session:
    """Retries 429/5xx with exponential backoff (1, 2, 4, 8 s), then raises."""
    retry = Retry(total=4, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=("GET",), respect_retry_after_header=True)
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = USER_AGENT
    return session


SESSION = make_session()
_last_call_at = 0.0


def full_url(url: str, params: dict | None) -> str:
    """The URL as actually requested; also the cache key. Params are sorted so order doesn't matter."""
    if not params:
        return url
    return f"{url}?{urlencode(sorted(params.items()))}"


def cache_path(url: str, suffix: str) -> Path:
    digest = hashlib.sha256(url.encode()).hexdigest()[:20]
    return CACHE_DIR / f"{digest}{suffix}"


def _polite_wait() -> None:
    """Sleep so that live calls are at least DELAY_SECONDS apart, however fast the loop runs."""
    global _last_call_at
    elapsed = time.monotonic() - _last_call_at
    if elapsed < DELAY_SECONDS:
        time.sleep(DELAY_SECONDS - elapsed)
    _last_call_at = time.monotonic()


def fetch_bytes(url: str, params: dict | None = None, *, suffix: str = ".bin", cache: bool = True) -> bytes:
    """GET with cache. Raises requests.HTTPError after the retries are exhausted.

    `cache=False` is for downloads whose final destination already acts as the cache (document
    text and PDFs saved under data/raw/), so they aren't stored twice.
    """
    requested = full_url(url, params)
    path = cache_path(requested, suffix)
    if cache and path.exists():
        body = path.read_bytes()
        log.info("CACHE %s (%s bytes)", requested, f"{len(body):,}")
        return body
    _polite_wait()
    started = time.monotonic()
    response = SESSION.get(requested, timeout=TIMEOUT_SECONDS)
    seconds = time.monotonic() - started
    log.info("GET %s -> %s %s bytes %.2fs", requested, response.status_code, f"{len(response.content):,}", seconds)
    response.raise_for_status()
    if cache:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    return response.content


def fetch_text(url: str, params: dict | None = None, *, cache: bool = True) -> str:
    # WDS txturl files are UTF-8 with occasional stray bytes; don't let one of them kill a run.
    return fetch_bytes(url, params, suffix=".txt", cache=cache).decode("utf-8", errors="replace")


def fetch_json(url: str, params: dict | None = None, *, cache: bool = True):
    return json.loads(fetch_bytes(url, params, suffix=".json", cache=cache))


# ---------------------------------------------------------------------------------------------
# Source-specific helpers (pure where possible, so tests can cover them without the network)
# ---------------------------------------------------------------------------------------------

def flatten_projects(page: dict) -> list[dict]:
    """The Projects API returns `projects` as a dict keyed by ID. Return one dict per project,
    with the key copied into `id` in case the field list left it out."""
    projects = []
    for project_id, project in page.get("projects", {}).items():
        project = dict(project)
        project.setdefault("id", project_id)
        projects.append(project)
    return projects


def wds_documents(page: dict) -> list[dict]:
    """WDS v3 returns `documents` as a dict keyed like 'D29336934' plus a 'facets' entry. Skip it."""
    return [doc for key, doc in page.get("documents", {}).items() if key != "facets"]


def iter_finances_one(dataset_id: str, resource_id: str, *, page_size: int = 1000) -> Iterator[dict]:
    """Page a Finances One resource with top/skip until `count` rows have been seen (max 1,000 per call)."""
    skip = 0
    total = None
    while total is None or skip < total:
        page = fetch_json(FINANCES_ONE_API, {"datasetId": dataset_id, "resourceId": resource_id,
                                             "type": "json", "top": page_size, "skip": skip})
        total = int(page["count"])
        rows = page.get("data") or []
        if not rows:
            break   # defensive: the API said more rows exist but returned none
        yield from rows
        skip += len(rows)


def write_jsonl(path: Path, rows: Iterator[dict] | list[dict]) -> int:
    """Write one JSON object per line (UTF-8, no ASCII escaping so text stays readable). Returns the count."""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            count += 1
    return count


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_source_manifest(source_dir: Path, **facts) -> Path:
    """Each script records what it produced in <source>/_manifest.json; scripts/manifest.py
    gathers them into data/raw/MANIFEST.json. Paths are stored relative to the repo root."""
    source_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"downloaded_at": utc_now(), **facts}
    path = source_dir / "_manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log.info("manifest written: %s", path.relative_to(REPO_ROOT))
    return path


def relative(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))
