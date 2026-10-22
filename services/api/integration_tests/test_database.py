"""Run explicitly against the project's local PostgreSQL; rows are synthetic."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from labguide_api.database import app_engine


def test_committed_course_survives_a_new_connection():
    engine = app_engine()
    identifier = f"integration-probe-{uuid4()}"
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO courses (id, title) VALUES (:id, :title)"),
            {"id": identifier, "title": "Synthetic course persistence probe"},
        )
    try:
        with engine.connect() as connection:
            title = connection.execute(
                text("SELECT title FROM courses WHERE id = :id"), {"id": identifier},
            ).scalar_one()
            assert title == "Synthetic course persistence probe"
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM courses WHERE id = :id"), {"id": identifier})


def test_application_role_has_business_access_without_schema_admin():
    with app_engine().connect() as connection:
        role = connection.execute(text(
            "SELECT rolname, rolsuper, rolcreatedb, rolcreaterole "
            "FROM pg_roles WHERE rolname = current_user"
        )).one()
        assert tuple(role) == ("labguide_app", False, False, False)
        with pytest.raises(ProgrammingError) as failure:
            connection.execute(text("CREATE TABLE public.labguide_forbidden_probe (id integer)"))
        assert failure.value.orig.sqlstate == "42501"
