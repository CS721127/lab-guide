"""Run: PYTHONPATH=services/api/src .venv/bin/python deploy/import_sample_course.py"""

import json

from labguide_api.course_import import import_sample_course


if __name__ == "__main__":
    print(json.dumps(import_sample_course(), indent=2))
