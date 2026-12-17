# Understanding the project from one click

You do not need to read every file. Follow one request through the layers to see
why each exists.

## Save: the page never touches the database directly

`App.tsx` handles layout, `useWorkspace.ts` keeps the draft and pending requests,
and `api.ts` sends requests with account credentials. `learning.py` checks
ownership, the stale version pointer and the request ID, then inserts an immutable
version and moves the current pointer in one transaction.

This separates "the network reply was lost" from "the database did not save".
Retrying the same request returns the original result; if another page already
saved, a conflict is reported rather than silently overwritten.

## Run: queue first, claim later

`execution.py` creates a record bound to the exercise, code and test versions and
returns an ID immediately. `services/runner/worker.py` claims it independently,
`run_store.py` manages leases and attempt numbers, and `container_runner.py`
compiles and runs each case in a fixed-parameter container.

The page never waits on a compiler. A crashed worker leaves the task recoverable.
A late result from an expired attempt cannot overwrite an accepted one.

## Hint: give the model evidence and limited tools

`agent_api.py` creates a turn and `agent_worker.py` advances `agent_graph.py`. The
graph reads the current code, allowed course sections and public results, then
chooses retrieval or a public run. Native Postgres checkpoints pause the graph
while a tool runs and resume when the real result arrives.

`retrieval.py` first restricts the course version, then fuses Chinese/code BM25
with NVIDIA/pgvector vectors. `embeddings.py` handles only public sections and
queries; `model_budget.py` counts usage centrally. `hint_guard.py` checks actual
source IDs and hint scope; that is not a semantic-correctness proof and still
needs independent human review.

## Verification, accounts and history

The worker reads the private grader independently and the student sees only a
summary; hidden inputs and outputs never reach the model. `RuntimePanel.tsx`
binds results to the current version — a public pass is not completion.

`auth.py` identifies student versus teacher and checks ownership on every backend
read. `history.py` appends real observations, project notes and corrections.
`teacher.py` manages drafts, publishing, rollback and source review;
`package_worker.py` runs the reference implementation against public and private
cases in the background.

The schema lives in the migrations directory and the application account has no
permission to create tables. Admin scripts use local credentials kept only in the
ignored `.local` and `.env` files.

```mermaid
flowchart LR
  UI[Browser] --> API[Identity and version checks]
  API --> DB[(Tasks and snapshots)]
  DB --> W[Independent workers]
  W --> C[Restricted container]
  W --> G[LangGraph]
  G --> R[Public course retrieval]
  G --> N[Model provider]
  C --> DB
  G --> DB
  DB --> UI
```

Process notes describe choices and failures, architecture documents describe final
responsibilities, guides describe operations, and reports record observations.
Keeping them separate makes it easier to tell goals apart from measured results.
