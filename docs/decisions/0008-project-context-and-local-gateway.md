# ADR 0008: Pin project evidence and bound the local multi-provider gateway

Status: adopted for the local implementation.

## Background

LabGuide lets the tutor understand the student's current project and exposes a
cross-provider, free-tier-aware model gateway, running locally first. Because the
existing PostgreSQL, RAG, LangGraph and container path already has evidence,
rewriting storage and model access at the same time was avoided.

## Decision and rationale

Project notes reuse append-only learning events; a submitted hint pins a snapshot of
the note, and preparation records the actual exercise/code/public-result evidence.
This lets a student correct their goal and explains why an older hint differs from
later state; a self-written note never overrides deterministic verification.

The agent depends only on a unified `generate` output; NVIDIA, Gemini and Groq reuse
official-compatible HTTP protocols and the same visible output shape. The model does
not control course permissions, command execution or publishing. The synchronous
interface matches the current independent workers, so a second scheduler was not
built just for an async example.

`gateway_calls` stores logical requests; `model_requests` stores each real send and
charges budget. A shared transaction lock checks budget, provider health and usage
before sending, without holding the lock during the network wait. After a crash, a
logical request with unknown outcome stops; existing NVIDIA old-checkpoint requests
resume from their original record so an upgrade does not duplicate a request.

429 and clear service failures allow at most one switch to another provider;
timeouts, network drops and safety refusals stop. Once a tool round-trip starts, the
provider is pinned so opaque tool state is not mixed across model protocols. A new
candidate requires free-account confirmation and human quality approval; the
existing NVIDIA configuration remains the default local provider.

## Trade-offs and limits

Conservative local token reservation reduces the usable chances of low-limit
providers, especially Groq; avoiding uncontrolled requests is prioritised, and
context selection can be optimised later against measured tokenizers and quality
evidence. An estimate must not be presented as an exact provider bill.

Free-account status is confirmed by a maintainer; a key alone cannot prove a call is
uncharged. Secrets live only in the local `.env` and must never be shared with
student or browser-facing code.

PostgreSQL is retained as the single store. A future storage or hosting change can
reuse the agent/retrieval boundary, but it requires its own adaptation and regression
work; model-provider comparison and student-effect evaluation are separate studies.
