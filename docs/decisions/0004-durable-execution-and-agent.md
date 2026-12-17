# ADR-0004: Background tasks, version binding and one tutoring agent

Date: 2026-11-03. Status: adopted for the local version. This supplements the
earlier implementation in ADR-0003 without rewriting history.

## Problem

Compilation, model calls and teacher regression can wait seconds to minutes. Done
inside an HTTP request, a refresh or disconnect easily loses state; if everything
shares one serial process, a slow model stalls compilation.

## Decision

The API only validates ownership and versions and creates a task in a transaction;
execution, the agent, course regression and material indexing are each claimed by
a separate process. One codebase plus a Postgres task table is enough for the
current local scale, so no extra queue infrastructure is introduced.

An execution task is claimed with a 120-second lease and a separate attempt number,
at most twice; an expired attempt cannot write back. A request ID protects against
duplicate requests. Cancellation terminates the actual container; the reaper cleans
up only this project's labels and directories.

LangGraph carries exactly one tutoring agent using native Postgres checkpoints. It
can retrieve the current course material and run public tests on the currently saved
version, with at most three chat calls and three tool actions. Independent
verification is not decided by the model and is not a model tool. Model requests
whose outcome is unknown are not automatically resent, so failure recovery cannot
silently spend budget twice.

Every result is bound to the exercise version, code version and SHA-256. An old
result can be viewed but cannot become a pass conclusion for a new version. Visible
tools, evidence, tokens and errors are recorded; hidden reasoning is not.

## Trade-offs and verification

Four processes need a unified start/stop; the launcher currently manages their
lifecycle. The task table and lease logic add database complexity but preserve
auditable real state. No distributed high throughput is claimed.

After a real worker crash, a run recovered on its second attempt after the normal
lease expired, and a late write from the old attempt was rejected. With a 30-second
model stand-in waiting, the real compile/test finished in 2.954 seconds. The latter
verifies separation of duties, not a performance benchmark. See the worker-crash and
worker-concurrency reports (generated locally).

Ordinary macOS Docker is used only for reviewed code. Stronger Linux/gVisor
isolation and public execution are separate deployment concerns.
