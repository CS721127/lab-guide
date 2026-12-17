# Independent execution workers

The chain is: API writes a task → a worker claims it → a container compiles and
runs each case → the result is submitted only after the attempt number and lease
deadline are validated.

```sh
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role execution
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role agent
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role course
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role index
.venv/bin/python -m pytest services/runner/tests -q
```

Normally `start_local.py` launches all four independent roles, so a slow model
never blocks execution. `--role all` exists only for compatibility debugging and
`--once` processes a single task; production scheduling does not rely on one
serial `all` process. Index tasks carry a chunker version, a lease and an explicit
retry namespace, so an old cache cannot masquerade as a completed new algorithm.

Compiler toolchains are registered in `deploy/toolchains.json` (images pinned by
digest or local image ID, limited to gcc/clang and C standards); register a
locally available compiler image with `deploy/add_toolchain.py`. The reviewed
allowlist is `deploy/reviewed-sources.json`. A teacher maintainer may also approve
an exact exercise version and source SHA-256. Arbitrary edits do not inherit
approval, and an execution refusal is not treated as a wrong answer.

Each case runs in a fresh container. No Docker socket, personal directory or key
is mounted; the root filesystem is read-only, UID is 65534, networking is off,
capabilities are dropped, CPU/memory/process/file-size are limited, and each output
stream is capped at 64 KiB. The host operates Docker only through fixed parameters;
it never executes student code itself.

Independent verification files are read only by the worker and are collapsed into
a safe result summary on persistence; hidden inputs and outputs never reach the
student API. An ordinary container does not replace production gVisor isolation or
validation for a public code-execution service.
