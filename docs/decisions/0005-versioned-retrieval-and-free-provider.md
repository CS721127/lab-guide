# ADR-0005: Version-filtered public retrieval and a free-endpoint allowlist

Date: 2026-11-03. Status: adopted for the local version.

## Problem

Chinese questions and C identifiers need different handling from simple English
whitespace. Semantic retrieval depends on an external service; an indexing failure
must not block basic tutoring, and teacher-private verification or old-version
material must not enter the student context. The user requires free NVIDIA endpoints
for development only.

## Decision

First filter to published student-visible course versions, then run Chinese
character/bigram and code-identifier BM25 plus 512-dimensional NVIDIA exact vector
search, combining results with reciprocal rank fusion. The current material set is
small, so no approximate vector index or reranking service is built.

The transaction that publishes a course also creates an index job. A separate index
process handles it; the UI shows progress and failure, and keyword search survives a
failure. An explicit teacher retry uses a new request namespace while the original
failure record is retained.

Sections are the retrieval unit; long bodies are chunked at 6000 characters with
200-character overlap. Very long sections can split across examples, so source
positions are retained for checking. A chunk ID carries an algorithm version,
section position and content fingerprint, and index jobs carry the algorithm
version too. Changing the chunking algorithm never mistakes an old cache for a new
section. Old records are not silently deleted.

Chat is limited to `minimaxai/minimax-m3.1-flash` and embeddings to
`nvidia/nemotron-3.5-embed-1b`, both on fixed official NVIDIA endpoints, recorded
with links and a verification date. An unverified model is rejected before any
network request; there is no switch to a paid service.

Chat and embeddings share a self-imposed 200-requests-per-UTC-day project budget,
reserved before the network call and counted even on failure. 200 is not a quota
NVIDIA promises for this account. Total HTTP deadlines are 90 and 45 seconds with
response-size caps, so a stream of small chunks cannot hold a worker indefinitely.

## Trade-offs and verification

A free external endpoint can still time out, rate-limit or change; the system cannot
guarantee fixed availability. The budget and free allowlist are local constraints,
not billing queries. Real Chinese-query retrieval, index/retry integration tests and
a timeout test for a continuous small-chunk response provide functional evidence;
they do not establish a retrieval-accuracy conclusion.

Reference links are in `deploy/nvidia-free-endpoints.json` and the
[NVIDIA guide](../guides/nvidia.md). The formal comparison pins B1 to BM25 so a
change in retrieval strategy is not mixed into one experiment.
