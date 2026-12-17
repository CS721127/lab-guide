# Running LabGuide locally

This is a macOS-first local development setup. It needs no school account and no
cloud server. Model-based features require an API key in a local, git-ignored
`.env` on the backend. From a fresh checkout, install dependencies once:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
cd apps/web
npm ci --ignore-scripts
```

This release was validated with Python 3.13, Node 24.11.1 and npm 11.19.1. The
frontend dependency tree, including transitive packages, is pinned in
`apps/web/package-lock.json`. Install scripts are disabled by default.

## Start the services

Open Docker Desktop, then run from the repository root:

```sh
.venv/bin/python deploy/start_local.py
```

The launcher prepares configuration, starts the database, applies migrations,
checks the course and LangGraph checkpoints, queues public-index jobs if needed,
then starts the API (port 8000), the web app (port 5180) and four independent
workers: execution, agent, course regression and index. Re-importing the same
course does not duplicate data; publishing a changed version with the same
version number is refused and asks for a new version. If a port is in use, the
launcher explains why and never terminates an unrelated process to take it.

Keep the terminal open. `Ctrl+C` stops the web app, API and workers started in
that session; the database and its volume are preserved.

Open <http://127.0.0.1:5180/>. API documentation is at
<http://127.0.0.1:8000/docs>; process liveness is `/health`, and the database and
required business table check is `/ready`. The API and workers use a restricted
application database account; migrations use a separate admin account.

## Understanding save states

| Message | Meaning and action |
| --- | --- |
| Unsaved | The editor differs from the database version — click Save. |
| Version N saved | Committed to the database; reopening the current URL restores it. |
| Pending / retry same save | The response was lost or the service failed. The page keeps the request ID, so retrying will not create a duplicate version. |
| Another page saved a newer version | The overwrite is blocked. Your draft stays in the editor; compare with the saved version, then continue and save again. |

The browser also makes a best-effort copy of the draft for the current tab, but
private browsing, cleared storage or disabled storage can make it unrecoverable.
Only "saved successfully" means the data reached PostgreSQL. There is no timed
auto-save. A leave-page prompt reminds you about an unsaved draft or pending
request when the browser allows it.

The session ID in the URL restores an exercise; it is not a login credential.
You can try it as a single local user or create a student account to isolate
records. The teacher role is created by a local maintenance script. Both the API
and UI bind to `127.0.0.1`; arbitrary public code execution is not enabled.

## Verify the installation

```sh
.venv/bin/python -m pytest -q
PYTHONPATH=services/api/src .venv/bin/python deploy/prepare_test_database.py
LABGUIDE_DB_NAME=labguide_test .venv/bin/python -m pytest services/api/integration_tests -q
.venv/bin/python -m pytest services/runner/tests -q
cd apps/web && npm run build
```

Offline tests need no database. Integration tests must use the `labguide_test`
database so that a running worker cannot claim a test task. Container tests run
only fixed development probes. The frontend build type-checks and produces
assets; it does not mean the app is deployed. Ordinary checks spend no real model
budget. See the [student guide](student.md) and [teacher guide](teacher.md) for
the full workflow.
