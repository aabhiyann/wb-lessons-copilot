#!/usr/bin/env zsh
# Give the deployed app's service principal what it needs to run the agent. Abhiyan runs this once
# (PLAN.md): the coding assistant's auto-mode classifier refuses any permission grant, in SQL or CLI form.
# Everything here is additive; nothing is revoked. Safe to re-run.
set -euo pipefail
export DATABRICKS_CONFIG_PROFILE="${DATABRICKS_CONFIG_PROFILE:-wb}"

SP="07bfbd2f-4120-4ec7-9f31-239e52d227b5"            # app-3dfwmg wb-lessons-copilot
EXPERIMENT_ID="2934270219236835"                       # /Users/<your-email>/wb-lessons-experiment
APP_URL="https://wb-lessons-copilot-<org-id>.aws.databricksapps.com"

echo "1/4 catalog + schema privileges"
databricks grants update catalog workspace \
  --json "{\"changes\":[{\"principal\":\"$SP\",\"add\":[\"USE_CATALOG\"]}]}" >/dev/null
databricks grants update schema workspace.wb_lessons \
  --json "{\"changes\":[{\"principal\":\"$SP\",\"add\":[\"USE_SCHEMA\",\"SELECT\",\"EXECUTE\",\"READ_VOLUME\"]}]}" >/dev/null

echo "2/4 CAN_QUERY on the chat and embedding endpoints"
for endpoint in databricks-gpt-oss-120b databricks-gte-large-en; do
  databricks serving-endpoints update-permissions "$endpoint" \
    --json "{\"access_control_list\":[{\"service_principal_name\":\"$SP\",\"permission_level\":\"CAN_QUERY\"}]}" >/dev/null
done

echo "3/4 CAN_EDIT on the MLflow experiment (so app traces land there)"
databricks experiments update-permissions "$EXPERIMENT_ID" \
  --json "{\"access_control_list\":[{\"service_principal_name\":\"$SP\",\"permission_level\":\"CAN_EDIT\"}]}" >/dev/null

echo "4/4 check: /api/filters through the deployed app (expect JSON, not a 502)"
curl -s -H "Authorization: Bearer $(databricks auth token | jq -r .access_token)" "$APP_URL/api/filters" | head -c 300
echo
