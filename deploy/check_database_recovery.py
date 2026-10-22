"""Exercise only the local LabGuide DB; API must be running on loopback:8000."""

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4

from sqlalchemy import text

from labguide_api.database import app_engine


ROOT = Path(__file__).resolve().parents[1]
record = {"observed_at": datetime.now(timezone.utc).isoformat(), "checks": []}
identifier = f"restart-probe-{uuid4()}"


def compose(*arguments):
    return subprocess.run(
        ["docker", "compose", *arguments], cwd=ROOT,
        capture_output=True, text=True, check=True, timeout=120,
    ).stdout.strip()


def observe(label, path, expected):
    try:
        response = urlopen(f"http://127.0.0.1:8000{path}", timeout=10)
    except HTTPError as error:
        response = error
    with response:
        code = response.code
        body = json.loads(response.read())
    record["checks"].append({"stage": label, "path": path, "http": code, "body": body})
    print(f"{label}: {path} -> HTTP {code}", flush=True)
    assert code == expected, (label, code, body)


observe("before", "/ready", 200)
original_container = compose("ps", "-q", "db")
assert original_container, "Start the LabGuide database first."
engine = app_engine()
with engine.begin() as connection:
    connection.execute(
        text("INSERT INTO courses (id, title) VALUES (:id, :title)"),
        {"id": identifier, "title": "Synthetic container recreation probe"},
    )

recovered = False
try:
    compose("stop", "db")
    observe("database_stopped", "/health", 200)
    observe("database_stopped", "/ready", 503)
    compose("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "90", "db")
    recovered = True
    observe("after_recreation", "/ready", 200)
    new_container = compose("ps", "-q", "db")
    assert new_container != original_container
    with engine.connect() as connection:
        title = connection.execute(
            text("SELECT title FROM courses WHERE id = :id"), {"id": identifier},
        ).scalar_one()
    assert title == "Synthetic container recreation probe"
    record.update({"container_changed": True, "row_preserved": True, "passed": True})
    print("New container, same persisted row: confirmed", flush=True)
finally:
    if not recovered:
        compose("up", "-d", "--wait", "--wait-timeout", "90", "db")
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM courses WHERE id = :id"), {"id": identifier})
    engine.dispose()

stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
output = ROOT / "docs/development" / f"database-recovery-{stamp}.json"
output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
print(f"Recorded {output.relative_to(ROOT)}")
