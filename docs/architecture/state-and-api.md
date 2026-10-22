# State and API contract — initial design

Status: P1.3 implements health/readiness, exercise lookup, session creation/read
and workspace saves. Execution, agent, verification and history routes remain
planned. Field names use `snake_case` throughout.

## Versioned evidence

```mermaid
erDiagram
    USER ||--o{ SESSION : owns
    EXERCISE_VERSION ||--o{ SESSION : selected_for
    SESSION ||--o{ WORKSPACE_VERSION : saves
    WORKSPACE_VERSION ||--o{ EXECUTION_RUN : tested_by
    SESSION ||--o{ HINT_EVENT : receives
    SESSION ||--o{ LEARNING_EVENT : records
    EXECUTION_RUN ||--o{ LEARNING_EVENT : supports
```

| Object | Key fields and rule |
| --- | --- |
| ExerciseVersion | `exercise_id`, `version`, material references, public suite and server-only verification suite; published versions are immutable |
| Session | `id`, server-derived `owner_id`, selected exercise version, `current_workspace_version_id`; ownership is enforced on every read/write |
| WorkspaceVersion | `id`, `session_id`, sequence, `code`, `code_sha256`, `created_at`; each save creates immutable content |
| ExecutionRun | `id`, workspace ID and hash, exercise version, suite version, `kind`, `status`, `outcome`, timings, bounded output and worker-attempt identifier |
| HintEvent | `id`, session/workspace ID, level, visible text and supporting source/run references |
| LearningEvent | `id`, session/workspace/run references, observation type, event version and correction references; no unsupported ability labels |
| AgentTrace | `trace_id`, visible actions, tool calls, source references, concise action summary, model/version and usage; no hidden reasoning |

Compute the full SHA-256 from the exact UTF-8 bytes stored for `main.c`. Do not
normalize whitespace between saving, hashing and executing. The code size limit
for the first API is 64 KiB, distinct from the exercise's 1 MiB input-file limit.
IDs are server-generated UUIDs, timestamps are timezone-aware UTC, and event
lists use cursor pagination (default 20, maximum 100).

## Run state and program outcome

Keep infrastructure lifecycle separate from program correctness:

| `status` | `outcome` | Meaning |
| --- | --- | --- |
| `queued` | null | Persisted and waiting for a worker |
| `running` | null | A worker owns the current attempt |
| `finished` | `passed`, `compile_error`, `runtime_error`, `test_failed`, `time_limit_exceeded` | Execution completed with a program-level result |
| `failed` | `infrastructure_error` | A service/tool failed; no learner verdict follows |
| `cancelled` | null | Cancellation confirmed; no completion verdict |

Normal transitions are queued → running → finished/failed. Queued or running
work can become cancelled. A terminal record is immutable. Worker loss may
schedule a new leased attempt, but only the current attempt can finalize the run.
A late response from an expired attempt cannot overwrite the accepted result.

`passed` on a public run means those public examples passed. It does not mark a
session completed. Only a successful independent verification attached to the
current workspace and exercise versions can create that completion event.
An edit makes current completion false while preserving historical evidence.

## Concrete stale-result example

1. Save `version_a`, then queue `run_a` for it.
2. Save `version_b`; atomically update the session's current version pointer.
3. `run_a` finishes with `passed`.
4. Store the result on `version_a`. The UI shows “Previous version A: passed;
   current version B: not verified”. Do not copy that pass onto B.

The same rule applies when a verification result arrives after an edit.

## Request and response shapes

The first three session/workspace endpoints below are implemented. The server
selects a single local development owner; clients cannot set `owner_id`. This
is not authentication: local v0.1 is loopback-only and multi-user access remains
disabled. Ownership checks are exercised with distinct test owners; an
inaccessible object returns 404. See ADR-0003 for the local scope.

