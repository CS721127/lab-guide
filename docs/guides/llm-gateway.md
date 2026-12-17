# Local multi-provider gateway and candidate models

The backend uses one unified gateway. The automatic pool still contains only the
existing NVIDIA local baseline; Google and Groq have no keys or real quality
grading yet. Passing the adapter and simulated failover checks does **not** mean
three providers have been integrated against the real services.

## Local configuration

The server reads a local `.env`; the student UI sees only availability status.
Never send a key into chat, source code or the student app.

```dotenv
GEMINI_API_KEY=fill-locally
GROQ_API_KEY=fill-locally
LABGUIDE_GOOGLE_FREE_TIER_CONFIRMED=0
LABGUIDE_GROQ_FREE_TIER_CONFIRMED=0
```

First confirm in each provider console that your account/project is on the free
tier, check the real RPM/TPM/RPD, and confirm no billing-enabled call path is in
use; only then set the corresponding confirmation value to `1`. LabGuide cannot
reliably infer an account's billing state from a key; `free_only` is a project
policy, not proof of provider billing. Quotas belong to the project/organisation and
are not reset by changing keys. See [Google rate limits](https://ai.google.dev/gemini-api/docs/rate-limits),
[Groq rate limits](https://console.groq.com/docs/rate-limits) and
[Groq billing FAQs](https://console.groq.com/docs/billing-faqs).

Models and official endpoints are pinned in `deploy/llm-providers.json` and the
server allowlist; a student request cannot pass an arbitrary URL, key or model. The
Google candidate is `gemini-3.8-flash` and the Groq candidate is
`openai/gpt-oss-20b`; whether either is available to your free account still needs
a real test, and a failure never falls back to a paid model. See
[Google pricing and data use](https://ai.google.dev/gemini-api/docs/pricing) and
[Groq models](https://console.groq.com/docs/models).

## Scheduling and usage

- First filter providers that have a key, a confirmed free account and quality
  approval; then order by remaining local budget share, observed latency and
  primary/backup preference.
- At most two providers are tried per logical request and at most three model steps
  per agent turn. Once a tool round-trip begins, the provider is pinned so opaque
  tool state is not handed to a different model.
- Every real request (including failures, failover and NVIDIA embeddings) is
  charged to the shared 200-per-UTC-day budget. Students are additionally capped at
  15/day; the local developer identity and teachers use the 200 budget. Do not treat
  "8 people × 15" as a provider free allowance.
- Each provider has conservative RPM/TPM/RPD/TPD limits. TPM is reserved from input
  UTF-8 byte count, output cap and protocol headroom, so it is deliberately
  conservative. A long context may cause the low-token Groq candidate to be
  skipped; code is not deleted to force the request through.
- The local UTC counter is not the provider's reset timezone; real provider rate
  limits remain the final constraint. The configuration is not a guarantee of
  "never exceeding the free tier" — the free account itself must be configured
  correctly.

| Situation | Behaviour |
| --- | --- |
| 429 | Honour Retry-After with a 1-second to 24-hour persistent cooldown; default 60 seconds when absent. Another provider may be tried; the current one is not retried immediately. |
| Clear HTTP 5xx | Short cooldown; try another provider within the physical budget. |
| Local daily provider quota exhausted | Skip that provider until the local counter's day rolls over; keep the others available. |
| 401 / 403 | Permanently disable that provider; other allowed providers may be tried and the UI shows the issue. Restore explicitly after fixing credentials. |
| Timeout / network drop | Outcome unknown; stop the logical request. No automatic resend or provider switch. |
| Safety refusal, invalid answer or teaching-boundary block | Stop; do not switch providers to bypass the limit. |
| Nothing available | Stop inference. Saving, compilation, public execution and BM25 still work. |

After fixing credentials, restore provider health without deleting used budget:

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/reset_provider_health.py --provider google
```

## Quality checks and human approval

Preview (sends no request):

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_provider_quality.py --provider google --name first
```

Once configuration and free-account confirmation are done, add `--run` to append
one development case per invocation, or use `--limit` for that run's cap. The
script uses six frozen development cases, real container public results and BM25
sections, with a real tool round-trip needing at most two more model requests.
Repeating a name skips already-recorded cases; failures are kept and not silently
retried. Use a new name for a new round.

The report is written locally under `docs/reports/` and is git-ignored. Each new
record also stores the exact prompt, code, materials and public output the model
saw. Do not commit generated reports.

You can submit a case number, five scores and a rationale in chat; a maintainer
records the real grading in the original report. You do not need to edit JSON
yourself. The five 0–2 dimensions are diagnosis, concept, next step, citation
support and not leaking a full solution. Approval requires at least 1 on each
dimension and at least 8/10 per case, all six cases complete with real inputs and
public evidence present, and guard/tool round-trips passing:

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_provider_quality.py --provider google --name first --approve
```

The approval is stored under the git-ignored `.local/provider-quality/`, bound to
the report SHA-256 and model, and becomes invalid if the report changes. The script
does not fill in human scores. NVIDIA keeps its existing local demo baseline
status; its independent teaching quality is still ungraded, which must not be
conflated with a newly approved candidate.

## Data scope and the future remote lab path

Before asking, the UI lists the model pool that would receive code, and you must
acknowledge a data notice; a pool change or refresh requires a fresh check.
NVIDIA embedding vectors may receive the question, the project note and public
course excerpts. Google's free tier states content may be used to improve the
product, so a separate informed-consent arrangement is needed before a formal
trial. See [Google policy](https://ai.google.dev/gemini-api/docs/pricing).

The current gateway is a module inside the Mac backend, with keys still in the
local `.env`; it is not a deployed Cloudflare Secrets service. In the remote lab phase,
student sessions and workspaces stay in the personal environment while the
`generate` boundary becomes a remote gateway protected by trial identity, with
provider secrets held in the cloud. Cloudflare supports Secrets, but this release
created no account, published no Worker and uploaded no key. See
[Cloudflare Secrets](https://developers.cloudflare.com/workers/configuration/secrets/).

Moving to SQLite also requires extracting a storage boundary, adapting tasks and
checkpoints and verifying recovery — not just replacing a PostgreSQL connection
string. remote lab execution adaptation, course-material licensing, school environment
rules, a real pilot and public isolation validation are all unverified. NVIDIA is
currently used for prototype testing; that does not imply it is ready for public
production use. See [NVIDIA FAQ](https://docs.api.nvidia.com/nim/docs/product).
