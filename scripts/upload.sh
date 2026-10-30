#!/usr/bin/env bash
# Upload data/raw/ to the Volume workspace.wb_lessons.raw (docs/ARCHITECTURE.md "Naming").
# Only data/raw/ goes up: the HTTP cache (data/cache/) and preflight files (data/preflight/) stay local.
# Usage: scripts/upload.sh            (from the repo root; needs the Databricks CLI profile "wb")
set -euo pipefail
cd "$(dirname "$0")/.."

PROFILE="${DATABRICKS_CONFIG_PROFILE:-wb}"
VOLUME="dbfs:/Volumes/workspace/wb_lessons/raw"

if [ ! -f data/raw/MANIFEST.json ]; then
  echo "data/raw/MANIFEST.json missing: run scripts/manifest.py first" >&2
  exit 1
fi

echo "Uploading data/raw/ ($(du -sh data/raw | cut -f1)) to $VOLUME with profile $PROFILE"
databricks fs cp -r data/raw "$VOLUME/" --overwrite --profile "$PROFILE"
echo "Done. Listing:"
databricks fs ls "$VOLUME/" --profile "$PROFILE"
# upload reference/ too (03b reads it from the Volume)
databricks fs cp -r reference "$VOLUME/reference/" --overwrite --profile "$PROFILE"
# eval sets (06_eval reads them from the Volume)
databricks fs cp eval/design_queries.jsonl "$VOLUME/eval/design_queries.jsonl" --overwrite --profile "$PROFILE"
databricks fs cp eval/backtest.jsonl "$VOLUME/eval/backtest.jsonl" --overwrite --profile "$PROFILE"
