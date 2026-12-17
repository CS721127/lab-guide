# NVIDIA free API setup

The project uses NVIDIA's official hosted chat endpoint; there is no need to
install CUDA or download a model on the Mac. The endpoint is fixed to
`https://integrate.api.nvidia.com/v1/chat/completions` and never auto-falls back
to a paid provider.

## Local configuration

Add the following to a local `.env` in the repository root. The real key stays on
this machine only — it is never committed or sent into a prompt:

```dotenv
NVIDIA_API_KEY=your-key
NVIDIA_MODEL=minimaxai/minimax-m3.1-flash
LABGUIDE_MODEL_MAX_CALLS=200
```

The default model is an endpoint NVIDIA marked free-to-use as of 2026-11-01. You
may change the model name, but an older model's free endpoint may have been
retired; do not assume an old tutorial still works.

The daily request cap follows the UTC calendar day and applies to all local users
of the project combined, not 200 per user. Each request reserves budget in
PostgreSQL first; failures such as timeouts and rate limits still count as
attempts. There is no automatic model retry, and a second identical request is not
sent when the outcome of the first is unknown. Changing the cap requires an
explicit local configuration change.

A connectivity check sends one short, non-sensitive test string and records the
model, tokens and latency:

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_nvidia.py
```

Re-running on the same day reuses the original request ID and reads the recorded
result when complete; a failed record is never rewritten as a success. The actual
free allowance and billing status of an account are what the provider console
says — this project's counter is not a provider billing query.

The 200/day figure is a self-imposed development budget explicitly authorised on
2026-11-03; it is not a quota promised by NVIDIA. `deploy/nvidia-free-endpoints.json`
records the reviewed chat and embedding models; a model not in the allowlist is
rejected before any network request. The URL is fixed to NVIDIA official endpoints,
redirects are disabled, and there is no partner or paid fallback. Rate limits,
lack of access or insufficient quota are recorded as failures, stop batch
experiments, and do not trigger resource purchases or billing changes.

Chat requests have a 90-second total deadline and embedding requests 45 seconds;
output size and tokens are capped. The product agent makes at most three chat calls
and three tool actions; its output budget is 4096 tokens, and a conceptual hint is
still limited to 500 characters. The old B0 baseline keeps its original 2048-token
setting; new experiments use a distinct name and record their budget so old
results are not overwritten.

The model receives only the current learning request, the selected code and the
materials/run evidence it is allowed to access. Keys, other users' data, teacher
answers and hidden verification cases never enter a request. Visible answers and
tool calls are retained; hidden reasoning fields are not stored.

References: [official API](https://docs.api.nvidia.com/nim/reference/llm-apis),
[free prototype usage](https://docs.api.nvidia.com/nim/docs/product),
[default model](https://build.nvidia.com/minimaxai/minimax-m3.1-flash).
