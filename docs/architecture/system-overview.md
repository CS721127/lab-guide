# Current system structure and reading path

Updated 2026-11-03. This describes the code as it exists now.

## Understanding the structure from one operation

The system is a modular monolith plus four kinds of independent background worker.
One FastAPI application handles identity, courses, workspaces and task endpoints;
execution, the agent, course regression and public indexing each run as separate
Python processes sharing the same business modules and PostgreSQL. There is one
tutoring agent; everything else is deterministic code.

The browser saves each edit as an immutable version. The API writes requests to the
database and a worker invokes a restricted container to compile and test; a result
belongs only to the version that produced it. LangGraph loads the applicable
materials and public evidence and generates layered guidance through a local
multi-provider gateway. An independent grader gives the student only a summary;
private inputs, outputs and the reference answer are not exposed to the hint model.
Project context and the gateway are covered in [ADR 0008](../decisions/0008-project-context-and-local-gateway.md).

```mermaid
flowchart LR
  UI[React student and teacher pages] --> API[FastAPI identity / permissions / versions]
  API --> DB[(PostgreSQL business state and tasks)]
  DB <--> W[Four independent workers: execution / agent / regression / index]
  W --> A[One LangGraph tutoring agent]
  A --> R[Course-version filtering and retrieval]
  R <--> V[(pgvector sections and query cache)]
  R --> E[NVIDIA text embeddings]
  A --> N[Local LLM gateway: budget / health / deduplication]
  N --> NV[NVIDIA, the existing local baseline]
  N -.candidates, pending configuration and review.-> GG[Google Gemini / Groq]
  A <--> P[(Native Postgres checkpoints)]
  W --> C[Pinned C17 compile / execute container]
  W --> G[Teacher private regression and independent grader]
  G --> C
```

## Folder responsibilities

| Location | What it owns | Why it is separate |
| --- | --- | --- |
| `apps/web` | Exercise, code, output, hints, history and teacher UI | The UI holds no model key and no verification answer |
| `services/api/src/labguide_api` | Parameters, identity, transactions, retrieval and hint endpoints | Permissions and versions are checked server-side |
| `services/api/migrations` | Ordered schema changes | Avoids ad-hoc table changes at startup |
| `services/runner` | Workers and the fixed execution protocol | API requests do not wait directly on a compiler |
| `data/sample_courses` | Self-authored, student-visible exercises, materials and public tests | A fixed version can be reviewed and published |
| `evals` | Dev/validation/test split, independent verification and failure cases | Reference answers stay out of student retrieval |
| `evals/run_ablation.py`, `evals/summarize.py` | B0–B3 hint ablation configurations and summary | Configurations isolate evidence factors rather than the full multi-turn product |
| `deploy` | Local launcher, images, migrations, backup and reproduction tools | Every action in one command is auditable and does not touch other projects |
| `docs/guides` | Instructions you can follow directly | Users need not read development notes to start |

## Data and permission boundaries

- React/TypeScript/Vite show only permitted content and hold no NVIDIA key, admin
  database password or hidden verification answer.
- FastAPI distinguishes student from teacher and checks ownership of every session,
  code version and teacher course package. This is an application-layer check; the
  project does not claim database RLS or a school tenant permission system.
- PostgreSQL stores immutable course/code snapshots, tasks, observation events,
  request-replay records and model budget; pgvector stores vectors of public
  sections. LangGraph checkpoints live in the `agent_state` schema of the same
  database.
- Published snapshots and private references/cases are separated by fields and
  route boundaries but remain in one database — not a physical split. Student
  indexes are built only from published public snapshots.
- The model can call only public tests and material retrieval for the currently
  saved version; it cannot specify host commands, arbitrary paths, private
  verification or database operations. Independent verification is deterministic
  code.
- Execution containers receive no model key or database credential, have no
  network, run as non-root with a read-only root filesystem, and are limited in
  memory/CPU/processes/output/time. Source approval is bound to a course version
  and SHA-256; a change requires re-review.

## Key trade-offs and current limits

One API plus a Postgres task tablekeeps transactions, replay and recovery easy to
audit; there is no Redis/Celery/Kubernetes. One main agent with deterministic tools
makes it easier to locate whether an error came from the model, materials, code or
execution service.

The four workers run as separate processes. In a real execution paired with a
30-second model stand-in wait, the compile/test finished in 2.954 seconds while the
model was still waiting. That observation proves scheduling independence, not
throughput. Although the code sits under the API package, the agent is advanced by
a worker, not inside an HTTP request waiting for a full turn.

BM25 handles Chinese terms and code identifiers; NVIDIA semantic vectors help with
different phrasings, and rank fusion does not naively add incomparable scores.
Publishing a course transaction queues an index job; the UI shows progress,
failures and explicit retry, and keyword search still works on failure. Long
sections are chunked at 6000 characters with 200-character overlap; chunks and jobs
carry an algorithm version so an upgrade never mixes stale section caches.

After the user explicitly authorised a higher development budget, chat and
embeddings share a self-imposed cap of 200 requests per UTC day. Actual calls still
go to two reviewed NVIDIA free endpoints. Google/Groq candidates have fixed
official endpoints but need free-account confirmation and human quality approval;
this release configured and integrated neither. Students are capped at 15/day,
while local development and teachers retain 200. Total HTTP deadlines are 90
seconds for chat and 45 for embeddings, so a stream of small chunks cannot hold a
worker indefinitely.

`gateway_calls` records logical requests; `model_requests` records each real send
and its provider; `provider_health` stores cooldown, auth-disable and observed
latency. 429 and clear service failures allow trying another provider; safety
refusals and unknown outcomes stop. Tool round-trips stay pinned to one provider.
Project notes are appended as revisions in `learning_events`; a submitted hint
pins the note as it was, and preparation records the exercise/code/public-result
evidence. See [AI project context](../guides/ai-project-context.md) and the
[gateway guide](../guides/llm-gateway.md).

Ordinary macOS Docker is not production isolation for arbitrary public code.
Only reviewed code is executed; Linux/gVisor isolation and public deployment are
deployment-layer concerns.

## Feedback and recommendations

The frontend uses a top-level entry to separate the learning workspace, learning
log and teacher tools; the teacher area is further split into courses, source,
feedback and experiments. Sections keep component state to preserve drafts and
pending requests, while log pages refresh on entry; permissions remain a backend
decision. Learning results show the current version first with older evidence
available on demand. This change touched only presentation and frontend state.

A hint-quality report submitted by a student links to the original hint and code
version. Teachers maintain reports only for their own courses and append replies.
An ordinary personal learning note does not enter the teacher queue. The teacher
experiment panel reads a fixed development report summary; failures stay in the
denominator, the page and CLI share one statistics function, and unreviewed quality
is reported as unknown.

The `exercise_concepts` table stores manual labels per exercise version.
Recommendations require the current saved code to pass independent verification,
select only published exercises sharing a concept, prefer ones not previously
verified, and show the shared-concept reason. A label is not a statement about
student ability and needs no separate graph database.
