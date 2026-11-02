# Build plan (demo-ready Thursday, November 5)

Each day ends with a **checkpoint**: you explain what was built and why, out loud or in writing,
without looking at the code. If you can't, that part isn't done yet. Prompts live in `prompts/`.

| Day | Goal | Prompts | Checkpoint (you can explain...) |
|---|---|---|---|
| **Fri Oct 30** | Send the email. **Milestone 0:** CLI authenticated, a model endpoint answering, a World Bank API call working, a SQL query running, and the hello-world app deployed. Download the IEG lessons file. Confirm the 4 Nepal ISR ratings by hand. | 00, 07 step 0, start 01 | which model, whether notebooks can reach the APIs, which AI Functions work, and why each matters |
| **Sat Oct 31** | ✅ *Done Fri evening: all data downloaded and uploaded, bronze/silver/gold built (DATA_NOTES.md).* All data downloaded and uploaded (including ISRs for the history projects). Bronze, silver, gold tables. Evening: proposal skeleton (08b part 1: headings, Built/Prototype/Proposed markers, and the Proposed sections, which don't depend on results). | 01, 02, 08b part 1 | the medallion layers, cleaning rules, how tables join |
| **Sun Nov 1** | ✅ *Done Oct 30–31: chunk table and index built (43,418 rows, D34 approved), ISR extraction 20/20 on the reference set, change events; D17 still provisional until Abhiyan verifies the reference ISRs against the PDFs.* Chunking and the AI Search index, then ISR extraction + validation + change events (**gate tonight**, D17). | 03, 03b | the extraction schema, how you know it's accurate, why change detection is code |
| **Mon Nov 2** | ✅ *Done Oct 30–31: four UC functions, agent graph with tracing, six live examples (DATA_NOTES), benchmark GP fallback (D41).* SQL tools (including procurement profile and the time-to-contract benchmark) and the agent graph (history and procurement nodes) with tracing. | 04, 05 | each node, stop conditions, verify loop, censoring in the benchmark, observed vs documented vs interpretation |
| **Tue Nov 3** | ⏳ *Oct 31: first eval run exposed a judge bug and verifier false positives (both fixed); rerun in progress. App redeployed with the real agent; blocked on the service-principal grants below.* Evaluation (backtest, ablation, extraction accuracy, temporal check). App: React UI on the real agent. | 06, 07 | what the eval numbers mean; how a request flows browser to model and back |
| **Wed Nov 4** | Finish the proposal: fill Built sections with real numbers from eval, rubric self-check, export to PDF (morning). Polish, README, demo script (Nepal digital case), practice run. | 08b, 08 | each module of the proposal: what's built, what's designed, and why |
| **Thu Nov 5** | Redeploy the app in the morning (24-hour auto-stop). Rehearse. Email the reviewer that it's ready, with the proposal PDF attached and the repo link. | | |

Deliverables (confirmed with the Z2one contact): **a working demo and a written technical proposal.**

This is tight. If you're more than half a day behind at any checkpoint, use the cut list instead of
pushing the date.

## Protected core (the minimum demo; build this first, protect it above everything else)
1. A user describes a proposed World Bank project.
2. The agent finds comparable historical projects (SQL over real IEG ratings and project data).
3. It retrieves relevant lessons and completion-report evidence from Databricks.
4. The app shows procurement precedents and evidence-backed findings.
5. The user can inspect citations and the agent's trace.
6. The evaluation report shows what was tested and what failed.

The Nepal predecessor-history timeline is the main add-on, shown only if it passes its extraction gate (D17).

## Rules for every phase
- Read `docs/DECISIONS.md` before starting; add new decisions at the end.
- Real numbers only. If something wasn't measured, it isn't in the README.
- Commit after each working step with a clear message.

## Cut list (in this order, if behind)
1. Optional Genie Agent / AI/BI dashboard.
2. The LLM support check in verify (keep the deterministic citation check).
3. Map in React (keep the table).
4. ISR history beyond the Nepal and Samoa projects (keep those two).
5. Shrink completion-document text to ICR Review "Lessons" sections only.
6. Halve the hand-written eval set (keep the backtest).
Never cut: the citation check, the backtest, extraction accuracy on the reference ISRs, the trace panel, the technical proposal.

## App deploy and redeploy (Step 0 done Oct 30)
- **Milestone 0 verified Oct 30:** Abhiyan opened the app URL in Brave, clicked "Find lessons", and saw the five step
  events arrive one by one and the fake result render, so SSE streams through the Databricks Apps proxy.
- App `wb-lessons-copilot`, URL https://wb-lessons-copilot-<org-id>.aws.databricksapps.com
  (service principal `app-3dfwmg wb-lessons-copilot`, client id `07bfbd2f-4120-4ec7-9f31-239e52d227b5`).
- **Free Edition auto-stops the app 24 hours after each start/redeploy.** Redeploy on demo morning, then open it once.
- Redeploy (from the repo root, profile `wb`), three commands:
  `cd frontend && npm run build && cd ..` (writes `src/app/static/`)
  `databricks sync . /Workspace/Users/<your-email>/wb-lessons-copilot --profile wb`
  `databricks apps deploy wb-lessons-copilot --source-code-path /Workspace/Users/<your-email>/wb-lessons-copilot --mode SNAPSHOT --profile wb`
- **Permissions the app's service principal still needs (Abhiyan runs these; the coding assistant's auto-mode classifier
  refuses every permission grant, tried Oct 30 as SQL and Oct 31 as `databricks grants update`).**
  One command does all of them and runs the check at the end: `scripts/grant_app_sp.sh`. The same grants by hand:
  in a SQL editor, `GRANT USE CATALOG ON CATALOG workspace TO \`07bfbd2f-4120-4ec7-9f31-239e52d227b5\`;` and
  `GRANT USE SCHEMA, SELECT, EXECUTE, READ VOLUME ON SCHEMA workspace.wb_lessons TO \`07bfbd2f-4120-4ec7-9f31-239e52d227b5\`;`
  then CAN QUERY on the serving endpoints `databricks-gpt-oss-120b` and `databricks-gte-large-en` (Serving UI → Permissions),
  and CAN EDIT on the experiment `/Users/<your-email>/wb-lessons-experiment` (so traces land there).
  The AI Search index `gold_knowledge_chunks_index` is a Unity Catalog object under the same schema, so the schema
  SELECT grant covers it; if search still fails afterwards, grant SELECT on the index itself.
  Done on Oct 30: CAN USE on the warehouse `d6ec87fe0ec1a87c`.
  **Nov 1: catalog and schema grants done** (Abhiyan ran the script); the deployed app answers `/api/filters` and a
  full `/api/ask` run (7 verified findings, history, benchmark). The serving endpoints turned out to need no grant
  (pay-per-token endpoints have no permission object). **Still outstanding: CAN EDIT on the experiment**, so app
  traces are not stored yet; re-running the script does only that step plus the check.
  Check after granting (no browser sign-in needed):
  `curl -H "Authorization: Bearer $(databricks auth token --profile wb | jq -r .access_token)" https://wb-lessons-copilot-<org-id>.aws.databricksapps.com/api/filters | head -c 300`
  **Nov 2, traces with spans from the app (D48):** step 5 of the same script grants CAN_EDIT on the UC-backed experiment
  `wb-lessons-app-traces`; then point `WB_MLFLOW_EXPERIMENT` in `app.yaml` at it and redeploy. Until then the demo shows a notebook trace.
