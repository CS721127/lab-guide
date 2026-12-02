"""编译工具链登记表：镜像按摘要或本地镜像 ID 固定，编译命令只由白名单字段拼出。

配置文件 deploy/toolchains.json 只能选择编译器（gcc/clang）与 C 标准，不能写任意命令，
所以学生选择工具链不会扩大容器内可执行的范围。
"""
import json
import re
import subprocess
import time

from labguide_api.database import ROOT

PATH = ROOT / "deploy/toolchains.json"
COMPILERS = {"gcc", "clang"}
STANDARDS = {"c89", "c99", "c11", "c17", "c23", "gnu99", "gnu11", "gnu17", "gnu23"}
# 摘要固定的仓库镜像，或本地构建镜像的不可变 ID；不接受会漂移的标签。
PINNED = re.compile(r"^(?:[a-z0-9][a-z0-9._/-]*@sha256:[0-9a-f]{64}|sha256:[0-9a-f]{64})$")
IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9-]{1,31}$")


class ToolchainError(ValueError):
    pass


def validate(entry):
    keys = {"id", "label", "image", "compiler", "standard"}
    if not keys <= set(entry):
        raise ToolchainError("toolchain_fields_missing")
    if not IDENTIFIER.match(entry["id"]):
        raise ToolchainError("toolchain_invalid_id")
    if entry["compiler"] not in COMPILERS:
        raise ToolchainError("toolchain_invalid_compiler")
    if entry["standard"] not in STANDARDS:
        raise ToolchainError("toolchain_invalid_standard")
    if not PINNED.match(entry["image"]):
        raise ToolchainError("toolchain_image_not_pinned")
    if not 1 <= len(entry["label"]) <= 60:
        raise ToolchainError("toolchain_invalid_label")
    return entry


def load(path=PATH):
    data = json.loads(path.read_text())
    entries = [validate(entry) for entry in data["toolchains"]]
    ids = [entry["id"] for entry in entries]
    if len(ids) != len(set(ids)) or data["default"] not in ids:
        raise ToolchainError("toolchain_registry_invalid")
    return data["default"], {entry["id"]: entry for entry in entries}


def get(identifier=None):
    default, entries = load()
    if identifier is None:
        return entries[default]
    if identifier not in entries:
        raise ToolchainError("toolchain_unknown")
    return entries[identifier]


def default_image():
    return get()["image"]


def compile_command(entry, warnings_as_errors):
    """返回在容器内执行的 sh 脚本；编译器版本写入 /tmp/compiler-version 供结果展示。"""
    warning = "-Werror " if warnings_as_errors else ""
    compiler, standard = entry["compiler"], entry["standard"]
    return (f"{compiler} --version 2>/dev/null | head -n 1 > /tmp/compiler-version; "
            f"{compiler} -std={standard} -Wall -Wextra {warning}/tmp/main.c -o /tmp/program; "
            "result=$?; printf '%s' \"$result\" > /tmp/compiler-exit; exit 0")


_cache = {"at": 0.0, "present": {}}


def image_present(image, ttl=30):
    """本机是否已有该镜像（运行使用 --pull never）；结果缓存，避免页面轮询时频繁调用 docker。"""
    now = time.monotonic()
    if now - _cache["at"] > ttl:
        _cache.update(at=now, present={})
    if image not in _cache["present"]:
        try:
            found = subprocess.run(["docker", "image", "inspect", image], capture_output=True, timeout=5).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            found = False
        _cache["present"][image] = found
    return _cache["present"][image]


def catalog():
    default, entries = load()
    return [{"id": entry["id"], "label": entry["label"], "compiler": entry["compiler"],
             "standard": entry["standard"], "default": entry["id"] == default,
             "available": image_present(entry["image"])} for entry in entries.values()]
