# ADR-0003: Local sessions, immutable code and explicit save conflicts

Date: 2026-10-22. Status: accepted for local development.

## Context

The application targets local macOS development first, with explainable behavior
and visible results; remote deployment and other host environments are outside
this repository's scope. The design specifies version-bound results, ownership,
atomic saves and replay. The database is available through Docker Desktop; no
model call is needed for these flows.

## Decisions

- Keep React/TypeScript/Vite and FastAPI/PostgreSQL from the architecture plan.
  Use the Monaco editor for C editing with syntax highlighting and completion.
  Do not add a state library, authentication provider or UI framework before
  they earn it.
- Derive one constant development owner on the server. Every session read,
  save and replay checks ownership; tests substitute two owners. This is not
  authentication or multi-user isolation. Both services listen on loopback;
  the API rejects unrecognized Host names and does not permit cross-origin writes.
- Import only student-visible statement, starter, materials and public cases
  into an immutable exercise snapshot. PyYAML `safe_load` reads the existing
  manifest, with package-contained file paths. No strict course format framework
  is introduced. An explicit admin command publishes the course, not API startup.
- Create starter version 1 atomically with a new session. The P0 nullable
  current pointer becomes non-null in every successful API response, so a
  reopened exercise always has actual saved source.
- Keep saved source as PostgreSQL text plus SHA-256 of exact UTF-8 bytes.
  Do not normalize whitespace or line endings. Enforce 64 KiB in bytes; reject
  NUL and invalid Unicode before storage. API responses use one UTC time format.
- Give the app INSERT/SELECT but no UPDATE/DELETE on code versions. Only the
  session's current pointer is mutable; a composite foreign key prevents it
  from referencing a different session's code. Admin cleanup remains possible.
- Lock the session row with `FOR NO KEY UPDATE`, compare the supplied base ID,
  then insert the new version and update the pointer in the same transaction.
  A stale base returns 409 `workspace_conflict`; the UI keeps the draft.
- Scope request intents by owner + operation path + UUID. A transaction-level
  advisory try-lock provides the explicit in-flight 409 response. A database
  primary key plus `INSERT ... ON CONFLICT DO NOTHING` guards uniqueness.
  Store the completed response in the same transaction as the effect. A hash
  collision in the advisory lock can only cause a retry, not a wrong replay.
- Replay a completed save before checking its old base ID, so a late retry
  returns the original version without rewinding the current pointer. Different
  bodies with the same key return 409. Failed transactions leave no claimed key.
  No automatic retention deletion is added in this local version.
- Keep uncertain saves and their keys in per-tab browser storage when available.
  Freeze editing while an uncertain save is being resolved. The saved-session
  URL restores committed data independently of browser draft storage.
- Use the Vite `/api` proxy to access loopback FastAPI through the page's origin.
  A tiny Python launcher starts only this project's services; it never terminates
  an unrelated process to obtain a port.

## Verification and limits

Offline boundary tests, real PostgreSQL route/transaction tests and browser
walkthroughs cover restoration, exact bytes, 64 KiB, duplicates, concurrent
saves, ownership checks, rollback, immutable permissions and course publication.
Bypassing the stale-version condition makes the concurrent-save test fail.
Real API interruption produces a pending save; restoring the API permits the
same intent to save one new version. Screenshots and JSON observations are kept
locally and are git-ignored.

No student program is executed by these routes. No AI, independent grading,
production Linux sandbox, multi-user login, backup or learning-effect claim
follows from this increment. Deployment gates in the original plan remain.

## Primary sources consulted

- [PostgreSQL row locks](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS)
- [PostgreSQL advisory lock functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADVISORY-LOCKS)
- [SQLAlchemy PostgreSQL conflict handling](https://docs.sqlalchemy.org/en/21/dialects/postgresql.html#insert-on-conflict-upsert)
- [PyYAML safe loading](https://pyyaml.org/wiki/PyYAMLDocumentation)
- [FastAPI error handling](https://fastapi.tiangolo.com/tutorial/handling-errors/)
- [React controlled textarea](https://react.dev/reference/react-dom/components/textarea)
- [Vite local server and proxy options](https://vite.dev/config/server-options.html)
