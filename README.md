# LabGuide

A local-first C programming workspace with versioned code, sandboxed execution,
independent verification, and evidence-grounded AI tutoring.

LabGuide brings the full practice loop into one place: read a course exercise,
write C code in an editor, run it against public tests inside a locked-down
container, ask for a hint that cites the actual course materials and run output,
and finish with an independent verification pass that checks work the student
never sees. Every save is an immutable version, so every result, hint, and
verification verdict is tied to the exact code that produced it.

## Highlights

- **Versioned workspace** — each save is an immutable code version; runs,
  hints, and verdicts belong to a version and are never overwritten by newer
  edits. Refreshing restores the session, code, history, and pending requests.
- **Restricted execution** — code is compiled and tested in a pinned C17
  container with no network, a read-only root filesystem, a non-root user, and
  limits on CPU, memory, processes, output, and wall time.
- **Evidence-grounded tutoring** — a LangGraph agent can call only two tools:
  retrieval over the current course version and public tests for the current
  code version. Answers cite the retrieved sections and the observed run
  failures; private verification inputs and reference answers never reach the
  model.
- **Independent verification** — deterministic teacher-side graders check
  hidden cases and return only a summary to the student. Passing public tests
  and passing verification are deliberately different states.
- **Course authoring and review** — maintainers import a course package, run a
  private regression, publish an immutable snapshotted version, trigger
  background indexing, and roll back to an earlier version when needed.
- **Hybrid retrieval** — BM25 for Chinese terms and code identifiers combined
  with NVIDIA embeddings through pgvector, with course-version filtering and
  rank fusion. Keyword search stays available if indexing fails.
- **Local multi-provider gateway** — a backend-only gateway with request
  budgets, per-provider health and cooldowns, deduplication, replay records,
  and pinned providers for tool-using turns. Keys never reach the browser.
- **Built-in evaluation** — a frozen 12-family / 60-case corpus with
  independent oracles, probe coverage, hint-ablation configurations, and
  replay tooling.
- **Feedback and recommendations** — students can flag a weak hint; teachers
  reply and review; concept labels on exercise versions drive recommendations
  only after the current code passes verification.

## Architecture

One FastAPI application owns identity, permissions, versions, and task
records. Four independent worker processes (execution, agent, course
regression, and public indexing) share the same business modules and
PostgreSQL database. The agent is advanced by a worker, not inside a waiting
HTTP request.

```mermaid
flowchart LR
  UI[React student and teacher pages] --> API[FastAPI: identity, permissions, versions]
  API --> DB[(PostgreSQL: business state and tasks)]
  DB <--> W[Workers: execution / agent / regression / index]
  W --> A[LangGraph tutoring agent]
  A --> R[Course-version retrieval]
  R <--> V[(pgvector sections and query cache)]
  A --> N[Local LLM gateway: budget, health, dedup]
  N --> NV[NVIDIA endpoints]
  W --> C[Pinned C17 compile/execute container]
  W --> G[Private regression and independent grader]
  G --> C
```

More detail: [system overview](docs/architecture/system-overview.md) and
[state and API contract](docs/architecture/state-and-api.md).

## Quick start

Prerequisites:

