# Evaluation and authored development fixtures

`test_first_exercise.py` compiles three small, reviewed C fixtures owned by this
project and checks observable program behavior. Run from the repository root:

```sh
.venv/bin/python -m pytest evals/test_first_exercise.py -v
```

The reference program is tested against five public examples, four additional
development edges and three error cases. Two deliberate bugs demonstrate a
missed unterminated line and confusion between buffer chunks and lines.

These tests execute only the fixed source filenames named in the test. They are
not a service for uploaded code, an isolation check or the independent product
grader. Do not extend this local harness to accept student code. The future
runner must satisfy the Linux isolation requirements before accepting it.

All committed cases are development examples. They are not a secret holdout,
the planned 60-instance dataset, an agent success measurement or learning
evidence. Reference fixtures must not be served to students or retrieved by
the student agent. Truly withheld grading data needs separate access/storage.