- If only compute stopped (no code change): `databricks apps start wb-lessons-copilot --profile wb`.
- Logs: `databricks apps logs wb-lessons-copilot --profile wb`. The whole repo is the app source
  (`app.yaml` + `requirements.txt` at the root), so `src/agent` imports work without a separate copy.

## Demo-day checklist
- [ ] App redeployed the same morning and opened once to warm it up: `scripts/demo_morning.sh` does the sync,
      start, deploy, health check and one warm run of the demo query (two to four minutes), then prints the URL
- [ ] No eval or notebook job running during the demo: the model endpoint's per-minute token limit is shared, and a
      running eval starved the app with HTTP 429 on Nov 1 (the client now retries after 20 s and 40 s, but a demo
      should not depend on that)
- [x] Nepal Digital Transformation query with as-of 2025 and related project P176543 works end to end
      (Nov 1 in Brave: 10 findings, timeline, benchmark; screenshots in docs/screenshots/). Since Nov 1 evening
      the form has a "Nepal digital transformation" preset that fills the description and the as-of date
      2025-10-01, and a box to type any project id; P176543 is still suggested automatically when named.
- [x] One agriculture or water query that works (the "Nepal rural water" preset: Nov 2 live, 8 findings, coverage supported, P143036 timeline with 18 reports), and one that triggers "evidence
      thin": lessons exist for every practice, so thin needs a date before the practice had rated projects. Verified
      Nov 1: Digital & AI, South Asia, Nepal, IPF with the as-of date set to 2008-06-30 gives 0 similar projects and
      the thin exit (`eval/results/deployed_ask_thin.txt`). Out of scope: ask for a poem (Nov 2 live: "Write me a poem about rivers." gives "Outside scope: not a project-design request" in about 5 s).
- [ ] Eval results table open in a tab
- [ ] One MLflow trace open to walk through (use a notebook or laptop trace: traces from the deployed app have no
      span data, see DATA_NOTES Nov 1)
- [ ] DECISIONS.md open for "why" questions
- [ ] Backup: screen recording of a full run in case the workspace is slow
