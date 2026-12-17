# LabGuide

A local-first C programming workspace: read a course, save versions of your code,
run it in a restricted container, get hints grounded in actual evidence, and pass
an independent verification check.

> **Scope of this release.** LabGuide is a working local development prototype,
> not a published service. It runs on macOS with Docker Desktop and a local
> PostgreSQL database. Model calls use a provider's official free endpoint and
> are gated by a project-wide daily budget. Public cloud deployment, production
> sandbox isolation (Linux/gVisor), real-volunteer studies and formal evaluation
> results are deliberately deferred and are **not** claimed here.

## Quick start

With Docker Desktop running and dependencies installed:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python deploy/start_local.py
```

Then open <http://127.0.0.1:5180/>. The launcher preserves existing data, applies
new migrations, and starts the API, the web app and the independent workers.
`Ctrl+C` stops only the current processes; the database is left intact. See
[Installation and local setup](docs/guides/local-setup.md) for a first-time setup.

Model keys belong **only** in a local, git-ignored `.env` on the backend. They are
never sent to the browser, committed, or written into prompts. Chat and embedding
requests share one self-imposed development budget of 200 requests per UTC day;
students are capped at 15. The counter is a local policy, not a provider billing
query. See the [NVIDIA guide](docs/guides/nvidia.md) and the
[multi-provider gateway guide](docs/guides/llm-gateway.md).

## Documentation

| Goal | Document |
| --- | --- |
| How the pieces fit together | [System overview](docs/architecture/system-overview.md), [state and API contract](docs/architecture/state-and-api.md), [first exercise](docs/architecture/first-exercise.md), [workspace design](docs/architecture/workspace-design.md) |
| Why key decisions were made | [Architecture decision records](docs/decisions/) — background tasks, version-bound retrieval, evidence boundaries, project context and the local gateway |
| Use the workspace | [Student guide](docs/guides/student.md), [teacher guide](docs/guides/teacher.md), [AI project context](docs/guides/ai-project-context.md) |
| Operate and evaluate | [Evaluation guide](docs/guides/evaluation.md), [backup and restore](docs/guides/backup.md), [demo script](docs/guides/demo.md), [code reading map](docs/guides/code-reading.md) |
| Evidence and limits | [Evaluation corpus and reproduciblity](docs/guides/evaluation.md), [execution environments](docs/architecture/execution-environment-candidates.md) |

## Repository layout

| Directory | Responsibility |
| --- | --- |
| `apps/web` | Student, history, account and teacher UI. Holds no model keys or private answers. |
| `services/api` | Identity, course versions, workspace saves, task state, hints, retrieval and permissions. |
| `services/runner` | Four independent background roles: execution, agent, course regression and public indexing. |
| `data/sample_courses` | Self-authored, student-visible public course. |
| `data/teacher_examples` | Teacher import example containing a private reference; not served to the frontend. |
| `evals` | Frozen 12-family / 60-case corpus, independent oracles and hint-ablation prototypes. |
| `deploy` | Local launcher, database, image, backup and failure-drill tooling. |
| `docs` | Architecture, decisions, guides and evaluation material. |

## Verification

```sh
.venv/bin/python -m pytest -q
PYTHONPATH=services/api/src .venv/bin/python deploy/prepare_test_database.py
LABGUIDE_DB_NAME=labguide_test .venv/bin/python -m pytest -q services/api/integration_tests
.venv/bin/python -m pytest -q services/runner/tests
cd apps/web && npm ci && npm run build
```

The offline suite does not spend real model budget. The CI workflow in
`.github/workflows/ci.yml` runs the offline tests, a PostgreSQL-backed integration
suite, container tests and the frontend build. Report files produced by the
verification scripts are written locally under `docs/reports/` and are git-ignored;
they are not part of this repository.

## Evidence boundaries

Please read claims in this project carefully:

- A normal Docker container is **not** production-grade isolation for arbitrary
  public code. Only reviewed source fingerprints are executed here; changes
  require a local maintainer to re-review.
- Passing public tests or matching citation IDs does **not** prove a diagnosis is
  correct. The B0–B3 prompt configurations are development prototypes for
  observation, not a complete repeated experiment.
- Formal system comparisons, independent human quality grading, 3–5 real
  volunteer sessions and a recorded demo remain outstanding. Synthetic or
  scripted sessions do not substitute for them, and no learning-gain figure is
  reported.

## Licensing and attribution

The self-authored evaluation corpus is marked CC0-1.0 in its manifest. Third-party
software and model endpoints remain subject to their own licenses and terms. This
repository does not yet declare an overall distribution license; add one before
publication if you intend to redistribute the code.
