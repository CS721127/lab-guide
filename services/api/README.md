# LabGuide API — initial runtime

Currently implemented: `GET /health`, `GET /ready`, generated `/docs` and
`/openapi.json`, plus the initial PostgreSQL migration and connection layer.
Session, execution and model routes are still design contracts.

From the repository root, with the locked dependencies installed:

```sh
.venv/bin/python -m uvicorn labguide_api.main:app \
  --app-dir services/api/src --host 127.0.0.1 --port 8000
```

Visit [process health](http://127.0.0.1:8000/health) or the
[interactive API documentation](http://127.0.0.1:8000/docs).
Expected health response: `{"status":"ok","service":"labguide-api"}`.
This proves API reachability only. It does not imply database readiness.

After [database setup](../../deploy/README.md), `/ready` checks the application
connection and required course table. It returns
`{"status":"ready","service":"labguide-api","database":"ok"}` or 503 with a
safe error envelope and trace ID. Neither endpoint claims that the runner or
model is available. Responses are not cached. API startup never runs migrations.

Run the behavioral suite with `.venv/bin/python -m pytest -q`.
The API test uses HTTPX's ASGI transport, following
[FastAPI's async test pattern](https://fastapi.tiangolo.com/advanced/async-tests/).
The separate local HTTP check verifies the actual listening server. Real DB
checks run explicitly via `pytest services/api/integration_tests/test_database.py`.
