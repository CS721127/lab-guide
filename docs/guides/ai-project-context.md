# How the AI knows what the student is doing

LabGuide does not guess your project from a single "you are a programming tutor"
prompt. Each question combines the current exercise with a student-written note,
so the answer has concrete grounding. This is still not a full understanding of
an external repository you did not provide.

## What you provide

Start an exercise, expand **Add project context (optional)** under the help
question, and fill in your goal, current work and blocker, then click **Save project
context**. You can ask without filling it in; after editing, save or confirm the
version first.

Example:

- Goal: finish line counting, including a final line with no newline.
- Current work: reading character by character, counting only on newline.
- Blocker: unsure how EOF differs from the actual characters in the file.

This text helps the AI focus on your intent. The requirements still come from the
exercise, and passing is still decided by real execution and independent
verification. Do not put personal information, credentials or unlicensed course
material in the note.

## What is included automatically

| Source | What the AI gets | What it establishes |
| --- | --- | --- |
| Published exercise | Exercise ID, version, language, entry file, full requirements | What the task is |
| Saved code | Code text, version number and fingerprint | Which code was actually checked; unsaved edits are excluded |
| Public run | Real public result for the current code version, bounded compile/output excerpts | Which observations have evidence and what remains unverified |
| Project context note | Goal, current work, blocker and revision ID | The student's stated intent, not proof of passing or permission |
| Retrieval and history | Public sections of the applicable course version, last three hints and ten learning notes/corrections | Explanatory grounding and recent dialogue; no long-term ability labels |

Independent verification passes only a boolean "passed" result; private cases and
the reference answer never reach the model. The retrieval query combines the
question, exercise title and the project note; it does not append a fixed "file
EOF" hint to every project.

```mermaid
flowchart LR
  T[Published exercise and version] --> C[This turn's project context]
  W[Saved code and real public result] --> C
  S[Student goal / current work / blocker] --> C
  C --> R[Applicable course material retrieval]
  R --> A[Limited agent and model gateway]
  A --> H[Layered hints and citations]
  H --> V[Student compares / edits / reruns]
```

## Why each hint pins its evidence

The note is stored in `learning_events`, with a new revision appended on every
edit. When a hint is submitted, the note active at that moment is copied into
`agent_turns`; a newer note written while the request is queued does not replace
it. When the agent prepares, it also records the code fingerprint, exercise version
and public run ID. You can expand **Project evidence used for this hint** to check
them.

If the note is updated later, the older hint is labelled as still using the old
note. If the code is updated later, the historical version marker stays valid.
Evidence added by the public-test tool after a hint starts is stored separately in
the action log.

If two pages edit at once, the server refuses to overwrite the newer revision;
your input stays on the original page, so compare with the server version before
deciding. Refreshing restores a saved note; a save request whose result is still
uncertain keeps the same request ID so it is not appended twice.

## Multi-file projects: future path

This release covers only the current single-file C exercise; it does not scan your
computer. Supporting a full project requires, in order:

1. The student explicitly selects a project directory/files and previews what
   would be sent; `.env`, keys, build artifacts and unrelated files are excluded by
   default.
2. Summarise the README, requirements, layout, dependencies, entry points and
   current goal into a correctable project overview.
3. Select relevant files, symbols and call relationships per question, with path,
   line number and file fingerprint; state explicitly what is missing when the
   budget is exceeded.
4. Bind compilation, tests and version differences to the actual file set, and
   invalidate old conclusions when files change.

Only after these steps can full-project context be claimed; uploading a directory
tree alone is not understanding its files.
