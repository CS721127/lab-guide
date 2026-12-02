"""固定参数的本地容器执行；从不在宿主运行编译后的程序。"""
from hashlib import sha256
import json
from pathlib import Path
import selectors
import subprocess
import tempfile
import time
from uuid import uuid4
from datetime import datetime,timezone
import shutil

from labguide_api.database import ROOT
from labguide_api import toolchains

# 默认工具链的镜像；其余镜像来自 deploy/toolchains.json。
IMAGE = toolchains.default_image()
OUTPUT_LIMIT = 65536


class RunnerError(RuntimeError):
    pass


def docker(*args, timeout=15, stdin=None):
    try:
        result = subprocess.run(["docker", *args], input=stdin, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise RunnerError("runner_unavailable") from None
    if result.returncode:
        raise RunnerError("container_operation_failed")
    return result.stdout


def options(name,run_id=None):
    trace=[] if run_id is None else ['--label','labguide.run_id='+str(run_id)]
    return ["--name", name, "--label", "labguide.execution=true", *trace,"--network", "none",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", "65534:65534", "--pids-limit", "32", "--memory", "128m",
            "--memory-swap", "128m", "--cpus", "0.5", "--ulimit", "nofile=64:64",
            "--ulimit", "fsize=131072:131072", "--log-driver", "none",
            "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=16m,mode=1777"]


def capture(command, container, seconds):
    started = time.monotonic()
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    timed_out = truncated = False
    selector = selectors.DefaultSelector()
    for name, stream in (("stdout", process.stdout), ("stderr", process.stderr)):
        selector.register(stream, selectors.EVENT_READ, name)
    try:
        while selector.get_map():
            if time.monotonic() - started > seconds:
                timed_out = True
                break
            for key, _ in selector.select(0.05):
                chunk = key.fileobj.read1(8192)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                target = buffers[key.data]
                room = OUTPUT_LIMIT - len(target)
                target.extend(chunk[:room])
                if len(chunk) > room:
                    truncated = True
                    break
            if truncated:
                break
    finally:
        selector.close()
        if timed_out or truncated:
            try:
                docker("rm", "-f", container)
            except RunnerError:
                pass
            finally:
                if process.poll() is None:
                    process.kill()
        try:
            exit_code = process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise RunnerError("container_client_timeout") from None
        finally:
            process.stdout.close()
            process.stderr.close()
    return {**{key: bytes(value).decode("utf-8", errors="replace") for key,value in buffers.items()},
            "exit_code": exit_code, "duration_ms": round((time.monotonic()-started)*1000),
            "timed_out": timed_out, "output_truncated": truncated}


def remove(container):
    # Only names generated in this function, never names from model or user input.
    try:
        result = subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        raise RunnerError("container_cleanup_failed") from None
    if result.returncode and b"No such container" not in result.stderr:
        raise RunnerError("container_cleanup_failed")


def reviewed_hashes():
    return {item["sha256"] for item in json.loads((ROOT / "deploy/reviewed-sources.json").read_text())}


def reap_orphans():
    removed=[]
    identifiers=docker('ps','-aq','--filter','label=labguide.execution=true').decode().split()
    now=datetime.now(timezone.utc)
    for identifier in identifiers[:20]:
        data=json.loads(docker('inspect',identifier))[0]
        name=data['Name'].lstrip('/')
        created=datetime.fromisoformat(data['Created'].replace('Z','+00:00'))
        if name.startswith(('labguide-case-','labguide-compile-')) and (now-created).total_seconds()>180:
            remove(name);removed.append(name)
    root=ROOT/'.local/execution'
    if root.exists():
        for path in list(root.iterdir())[:100]:
            if path.name.startswith('run-') and path.is_dir() and not path.is_symlink() and time.time()-path.stat().st_mtime>180:
                shutil.rmtree(path)
    return removed


def run_code(code, cases, *, cancelled=lambda: False, reviewed_only=True, warnings_as_errors=True, run_id=None, toolchain=None):
    toolchain = toolchain or toolchains.get()
    image = toolchain["image"]
    if reviewed_only and sha256(code.encode("utf-8")).hexdigest() not in reviewed_hashes():
        raise RunnerError("code_review_required")
    storage=ROOT/'.local/execution'
    storage.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.TemporaryDirectory(prefix="run-",dir=storage) as directory:
        deadline = time.monotonic() + 70
        root = Path(directory)
        source = root / "main.c"
        source.write_bytes(code.encode("utf-8"))
        compiler = "labguide-compile-" + uuid4().hex
        try:
            docker("create", "--pull", "never", *options(compiler,run_id), image, "sleep", "60")
            docker("start", compiler)
            docker("exec", "-i", compiler, "tee", "/tmp/main.c", stdin=source.read_bytes())
            compiled = capture(["docker", "exec", compiler, "sh", "-c",
                toolchains.compile_command(toolchain, warnings_as_errors)], compiler, 20)
            if compiled["timed_out"]:
                return {"outcome": "time_limit_exceeded", "compile": compiled, "tests": []}
            if compiled["output_truncated"]:
                return {"outcome": "output_limit_exceeded", "compile": compiled, "tests": []}
            if compiled["exit_code"]:
                raise RunnerError("compiler_transport_failed")
            try:
                compiled["exit_code"] = int(docker("exec", compiler, "cat", "/tmp/compiler-exit"))
            except ValueError:
                raise RunnerError("compiler_transport_failed") from None
            version = docker("exec", compiler, "cat", "/tmp/compiler-version").decode("utf-8", "replace").strip()
            compiled["toolchain"] = {"id": toolchain["id"], "label": toolchain["label"], "version": version[:120]}
            if compiled["exit_code"]:
                return {"outcome": "compile_error", "compile": compiled, "tests": []}
            (root / "program").write_bytes(docker("exec", compiler, "cat", "/tmp/program"))
            (root / "program").chmod(0o555)
        finally:
            remove(compiler)
        reports = []
        for case in cases:
            if time.monotonic() >= deadline:
                return {"outcome": "time_limit_exceeded", "compile": compiled, "tests": reports}
            if cancelled():
                return {"outcome": "cancelled", "compile": compiled, "tests": reports}
            (root / "input.txt").write_bytes(case["input_file"].encode("utf-8"))
            container = "labguide-case-" + uuid4().hex
            try:
                arguments = [] if case.get("args_mode") == "none" else ["/input/missing.txt" if case.get("args_mode") == "missing" else "/input/input.txt"]
                command = ["create", "--pull", "never", *options(container,run_id),
                    "--mount", f"type=bind,source={root / 'program'},target=/app/main,readonly",
                    "--mount", f"type=bind,source={root / 'input.txt'},target=/input/input.txt,readonly",
                    image, "timeout", "--signal=KILL", "4", "/app/main", *arguments]
                docker(*command)
                observed = capture(["docker", "start", "-a", container], container, 3)
                if not observed['timed_out'] and not observed['output_truncated']:
                    observed['memory_limit_exceeded']=bool(json.loads(docker('inspect','--format','{{json .State}}',container))['OOMKilled'])
            finally:
                remove(container)
            observed.update(name=case["name"], expected_stdout=case["expected_stdout"])
            observed["passed"] = (observed["exit_code"] == 0 and not observed["timed_out"]
                and not observed["output_truncated"] and observed["stdout"] == case["expected_stdout"] and observed["stderr"] == "")
            if observed["exit_code"] in (125, 126, 127):
                raise RunnerError("container_start_failed")
            if case.get("expect_error"):
                observed["passed"] = (observed["exit_code"] != 0 and observed["stdout"] == "" and bool(observed["stderr"])
                    and not observed["timed_out"] and not observed["output_truncated"])
            reports.append(observed)
        outcome = "passed" if all(item["passed"] for item in reports) else "test_failed"
        if any(item["exit_code"] != 0 and not item["passed"] for item in reports): outcome = "runtime_error"
        if any(item.get('memory_limit_exceeded') for item in reports): outcome='memory_limit_exceeded'
        if any(item["timed_out"] for item in reports): outcome = "time_limit_exceeded"
        if any(item["output_truncated"] for item in reports): outcome = "output_limit_exceeded"
        return {"outcome": outcome, "compile": compiled, "tests": reports}
