# ADR-0006: Keep failures and report four kinds of evidence separately

Date: 2026-11-03. Status: adopted.

## Problem

A successful request, code that passes, a correct hint and a student who learned are
different events. Keeping only success examples, or counting a script that supplies
the right answer as an agent fixing a bug, produces claims the evidence cannot
support.

## Decision

Store separately: end-to-end product development turns, the 60-case code/grader
regression, the B0–B3 hint ablation configurations and real-volunteer trials. The
first three cannot replace the fourth; the ablation configurations also cannot
replace a full-product autonomous-tool and multi-turn interaction comparison.

Development 30, validation 10 and test 20 are split by whole exercise family, with
file hashes frozen. The Python oracle uses an implementation approach different from
the C reference; the hash and algorithm difference still cannot prove no semantic
leakage, so a formal conclusion needs independent human review.

Resuming the same experiment name does not rerun an existing failure. After an
implementation change, a new regression report is created and the old result is
kept; a model timeout is recorded as a failure, not silently retried into a success.
Format and citation-ID checks do not replace semantic grading of a hint.

## Results and limits

The first round of ten product development cases retained seven generations, two
guard false positives and one model timeout. Guard fixes were retested with a separate
report; the first round's history is not rewritten into "all passed". Real volunteers
have not been recruited, so no learning gain, 80% accuracy, 95% citation-support rate
or 90% recovery rate is reported.

The technical report and experiment records state the sample, configuration,
failure denominator and unknowns together. A full 20 test cases × 4 configurations
× 3 repeats needs at least 240 model requests, above the 200/day self-imposed cap, so
it must be batched with budget reserved for product interaction.
