# Workspace design rationale

## Screen job and decisions

Help a learner connect a task, their own edit and the evidence for that edit.
The source plan and prior chat provide the three-panel reference. There is no
existing visual system, so the sketch uses a restrained green/neutral palette,
readable text and compact controls. This is a P0 HTML sketch; the planned product
frontend remains React/TypeScript.

| Choice | Why |
| --- | --- |
| Task/materials on the left | Keep requirements visible while writing code |
| Code in the middle | Give the learner's work the largest editable area |
| Evidence-based hints on the right | Let the learner connect an explanation to its source without losing their code |
| Results below the workspace | Keep observed output distinct from AI suggestions |
| Separate current and historical versions | Prevent an old pass from implying the latest edit passed |
| Distinct Run, Hint and Verify actions | Public checks, instructional feedback and independent acceptance answer different questions |
| One switchable panel on narrow screens | Avoid squeezing three unreadable columns into a phone |

## Current sketch behavior

Open `workspace-sketch.html`. It contains real exercise wording, read-only
starter preview, an explicitly labelled concept-hint example and version-state
examples. On screens up to 900 pixels wide, panel buttons switch between task,
code and guidance. Execution/AI controls are disabled because the services are
not integrated. The page states this clearly; no program pass is fabricated.

## Runtime acceptance for the future product

- Run saves/binds a version and shows queued/running/finished or infrastructure
  failure, together with exit code and bounded output.
- Hint cites source/version and applicable run; missing evidence is explicit.
- Verify selects the independent grader and shows a learner-safe verdict.
- An edit removes the current-version completion badge immediately.
- Pending operations cannot accidentally create duplicate jobs through retries.
- Loading, empty, compiler-error, timeout and service-failure states have clear
  text; color alone never communicates the result.
- Labels, keyboard access and mobile panel switching remain usable.

Visual review of the sketch does not establish the future runtime criteria.

## P1.3 working page — 2026-10-22

`apps/web` now implements the exercise, editable code, saved-version feedback,
pending save retries and conflict comparison with React/TypeScript. It keeps
the sketch's green/neutral tokens and three-panel layout. Narrow windows use
panel buttons; desktop keeps task and saved evidence visible beside code.

Real browser checks cover create/save/restore, a second page's stale save,
API interruption/retry, material expansion and keyboard panel switching.
Screenshots include the visible narrow workspace and a desktop workspace.
These checks do not establish a full accessibility audit or all device sizes.
Run, AI Hint and Verify remain disabled until their services are implemented.
The page is at `http://127.0.0.1:5180/`; the HTML sketch remains historical.
