"""Explicit developer import; course content is frozen once an ID/version is published."""

import json
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert
import yaml

from labguide_api.contracts import Exercise
from labguide_api.database import ROOT, database_url
from labguide_api.learning import canonical_hash
from labguide_api.tables import courses, exercise_versions
from labguide_api.concepts import bind_concepts


def build_sample_snapshot() -> tuple[str, dict]:
    root = ROOT / "data/sample_courses/c_file_io_001"

    def read(relative: str) -> str:
        target = (root / relative).resolve()
        if not target.is_relative_to(root.resolve()):
            raise ValueError("Course content must stay inside its package.")
        return target.read_bytes().decode("utf-8")

    manifest = yaml.safe_load(read("exercise.yaml"))
    snapshot = Exercise(
        exercise_id=manifest["id"], version=manifest["version"], title=manifest["title"],
        language=manifest["language"], entrypoint=manifest["entrypoint"],
        statement=read(manifest["statement"]), starter_code=read("starter/main.c"),
        materials=[{"id": item["id"], "version": item["version"], "content": read(item["path"])}
                   for item in manifest["materials"] if item["visibility"] == "student"],
        public_test_suite=manifest["public_test_suite"],
        public_tests=json.loads(read(manifest["public_tests"])),
    )
    return manifest["course"], snapshot.model_dump(mode="json")


def import_sample_course() -> dict:
    course_id, snapshot = build_sample_snapshot()
    digest = canonical_hash(snapshot)
    engine = create_engine(database_url(admin=True), hide_parameters=True,
                           connect_args={"connect_timeout": 3})
    try:
        with engine.begin() as connection:
            connection.execute(insert(courses).values(id=course_id, title="Introductory C")
                               .on_conflict_do_nothing())
            inserted = connection.execute(insert(exercise_versions).values(
                exercise_id=snapshot["exercise_id"], version=snapshot["version"],
                course_id=course_id, snapshot=snapshot, content_sha256=digest,
            ).on_conflict_do_nothing().returning(exercise_versions.c.exercise_id)).scalar_one_or_none()
            previous = connection.execute(select(exercise_versions.c.content_sha256).where(
                exercise_versions.c.exercise_id == snapshot["exercise_id"],
                exercise_versions.c.version == snapshot["version"],
            )).scalar_one()
            if previous != digest:
                raise ValueError("Published exercise content changed. Publish a new version instead.")
            manifest=yaml.safe_load((ROOT/'data/sample_courses/c_file_io_001/exercise.yaml').read_text())
            bind_concepts(connection,snapshot['exercise_id'],snapshot['version'],manifest.get('concepts',[]))
        return {"exercise_id": snapshot["exercise_id"], "version": snapshot["version"],
                "content_sha256": digest, "status": "imported" if inserted else "unchanged"}
    finally:
        engine.dispose()
