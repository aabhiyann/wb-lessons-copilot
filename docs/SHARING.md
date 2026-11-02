# Before the repository link is shared (step 6 of Abhiyan's Nov 2 brief)

Checked on Nov 2, 2026, on the full git history (106-plus commits), without pushing anything.

## Secrets

- **Tracked files:** nothing named like a secret (`.env`, `*.env`, `.databrickscfg`, credentials, keys, tokens) has
  ever been tracked. `data/`, `.env`, `*.env`, `.venv/`, `mlruns/`, `mlflow.db` and `TECHNICAL_PROPOSAL.html` are
  ignored (`git check-ignore` confirms each).
- **History scan:** `git log -p --all` grepped for Databricks token shapes (`dapi…`, `dose…`, `dsa…`), `DATABRICKS_TOKEN=`
  with a value, inline client secrets and JWT-shaped strings: 0 matches.
- **One file was tracked once and then ignored:** `mlflow.db`, a local MLflow SQLite database created by the tests,
  added with the phase 04 commit and ignored in the next commit. The tracked version holds an empty schema (0 runs),
  so it carries no data; it stays in the history unless you rewrite it, which is your call and not needed for safety.
- **Identifiers that are not secrets and stay in the repo:** the workspace URL, the app URL, the app's service
  principal id, the warehouse id, the experiment ids, the Volume paths. They identify your Free Edition workspace; the
  grants that matter are listed in `scripts/grant_app_sp.sh` and need your account to run.

## A fresh clone works from the README

`git clone` into a clean folder, `python3 -m venv .venv`, the README's install line
(`pip install -r requirements.txt requests pandas openpyxl pytest`), then `pytest tests`: **181 passed** in 16 s, with no
Databricks access (every test uses fakes). Running the notebooks, the eval or the app needs the workspace and the
profile described in the README.

## Result files a reader can open

The eval results the documents quote were in `data/logs/`, which is ignored. Copies now live in `eval/results/`
(1.4 MB: the four results files of runs 2, 4, 5 and 6, the second-judge and citation-support files, the ISR run
output, the listing check, the thin and out-of-scope logs, the three timed Nepal runs) and the documents point there.
The frozen synthesize inputs (4.1 MB) and the HTTP cache stay out of the repo; the frozen inputs are on the Volume
under `eval/frozen/`.

## What is left, and whose it is

1. **A licence.** There is no `LICENSE` file. The README says the code is a personal, non-commercial project and lists
   the data licences (CC BY 4.0 for the IEG and Finances One datasets). Pick one for the code before sharing (MIT or
   Apache-2.0 are the usual choices for a portfolio repository; the data terms are already stated). Yours.
2. **Decide whether the two hand-check sheets and the reference checklist go public as they are.** They carry your
   name as the person who confirms; they are empty of scores today. Fine to share, but say so in the README if you
   share before scoring.
3. **The README's first screenshot and the demo GIF** show the Nov 2 morning layout; the hero was retaken after the
   summary-first change, the GIF was not. Optional.
4. Nothing else blocks sharing: no secrets, tests pass from a clean clone, the documents cite files that are in the repo.
