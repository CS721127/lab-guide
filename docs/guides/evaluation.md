# Evaluation and reproducibility guide

## Corpus source and freeze

`evals/dataset/` contains 12 self-authored families of file-processing algorithms,
five code states each, 60 cases total. Six families (30 cases) are development,
two (10) validation and four (20) test. Each family has four states to fix and one
correct boundary state; all variants and the reference implementation stay in the
same set.

Shared code is limited to standard file open/close boilerplate; the algorithmic
task differs across sets. The manifest records source and content SHA-256 hashes,
and tests check that each family belongs to exactly one set, that reference hashes
differ, and that files have not changed. A hash check cannot prove the absence of
semantic near-duplicate leakage; a formal comparison still needs independent human
review of the family design.

Expected outputs come from an independent Python oracle using regex, sorting,
sets, `zip` and `groupby` approaches, without reading the C reference. A hand-
checked boundary test found an escaping error in a word-count regex; the manifest
was corrected and regenerated before freezing. All 60 cases passed a real
container regression, including retained compile failures. The report is written
locally under `docs/reports/`.

```sh
.venv/bin/python -m pytest -q evals/test_dataset.py
PYTHONPATH=services/api/src .venv/bin/python evals/validate_corpus.py
```

Do not rerun `dataset_build.py` to overwrite frozen data after a model experiment.
Create a new data version and experiment name, and keep the old manifest and
results.

## B0–B3 hint ablation configurations

| Configuration | What the model receives |
| --- | --- |
| B0 | Task and current code |
| B1 | B0 plus BM25 retrieval of same-version materials |
| B2 | B1 plus real public compile/test results |
| B3 | B2 plus resumable checkpoints, observation history and the independent-verification boolean |

Each configuration fixes the main model, `temperature=0.3` and one model request
per trial. The older B0 baseline used 2048 output tokens; a small batch on
2026-11-03 explicitly used 4096 and must not be merged with the old batch for
comparison. Hidden cases, reference code and error labels never enter model input.
The configurations share one deterministic evidence-preparation path and do **not**
constitute a full-product experiment of autonomous tool selection, multi-turn
learner correction or learning gain. A formal system-level task-completion
comparison collects complete interactions separately.

```sh
PYTHONPATH=services/api/src .venv/bin/python evals/run_ablation.py --dry-run
PYTHONPATH=services/api/src .venv/bin/python evals/run_ablation.py
```

By default only the first 10 development cases of B0 run once. Each turn records
the visible answer, timing, tokens, bounded actions and failures. The same
experiment name and manifest resume; recorded failures are not silently retried or
deleted. Model requests still count against the shared 200-per-day development
budget in the main database; the test database cannot be used to bypass it.

The full test set (20 cases × 4 configurations × 3 repeats) needs at least 240
model requests, above the self-imposed 200/day cap, so the pre-check refuses it.
Until a real experiment is completed, no fabricated B1–B3 data is added and no
diagnosis-accuracy, completion or learning-gain claim is made.

Format and citation-ID checks validate only the protocol, not whether a citation
actually supports a conclusion. The human rubric scores, separately: consistency
of diagnosis with evidence, conceptual correctness, actionability of the next
step, citation support, whether a full answer leaked, and whether a run was falsely
claimed. Raters should see the independent grader result without knowing the
system configuration, and keep "uncertain" where appropriate. `quality_score` and
`diagnosis_correct` default to empty pending real grading.

The family is the unit of analysis. Summaries keep every failure in the
denominator, per-family raw rates, tokens and median latency; a handful of families
does not yield a reliable confidence interval. Bootstrap by family only after a
complete repeat. The provider did not return a cost invoice, so amounts are
recorded as unknown; token counts are not used to invent a "zero cost" figure.
