# LabGuide API — initial runtime

Currently implemented: `GET /health`, generated `/docs` and `/openapi.json`.
Sessions, database, execution and model routes are still design contracts.

From the repository root, with the locked dependencies installed:

```sh
.venv/bin/python -m uvicorn labguide_api.main:app \
  --app-dir services/api/src --host 127.0.0.1 --port 8000
```

Visit [process health](http://127.0.0.1:8000/health) or the
[interactive API documentation](http://127.0.0.1:8000/docs).
Expected health response: `{"status":"ok","service":"labguide-api"}`.
This proves API reachability only. It makes no database, runner, model or
public-deployment readiness claim. Health responses are not cached.

Run the behavioral suite with `.venv/bin/python -m pytest -q`.
The API test uses HTTPX's ASGI transport, following
[FastAPI's async test pattern](https://fastapi.tiangolo.com/advanced/async-tests/).
The separate local HTTP check verifies the actual listening server.
