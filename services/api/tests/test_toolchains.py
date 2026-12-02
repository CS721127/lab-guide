import json

import pytest

from labguide_api import toolchains

DIGEST = "gcc@sha256:" + "a" * 64


def entry(**changes):
    return {"id": "gcc13-c17", "label": "GCC 13 · C17", "image": DIGEST, "compiler": "gcc", "standard": "c17", **changes}


def test_registry_loads_with_a_pinned_default():
    default, entries = toolchains.load()
    assert default in entries
    assert all(toolchains.PINNED.match(item["image"]) for item in entries.values())
    assert toolchains.get()["id"] == default


@pytest.mark.parametrize("changes,code", [
    ({"compiler": "sh"}, "toolchain_invalid_compiler"),
    ({"standard": "c17; rm -rf /"}, "toolchain_invalid_standard"),
    ({"image": "gcc:latest"}, "toolchain_image_not_pinned"),
    ({"id": "Bad ID"}, "toolchain_invalid_id"),
])
def test_unsafe_or_drifting_entries_are_rejected(changes, code):
    with pytest.raises(toolchains.ToolchainError, match=code):
        toolchains.validate(entry(**changes))


def test_local_image_id_is_accepted_and_command_uses_only_whitelisted_fields():
    local = toolchains.validate(entry(image="sha256:" + "b" * 64, compiler="clang", standard="c11"))
    command = toolchains.compile_command(local, warnings_as_errors=True)
    assert "clang -std=c11 -Wall -Wextra -Werror /tmp/main.c" in command
    assert "-Werror" not in toolchains.compile_command(local, warnings_as_errors=False)


def test_duplicate_ids_or_missing_default_fail(tmp_path):
    path = tmp_path / "toolchains.json"
    path.write_text(json.dumps({"default": "gcc13-c17", "toolchains": [entry(), entry()]}))
    with pytest.raises(toolchains.ToolchainError, match="registry_invalid"):
        toolchains.load(path)
    with pytest.raises(toolchains.ToolchainError, match="toolchain_unknown"):
        toolchains.get("missing")
