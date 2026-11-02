#!/usr/bin/env zsh
# Demo morning (docs/PLAN.md, Thursday): bring the app up, confirm it answers, warm the model and the index with
# the demo query, print the URL. Safe to run twice. Takes two to four minutes.
set -euo pipefail
export DATABRICKS_CONFIG_PROFILE="${DATABRICKS_CONFIG_PROFILE:-wb}"
APP=wb-lessons-copilot
URL=https://wb-lessons-copilot-<org-id>.aws.databricksapps.com
SRC=/Workspace/Users/<your-email>/wb-lessons-copilot

echo "1/5 sync the repo to the workspace (no-op when nothing changed)"
databricks sync . "$SRC" >/dev/null 2>&1 | tail -0 || true

echo "2/5 start or redeploy the app (Free Edition stops it 24 h after the last start)"
state=$(databricks apps get "$APP" -o json | jq -r '.compute_status.state')
if [ "$state" != "ACTIVE" ]; then
  databricks apps start "$APP" >/dev/null
fi
databricks apps deploy "$APP" --source-code-path "$SRC" --mode SNAPSHOT -o json | jq -r '"   deploy: " + .status.state + " (" + .status.message + ")"'

echo "3/5 wait until the app reports RUNNING"
for i in $(seq 1 30); do
  st=$(databricks apps get "$APP" -o json | jq -r '.app_status.state')
  [ "$st" = "RUNNING" ] && break
  sleep 10
done
echo "   app_status: $st"

echo "4/5 health and filters (the service principal's grants)"
TOK=$(databricks auth token | jq -r .access_token)
curl -s -H "Authorization: Bearer $TOK" "$URL/api/health" | jq -c '{ok, agent_mode, static_built}'
curl -s -o /dev/null -w "   /api/filters HTTP %{http_code}\n" -H "Authorization: Bearer $TOK" "$URL/api/filters"

echo "5/5 warm run of the demo query (about a minute; nothing else may use the model endpoint now)"
curl -s -N --max-time 300 -H "Authorization: Bearer $TOK" -H "Content-Type: application/json" -X POST "$URL/api/ask" \
  -d '{"description":"Nepal Digital Transformation project: upgrade the government data centre and build a government cloud, strengthen cybersecurity (a security operations centre and a cyber response centre), modernise the national ID system and link it to an integrated social protection registry, and deliver digital public services. IPF, about USD 50 million IDA with USD 40 million ADB co-financing; no connectivity component. Follows the Digital Nepal Acceleration project P176543 (USD 140 million, broadband, cancelled).","related_project_ids":["P176543"],"as_of_date":"2025-10-01"}' \
  | grep -A1 '^event: result' | tail -1 | cut -c7- | jq -r '"   findings: " + (.findings|length|tostring) + ", coverage: " + .coverage + ", first draft passed: " + (.verification.first_draft_passed|tostring)'

echo
echo "Open in Brave and run the preset once more while sharing the screen: $URL"
