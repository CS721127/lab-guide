# LabGuide documentation

Start with the [system overview](architecture/system-overview.md), then the
[state and API contract](architecture/state-and-api.md) and the
[local setup guide](guides/local-setup.md).

| To learn about | Document |
| --- | --- |
| What the system is and how requests flow | [System overview](architecture/system-overview.md) |
| Data model, API shapes and concurrency rules | [State and API contract](architecture/state-and-api.md) |
| The worked example exercise | [First exercise](architecture/first-exercise.md) |
| Why the workspace UI is laid out this way | [Workspace design](architecture/workspace-design.md) and the [HTML sketch](architecture/workspace-sketch.html) |
| Candidate execution environments and isolation limits | [Execution environment candidates](architecture/execution-environment-candidates.md) |
| Key technical decisions and their trade-offs | [Architecture decisions](decisions/) |
| Install and run locally | [Local setup](guides/local-setup.md) |
| Use the student workspace | [Student guide](guides/student.md) |
| Publish and review courses as a maintainer | [Teacher guide](guides/teacher.md) |
| How the AI sees the current project | [AI project context](guides/ai-project-context.md) |
| Model providers, budget and gateway | [NVIDIA](guides/nvidia.md), [multi-provider gateway](guides/llm-gateway.md) |
| Evaluation corpus and hint ablations | [Evaluation guide](guides/evaluation.md) |
| Backup and restore drill | [Backup guide](guides/backup.md) |
| A short walkthrough | [Demo script](guides/demo.md) |
| A reading order through the source | [Code reading map](guides/code-reading.md) |

Architecture decisions 0001–0008 cover the monorepo layout, PostgreSQL and
migrations, immutable sessions and saves, durable background tasks and the single
tutor agent, version-filtered retrieval with a free-endpoint allowlist, evidence
boundaries, manual concept-based recommendations, and project context with the
local multi-provider gateway.

Generated verification reports are written locally under `reports/` and
`development/` and are git-ignored; only documentation is published here.
