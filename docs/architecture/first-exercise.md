# First exercise contract: c-file-001

Version: 1.0.0. Course: `introductory-c`. Language/profile: C / `c17_strict`.
This is an authored task specification, not an executed learning experiment.

## Learner scenario

An introductory C learner can compile a small program and understands loops and
command-line arguments. Their file-reading program fails for some inputs. They
need to reproduce the failure, understand the relevant file/EOF concept, change
their own code and verify the current version.

## Program behavior

Run `./main input.txt` with exactly one filename argument. Successful execution
writes exactly `lines=N\n` to stdout, writes nothing to stderr and exits 0.
Count each LF byte (`\n`) as a line terminator. If the nonempty file ends with
any other byte, count that final unterminated segment as one line. An empty
file has zero lines. CRLF therefore counts once per LF; a bare CR is content.

The exercise concerns byte-oriented files, not Unicode line-separator rules.
The supported fixture size is at most 1 MiB. No line-length limit is imposed
within that file size. Counter overflow beyond this scope is a later exercise.

| Case | Bytes represented as a string | Expected stdout | Exit |
| --- | --- | --- | --- |
| Empty | `""` | `lines=0\n` | 0 |
| Final unterminated line | `"hello"` | `lines=1\n` | 0 |
| Terminated line | `"hello\n"` | `lines=1\n` | 0 |
| Multiple lines | `"hello\nworld\n"` | `lines=2\n` | 0 |
| Blank line | `"\n"` | `lines=1\n` | 0 |
| Consecutive blank lines | `"a\n\nb"` | `lines=3\n` | 0 |
| Long line | 10,000 `a` bytes | `lines=1\n` | 0 |
| CRLF | `"a\r\nb\r\n"` | `lines=2\n` | 0 |
| Missing file | No input file is created | Empty | Nonzero |
| Wrong arguments | Zero or two filename arguments | Empty | Nonzero |

On argument or file-open failure, report a nonempty diagnostic to stderr and
return nonzero. Diagnostic wording is not graded. Successful reads must close
the file. A detectable read error must also fail rather than report completion.

## Evidence and hint boundaries

Separate a static observation (missing return-value check) from runtime evidence
(a particular input crashed). Do not infer a crash from a pattern alone. A
compiler or worker failure is not a learner error. Results include the immutable
code and test-suite versions; edits invalidate the current completion badge.

Hints progress through conceptual → location → guided next step. The student
owns edits. Do not provide the complete counting algorithm/reference program,
hidden test contents or unsupported personal ability labels in hints.

## Representative bug families

| ID | Mistake | Minimum distinguishing case | Appropriate guidance |
| --- | --- | --- | --- |
| BUG-01 | Uses a null `FILE *` after failed `fopen` | Missing file | Explain return-value checking before file operations |
| BUG-02 | Counts LF bytes only | `"hello"` | Ask how the final read relates to an unterminated segment |
| BUG-03 | Loops on `!feof` and counts unsuccessful reads | Empty or terminated input | Locate the read result and explain when EOF is set |
| BUG-04 | Treats every fixed-size `fgets` chunk as a full line | 10,000-byte line | Distinguish buffer capacity from logical line boundaries |
| BUG-05 | Starts with one line even for empty files | Empty input | Ask what evidence establishes that a first line exists |

These are development examples. They do not constitute the frozen 60-instance
evaluation set, a measured diagnosis rate or a claim about student learning.

## Acceptance of the learning task

1. The learner can inspect the statement/materials and edit `main.c`.
2. Run shows public checks with actual versioned execution evidence.
3. Hints cite permitted source sections and distinguish observations/inferences.
4. Verify uses an independent grader and the current immutable version.
5. A successful verification records an event; edits require new verification.
6. Resume restores the version, prior hints and results without duplicating jobs.

The full task is complete only after this workflow is implemented and checked.
Authoring this specification does not satisfy those runtime acceptance items.
