from functools import lru_cache
import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine


ROOT = Path(__file__).resolve().parents[4]


class DatabaseConfigurationError(RuntimeError):
    """Required local database configuration is unavailable."""


def database_url(*, admin: bool = False) -> URL:
    values = dotenv_values(ROOT / ".env", interpolate=False)
    host = os.environ.get("LABGUIDE_DB_HOST", values.get("LABGUIDE_DB_HOST") or "127.0.0.1")
    port = os.environ.get("LABGUIDE_DB_PORT", values.get("LABGUIDE_DB_PORT") or "55432")
    name = "db-admin-password" if admin else "db-app-password"
    database = os.environ.get("LABGUIDE_DB_NAME", "labguide")
    if database not in ("labguide", "labguide_test"):
        raise DatabaseConfigurationError("Unsupported local database name")
    try:
        password = (ROOT / ".local" / name).read_text().strip()
        port_number = int(port)
        if not password or not 1 <= port_number <= 65535:
            raise ValueError("Invalid local database configuration")
    except (OSError, ValueError) as error:
        raise DatabaseConfigurationError("Local database configuration is unavailable") from error
    return URL.create(
        "postgresql+psycopg",
        username="labguide_admin" if admin else "labguide_app",
        password=password, host=host, port=port_number, database=database,
    )


@lru_cache(maxsize=1)
def app_engine() -> Engine:
    return create_engine(
        database_url(), pool_pre_ping=True, pool_size=2, max_overflow=1,
        pool_timeout=3,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
        hide_parameters=True,
    )


def check_database() -> None:
    with app_engine().connect() as connection:
        # Fixed identifiers only. Check business tables without reading learner data.
        for table, column in (("courses", "id"), ("exercise_versions", "snapshot"),
                              ("sessions", "id"), ("workspace_versions", "code"),
                              ("request_intents", "key"),("execution_runs","id"),("agent_turns","id"),
                              ("agent_turns","project_context"),("gateway_calls","id"),("provider_health","provider"),
                              ("model_requests","provider"),("learning_events","id"),("users","id"),
                              ("course_packages","id"),("package_checks","id"),("material_index_jobs","id")):
            connection.execute(text(f"SELECT {column} FROM public.{table} LIMIT 0"))


def checkpoint_url(*, admin=False):
    return database_url(admin=admin).set(drivername="postgresql").update_query_dict({
        "options":"-csearch_path=agent_state,public -cstatement_timeout=5000", "connect_timeout":"3",
    }).render_as_string(hide_password=False)