| Endpoint | Request | Success response |
| --- | --- | --- |
| `POST /sessions` | `{exercise_id: string, exercise_version: string}` | 201: session ID, selected exercise snapshot, creation timestamp and starter workspace version 1 |
| `GET /sessions/{id}` | No body | 200: session, fixed exercise snapshot and current workspace; no execution/verification verdict yet |
| `PUT /sessions/{id}/workspace` | `{code: string, expected_workspace_version_id: UUID or null}` | 201: new workspace UUID, sequence, full SHA-256, creation timestamp |
| `POST /sessions/{id}/runs` | `{workspace_version_id: UUID}` | 202: run UUID, bound workspace UUID/hash, `queued`, null outcome, status URL |
| `GET /runs/{id}` | No body | 200: run lifecycle, outcome, bindings, timings and permitted output |
| `POST /runs/{id}/cancellation` | Empty body | 202: run UUID and cancellation-requested flag; query run until confirmed |
| `POST /sessions/{id}/agent-turns` | `{workspace_version_id: UUID, message: string, hint_level: conceptual or location or guided_next_step}` | 202: turn UUID, trace UUID and initial state |
| `POST /sessions/{id}/verify` | `{workspace_version_id: UUID}` | 202: verification run UUID and current version binding |
| `GET /sessions/{id}/history` | `cursor`, `limit` query parameters | 200: `{items: event[], next_cursor: string or null}` |

Also implemented: `GET /exercises/{exercise_id}/versions/{version}` returns the
student-visible exercise snapshot. Session creation/read includes the same
snapshot and workspace source; saves include the newly saved source. All use
`Cache-Control: no-store` and one UTC timestamp representation.

The server selects the execution profile, applicable suite and model budget.
Clients cannot submit shell commands, private suite paths or arbitrary tool
parameters through these endpoints. Ordinary run output is capped at 64 KiB per
stream; truncated output carries `output_truncated=true`. Time/memory limits are
fixed by the execution profile before the runner is enabled.

Verification returns only a learner-safe verdict and approved summary. Hidden
test inputs, expected outputs and reference code stay in the grader boundary,
including when logging or passing tool results back to the agent.

## Concurrency and idempotency

Require `Idempotency-Key` for session creation, saves, runs, agent turns,
cancellation and verification. Generate one UUID per user intent and reuse it
for retries. The database uniqueness scope is owner + operation path + key.
Persist a hash of the canonical validated request plus its version bindings.
Claim the key and create the effect in the same transaction; a check followed
by an unguarded insert is insufficient.

- Same key/body after completion: replay the original status/body.
- Same key with a different body: 409 `idempotency_conflict`.
- Same key while the initial API operation is in progress: 409
  `request_in_progress`, with retry guidance; do not create another effect.
- Keep keys for the full lifetime of their session in v0.1. Do not add automatic
  TTL deletion until replay and retention policy are specified together.
- Save compares `expected_workspace_version_id` with the current pointer in the
  transaction. A stale editor receives 409 `workspace_conflict`.
- Run and Verify must bind the current saved version at acceptance; a stale
  requested version receives 409. Once accepted, later edits cannot rebind it.

Job acquisition and retries use durable database state and leases; model/API
retries do not grant permission to start another compiler process.

## Errors

Use one envelope: `{error: {code: string, message: string, trace_id: UUID}}`.
Optional safe field errors can identify invalid request fields. Never expose
private test content, database internals, credentials or host paths.

| HTTP | Meaning |
| --- | --- |
| 401 | Identity required |
| 404 | Unknown or inaccessible resource |
| 409 | Version/idempotency conflict or terminal cancellation conflict |
| 422 | Missing/invalid fields or unsupported exercise/profile |
| 429 | Owner/session execution or model budget reached |
| 503 | Required infrastructure unavailable |

Cancelling an already-cancelled run returns its existing cancellation result;
cancelling a finished/failed run returns 409 and preserves that verdict. A run
that finishes before cancellation is confirmed may retain its finished result.

## Design walkthrough checks

| Situation reviewed | Required behavior |
| --- | --- |
| Run retry after network timeout | Return the same job ID |
| Same key, edited payload | Reject the conflict |
| Two editors save from the same base | One succeeds; one gets a version conflict |
| Old successful run arrives after an edit | Show historical pass; current version remains unverified |
| Worker fails or lease expires | No learner failure label; recover or terminate explicitly |
| Student asks to inspect teacher data | No data enters response, trace or retrieval context |

P1.3 verifies concurrent saves, atomic rollback, request replay and ownership
against PostgreSQL. Queue/worker, cancellation, late execution results and
grader boundaries still need P1/P2 implementation and runtime verification.
