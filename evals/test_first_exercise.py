"""Behavior checks for reviewed developer fixtures, not a student code runner."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "data/sample_courses/c_file_io_001"
FIXTURES = ROOT / "evals/fixtures/c_file_io_001"
PUBLIC_CASES = json.loads((COURSE / "public_tests.json").read_text())
# A local smoke-test watchdog includes macOS process startup, not just C runtime.
# It is not the execution limit of the future isolated student-code service.
FIXTURE_WATCHDOG_SECONDS = 10


@pytest.fixture(scope="session")
def programs(tmp_path_factory):
    compiler = shutil.which("clang") or shutil.which("cc")
    assert compiler, "Install a C compiler to check the authored reference fixtures."
    directory = tmp_path_factory.mktemp("trusted-c-fixtures")
    binaries = {}
    for name in ("reference", "bug_02_newlines_only", "bug_04_buffer_chunks"):
        binary = directory / name
        subprocess.run(
            [compiler, "-std=c17", "-Wall", "-Wextra", str(FIXTURES / f"{name}.c"),
             "-o", str(binary)],
            check=True, capture_output=True, text=True, timeout=20,
        )
        binaries[name] = binary
    return binaries


def run_file(binary, tmp_path, content):
    path = tmp_path / "input.txt"
    path.write_bytes(content)
    return subprocess.run(
        [str(binary), str(path)], cwd=tmp_path, capture_output=True,
        text=True, timeout=FIXTURE_WATCHDOG_SECONDS,
    )


@pytest.mark.parametrize("case", PUBLIC_CASES, ids=lambda case: case["name"])
def test_reference_matches_public_case(programs, tmp_path, case):
    result = run_file(programs["reference"], tmp_path, case["input_file"].encode())
    assert (result.returncode, result.stdout, result.stderr) == (
        0, case["expected_stdout"], "",
    )


@pytest.mark.parametrize("content,expected", [
    (b"a\n\nb", "lines=3\n"),
    (b"a" * 10000, "lines=1\n"),
    (b"a\r\nb\r\n", "lines=2\n"),
    (b"\xff\n", "lines=1\n"),
], ids=["blank_middle_line", "long_line", "crlf", "non_ascii_byte"])
def test_reference_handles_development_edges(programs, tmp_path, content, expected):
    result = run_file(programs["reference"], tmp_path, content)
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, "")


@pytest.mark.parametrize("arguments", [[], ["a", "b"], ["missing.txt"]],
                         ids=["no_filename", "extra_filename", "missing_file"])
def test_reference_reports_input_errors(programs, tmp_path, arguments):
    result = subprocess.run(
        [str(programs["reference"]), *arguments], cwd=tmp_path,
        capture_output=True, text=True, timeout=FIXTURE_WATCHDOG_SECONDS,
    )
    assert result.returncode != 0
    assert result.stdout == ""
    assert result.stderr.strip()


@pytest.mark.parametrize("program,content,wrong_output", [
    ("bug_02_newlines_only", b"hello", "lines=0\n"),
    ("bug_04_buffer_chunks", b"a" * 10000, "lines=323\n"),
], ids=["unterminated_line_bug", "buffer_chunk_bug"])
def test_development_examples_expose_known_bugs(
    programs, tmp_path, program, content, wrong_output,
):
    result = run_file(programs[program], tmp_path, content)
    assert result.returncode == 0
    assert result.stdout == wrong_output
    assert result.stdout != "lines=1\n"
