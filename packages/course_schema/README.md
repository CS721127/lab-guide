# Course package convention — v1

This is a readable convention for the first course, not a strict file-format
validation framework. Actual loading and boundary validation will be added with
the course import API when required.

An exercise directory contains `exercise.yaml`, `statement.md`, original
`materials/*.md`, `starter/main.c` and `public_tests.json`. The current example is
under `data/sample_courses/c_file_io_001`.

| Field | Why it exists |
| --- | --- |
| `id`, `version`, `course` | Bind a learner session to the exact exercise |
| `concepts` | Associate permitted material and later learning events |
| `entrypoint` | Select the learner file; initial scope is `main.c` |
| `execution_profile` | Reference server-owned compiler settings, never shell text |
| Material IDs, versions, paths and visibility | Keep retrieval sources traceable and eligible |
| Public suite ID and test file | Identify exactly which examples were run |
| Hint levels | Express the intended teaching boundary |

In a public test, `input_file` is the content the worker will write to a temporary
input file. It is not a path on the user's computer. Successful public cases
expect exit code 0 and empty stderr in addition to the declared stdout.

The student package contains no reference program, private tests or credentials.
Development reference fixtures live separately under `evals/fixtures`; real
withheld grading content must be kept out of public downloads, student model
context and any public source distribution. A directory name alone does not
enforce permissions. These boundaries are enforced when services are implemented.
