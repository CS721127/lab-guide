# Local teacher / maintainer guide

The teacher role is a local maintainer role. Ordinary sign-up creates only student
accounts; a client cannot promote itself by submitting a role field. To create a
maintainer account in a new environment, run from the repository root:

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/create_teacher.py --username teacher
```

The password is written only to the git-ignored `.local/teacher-account.json` with
mode `0600`. Open it locally to sign in; never put it in chat, screenshots, public
docs or Git. The script does not reset an existing account or change its role. The
teacher area appears only after signing in with a teacher account.

After signing in, open **Teacher tools** and choose Courses, Source review, Hint
feedback or Development experiments. One task is shown at a time and form state is
kept when switching.

## Course packages and publishing

A course package contains `course_id`, `title`, `public_snapshot`, `private_cases`
and `reference_code`. `public_snapshot` is the student-visible statement, starter
code, materials and public cases; private content belongs only in the last two
fields. Never mix teacher-only material into the public snapshot.

The current scope is a single-file C17 program with `main.c` and a filename
argument. Public case fields are `name`, `input_file` and `expected_stdout`;
private cases can also declare missing arguments/files and expected errors. The UI
caps an import at 4 MiB and source at 64 KiB. These are runtime limits, not a
strict layout-checking framework.

Workflow: import → preview public and private content → manually review the
starter and reference code → record the review → submit a background reference
regression → confirm a real pass → publish. Regression runs both public and
private cases. An unpublished draft cannot run code; a failed regression cannot be
published. Re-importing identical content reuses the existing draft.

Source-execution approval is granted only by the publish transaction, after
ownership and version-conflict checks. An earlier implementation granted approval
during draft review and could have leaked permission across courses; that was
moved and is covered by an offline regression test.

Published exercise versions are immutable; updates require a new version number.
Rollback only changes which version new sessions default to — existing sessions
keep their old snapshot. Student indexes, retrieval and model context never return
the reference implementation or private cases.

A package may declare a `concepts` array in `public_snapshot` with up to six of:
`file_io`, `eof_handling`, `error_handling`, `edge_cases`, `byte_counting`,
`text_encoding`. Tags freeze with the exercise version and drive shared-concept
recommendations after verification; they are not an ability score. Older packages
need no new empty field. To change tags, publish a new version.

## Student source review

Given a student's code-version UUID, open that version in the admin area, confirm
the code, then check and record the review. Approval is bound to the exercise
version and the source SHA-256; any later student edit requires a new review.

Teachers can maintain source only in their own courses. Built-in courses have
`owner_id = NULL` and are jointly maintained by local teacher maintainers; this is
a local convention, not a school multi-tenant permission system. Students cannot
reach teacher routes, and one teacher cannot take over another teacher's course.

## Hint feedback and development experiments

The pending hint-feedback queue contains only learner-submitted reports of an
unhelpful hint, a bad citation or a misdiagnosis; ordinary learning notes are not
read. Review the original hint, public citation, course version and code
fingerprint, then record `confirmed issue`, `not reproduced` or `needs more
information`. A reply is appended to the learner's history. Original hints and
feedback are kept; fixing the course still goes through a new-version regression
and publish.

Teachers see feedback only for their own courses; built-in courses are jointly
maintained. The list does not show account identity, but free text may contain
information the submitter chose to include, so it is not strictly anonymous.
Execution summaries count by exercise version and outcome and include development
sessions and repeated runs — they are not user counts or learning-gain data.

The development-experiments panel reads a fixed B0–B3 report summary, keeps
failures in the denominator, and shows "not independently graded" where human
grading is absent. It triggers no model request, runs no new experiment and reads
no arbitrary local path.