- Docker Desktop with `docker compose`
- Python 3.13
- Node 24.11.1 and npm 11.19.1

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
cd apps/web && npm ci --ignore-scripts && cd ../..
cp .env.example .env   # add your model provider key for AI features
```

Start the stack:

```sh
.venv/bin/python deploy/start_local.py
```

The launcher prepares database credentials under the git-ignored `.local/`,
starts PostgreSQL, applies migrations, imports the sample course, prepares
agent checkpoints and index jobs, then runs the API on
<http://127.0.0.1:8000>, the web app on <http://127.0.0.1:5180>, and the four
workers. `Ctrl+C` stops the processes started in that session and preserves the
database. See [local setup](docs/guides/local-setup.md) for first-time details.

## Configuration

All runtime settings live in a local, git-ignored `.env` file on the backend.
Copy [`.env.example`](.env.example) to start:

| Variable | Purpose |
| --- | --- |
| `LABGUIDE_DB_HOST`, `LABGUIDE_DB_PORT` | Local PostgreSQL connection. |
| `NVIDIA_API_KEY` | Key for the chat and embedding endpoints. |
| `NVIDIA_MODEL` | Chat model identifier. |
| `LABGUIDE_MODEL_MAX_CALLS` | Shared daily request cap (default 200). |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | Optional candidate providers. |
| `LABGUIDE_GOOGLE_FREE_TIER_CONFIRMED`, `LABGUIDE_GROQ_FREE_TIER_CONFIRMED` | Enable a reviewed candidate provider. |

Keys are read only by backend processes and are never sent to the browser,
written into prompts, or committed. Student accounts are capped at 15 model
requests per UTC day; local development and teachers share the configured
daily budget. See the [NVIDIA guide](docs/guides/nvidia.md) and the
[multi-provider gateway guide](docs/guides/llm-gateway.md).

## Verification

```sh
.venv/bin/python -m pytest -q                          # offline suite, no database
.venv/bin/python deploy/prepare_local_database.py
docker compose up -d --wait db
PYTHONPATH=services/api/src .venv/bin/python deploy/prepare_test_database.py
LABGUIDE_DB_NAME=labguide_test .venv/bin/python -m pytest -q services/api/integration_tests
.venv/bin/python deploy/pull_runner_image.py
.venv/bin/python -m pytest -q services/runner/tests
cd apps/web && npm ci && npm run build
```

The offline suite spends no model budget. The CI workflow in
[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs the offline tests
and frontend build, then a PostgreSQL-backed integration suite and the
container runner tests. Verification scripts write report files locally under
`docs/reports/` and `docs/development/`; both directories are git-ignored.
Stop the local database when finished with `docker compose down`; the data
volume is preserved.

## Repository layout

| Directory | Responsibility |
| --- | --- |
| `apps/web` | React/TypeScript/Vite UI for students, history, accounts, and maintainers. Holds no model keys or private answers. |
| `services/api` | FastAPI application, migrations, permissions, retrieval, hinting, and evaluation summaries. |
| `services/runner` | Worker entry point, execution protocol, and sandboxed container runner. |
| `data/sample_courses` | Self-authored, student-visible course with exercises, materials, and public tests. |
| `data/teacher_examples` | Teacher import example containing a private reference; never served to students. |
| `evals` | Frozen corpus, independent oracles, probe coverage, and hint-ablation tooling. |
| `deploy` | Local launcher, database bootstrap, backups, image tooling, and verification scripts. |
| `docs` | Architecture, decision records, guides, and evaluation documentation. |

## Documentation

| Goal | Document |
| --- | --- |
| How the pieces fit together | [System overview](docs/architecture/system-overview.md), [state and API contract](docs/architecture/state-and-api.md), [first exercise](docs/architecture/first-exercise.md), [workspace design](docs/architecture/workspace-design.md) |
| Why key decisions were made | [Architecture decision records](docs/decisions/) — foundation, PostgreSQL and migrations, sessions and versions, durable execution and agent, versioned retrieval and providers, evidence boundaries, concept recommendations, project context and the gateway |
| Use the workspace | [Student guide](docs/guides/student.md), [teacher guide](docs/guides/teacher.md), [AI project context](docs/guides/ai-project-context.md) |
| Operate and evaluate | [Local setup](docs/guides/local-setup.md), [evaluation guide](docs/guides/evaluation.md), [backup and restore](docs/guides/backup.md), [demo script](docs/guides/demo.md), [code reading map](docs/guides/code-reading.md) |

## Design notes

- **Local by design.** The API and UI bind to `127.0.0.1` and the schema uses
  a separate admin role for migrations and a restricted application role at
  runtime. It is a single-machine workspace, not a multi-tenant hosted
  service.
- **Reviewed execution.** Only source fingerprints approved by a local
  maintainer for a specific course version are executed. The container is
  appropriate for this controlled local flow; production-grade host isolation
  for arbitrary public code is a separate deployment concern.
- **Honest evidence.** Passing public tests or retrieving a correct citation
  does not by itself prove a diagnosis is right. Verification is deterministic
  and independent; hint quality is reviewed separately. The B0–B3 prompt
  configurations in `evals/` are development tooling for observing hint
  behavior, not a benchmark score.

## License

The code in this repository is released under the [MIT License](LICENSE). The
self-authored evaluation corpus is marked CC0-1.0 in its manifest. Third-party
software and model endpoints remain subject to their own licenses and terms.
