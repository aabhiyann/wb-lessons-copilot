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

echo "2/4 serving endpoints: nothing to grant"
# databricks-gpt-oss-120b and databricks-gte-large-en are pay-per-token foundation model endpoints. They have
# no permission object (the API answers "not a valid Inference Endpoint ID"), so every workspace principal can
# query them. Observed Nov 1 when the first version of this script tried update-permissions on them.

echo "3/4 CAN_EDIT on the MLflow experiment (so app traces land there)"
databricks experiments update-permissions "$EXPERIMENT_ID" \
  --json "{\"access_control_list\":[{\"service_principal_name\":\"$SP\",\"permission_level\":\"CAN_EDIT\"}]}" >/dev/null

echo "4/4 check: /api/filters through the deployed app (expect JSON, not a 502)"
curl -s -H "Authorization: Bearer $(databricks auth token | jq -r .access_token)" "$APP_URL/api/filters" | head -c 300
echo

# ---- Nov 2: traces with spans from the deployed app (Abhiyan said yes to Unity Catalog trace storage) ----
# The original experiment already holds traces and cannot be linked to a UC location (the API refuses). A second
# experiment, /Users/<your-email>/wb-lessons-app-traces (id 1974738480414312), is linked to the
# tables workspace.wb_lessons.lessons_copilot_traces_* (created Nov 2; a laptop call's span landed there).
# The app's service principal needs CAN_EDIT on it, which this script cannot grant from the coding assistant:
TRACE_EXPERIMENT_ID="1974738480414312"
echo "5/5 CAN_EDIT on the UC-backed trace experiment $TRACE_EXPERIMENT_ID"
databricks experiments update-permissions "$TRACE_EXPERIMENT_ID" \
  --json "{\"access_control_list\":[{\"service_principal_name\":\"$SP\",\"permission_level\":\"CAN_EDIT\"}]}" >/dev/null
# Nov 2, 16:38: Abhiyan ran step 5. The app then failed to write spans for two reasons (D48): the tracking server
# writes the trace tables as the app's service principal, which needs MODIFY on each of them, and the MLflow 3.17.2
# UC exporter fails on multi-span uploads even from the laptop. Step 6 is the grant for a later attempt.
echo "6/6 MODIFY on the six Unity Catalog trace tables (the tracking server writes them as the app's principal)"
for t in otel_spans otel_logs otel_metrics otel_annotations trace_metadata trace_unified; do
  databricks grants update table "workspace.wb_lessons.lessons_copilot_traces_$t" \
    --json "{\"changes\":[{\"principal\":\"$SP\",\"add\":[\"SELECT\",\"MODIFY\"]}]}" >/dev/null
done
echo "   then: set WB_MLFLOW_EXPERIMENT in app.yaml to /Users/<your-email>/wb-lessons-app-traces,"
echo "   redeploy (scripts/demo_morning.sh), run one query, and check the trace has spans:"
echo "   MLFLOW_TRACING_SQL_WAREHOUSE_ID=d6ec87fe0ec1a87c .venv/bin/python -c \"import mlflow; mlflow.set_tracking_uri('databricks'); t=mlflow.get_trace('<trace id from the How-made panel>'); print(len(t.data.spans))\""
