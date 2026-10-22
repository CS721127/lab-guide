# LabGuide

An executable AI learning platform for project-based programming education.
LabGuide is planned to combine course retrieval, a tool-using agent, isolated
compilation and testing, progressive hints, and persistent learning evidence.

**Status: P1.3 local save/restore workflow verified on Mac.** The React page can
start an exercise, edit code, save immutable versions and restore them. FastAPI
and PostgreSQL handle duplicate requests, concurrent edits and transaction
rollback. Execution, AI hints and independent grading are still pending.
Remote deployment is deferred at the user's request.

## Run locally on Mac

With Docker Desktop running and dependencies installed:

```sh
cd /path/to/LabGuide
.venv/bin/python deploy/start_local.py
```

Open [the working learning workspace](http://127.0.0.1:5180/). The launcher starts
the database, applies migrations, checks the sample course and starts API/web.
`Ctrl+C` stops those API/web processes and preserves database data. See the
[Mac walkthrough (中文)](docs/development/local-mac.md) for first installation,
save states, conflict handling and validation commands. This is a loopback-only,
single-user development app; keep external access disabled.

## Start here

- [Original project plan v1.0](docs/reference/LabGuide_Project_Plan_v1.0.md)
- [Implementation order](tasks/plan.md) and [current tasks](tasks/todo.md)
- [Step-by-step development record](docs/development/2026-10-21.md)
- [Database implementation walkthrough (中文)](docs/development/2026-10-22.md)
- [Local sessions and version decisions](docs/decisions/0003-local-sessions-and-code-versions.md)
- [Environment record](docs/development/environment.md)
- [Portfolio evidence](docs/portfolio.md)
- [Workspace design and rationale](docs/architecture/workspace-design.md)
- [View the workspace sketch](http://127.0.0.1:8765/docs/architecture/workspace-sketch.html)
  (while the local preview service is running)

The canonical project directory is `/path/to/LabGuide`.
The separate `Documents/ChatGPT/LabGuide` folder is not the source repository.

## First learning scenario

A learner writes a C program that counts lines in a text file, runs public tests,
asks for a hint grounded in course materials and execution evidence, edits the
code, and verifies the new version. Results must stay attached to the version
that was actually tested. Public test success alone does not complete the task.

## Repository map

| Directory | Responsibility | Implementation status |
| --- | --- | --- |
| `apps/web` | React and TypeScript learning workspace | Working exercise/edit/save/restore flow; run/AI controls pending |
| `services/api` | FastAPI sessions, workspaces and job API | Health/readiness, exercise snapshots, sessions and immutable saves verified; jobs planned |
| `services/runner` | Independent worker and execution client | Planned |
| `packages/course_schema` | Readable versioned course convention | First convention written |
| `data/sample_courses` | Original student-visible material and tasks | First course authored |
| `evals` | Evaluation cases and independent grading | Development fixture checks only |
| `experiments` | B0–B3 comparisons, configurations and results | Planned |
| `docs` | Architecture, decisions, learning log and evidence | Started |
| `deploy` | Database and Linux execution infrastructure | Local PostgreSQL verified; Linux runner planned |

## Development

Using Python 3.13 and a C compiler, install the tested dependency versions and
check the developer-owned exercise fixtures:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pytest evals/test_first_exercise.py -q
```

These checks compile only the reviewed reference/bug examples. There is no
student code execution service yet. Each increment receives a separate Git
commit after its relevant behavior checks pass.

Start the implemented API:

```sh
.venv/bin/python -m uvicorn labguide_api.main:app \
  --app-dir services/api/src --host 127.0.0.1 --port 8000
```

Visit [API health](http://127.0.0.1:8000/health). It reports API liveness only.
Run all current behavior checks with `.venv/bin/python -m pytest -q`.

For database setup, follow [the local database instructions](deploy/README.md).
Once it is started and migrated, [API readiness](http://127.0.0.1:8000/ready)
checks the application database connection and required business tables. Live
database checks run explicitly:

```sh
.venv/bin/python -m pytest services/api/integration_tests -q
```

To reopen the sketch locally:

```sh
.venv/bin/python -m http.server 8765 --bind 127.0.0.1
```

The sketch is a design artifact, not the React application or execution service.

Next: [durable execution jobs](docs/development/next-step.md).

## Evidence and release boundaries

The project plan describes intended capabilities and targets. It does not report
achieved accuracy, real users or learning improvements. Store real failures and
raw measurements alongside successful examples. Teacher answers and hidden
grading data must never enter student bundles or student retrieval indexes.

Untrusted code execution requires a separately validated Linux isolation
environment. A local compiler or ordinary development container does not meet
that release gate. See the project plan, sections 8 and 14.

## License and hosting

No distribution license or remote repository has been selected yet. All new
sample course content will be authored for this project; third-party sources
must retain attribution and usage terms.
