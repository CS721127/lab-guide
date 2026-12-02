"""运行方式：PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py"""
import argparse
import importlib.util
import json
import logging
import time

from labguide_api.container_runner import RunnerError, run_code,reap_orphans
from labguide_api.database import ROOT
from labguide_api.run_store import claim_run, finalize_run, is_cancelled, local_code_enabled, run_inputs
from labguide_api.agent_worker import process_agent_one
from labguide_api.run_store import source_is_approved
from labguide_api.package_worker import process_package_one
from labguide_api.material_index import process_index_one
from labguide_api import toolchains, probes
from labguide_api.run_store import attach_probes

logger = logging.getLogger("labguide.worker")


def verification_cases(exercise_id, version):
    from labguide_api.teacher import packages
    from labguide_api.database import app_engine
    from sqlalchemy import select
    with app_engine().connect() as connection:
        custom=connection.execute(select(packages.c.private_cases).where(packages.c.status=='published',
            packages.c.public_snapshot['exercise_id'].astext==exercise_id,
            packages.c.public_snapshot['version'].astext==version).limit(1)).scalar_one_or_none()
        if custom is not None: return custom
    if (exercise_id, version) != ("c-file-001", "1.0.0"):
        raise RunnerError("verification_suite_unavailable")
    path = ROOT / "evals/graders/c_file_io_001.py"
    spec = importlib.util.spec_from_file_location("labguide_private_grader", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.cases()


def run_probes(run, code, exercise):
    """公开用例全部通过后，用自动构造的额外输入再运行一次；失败只记日志，不影响已完成的运行。"""
    cases = probes.generate(exercise["public_tests"])
    observations = None
    try:
        if cases:
            report = run_code(code, cases, reviewed_only=False, warnings_as_errors=False,
                              run_id=run["id"], toolchain=toolchains.get(run.get("toolchain_id")))
            observations = probes.observations(report, cases)
    except (RunnerError, ValueError, toolchains.ToolchainError) as error:
        logger.warning("probe_unavailable id=%s code=%s", run["id"], error)
    attach_probes(run["id"], observations)


def process_one():
    run = claim_run()
    if run is None:
        return False
    logger.info("run_claimed id=%s attempt=%s", run["id"], run["attempt"])
    try:
        code, exercise = run_inputs(run)
        cases = exercise["public_tests"] if run["kind"] == "public" else verification_cases(run["exercise_id"], run["exercise_version"])
        local_public_run = run["kind"] == "public" and local_code_enabled()
        report = run_code(
            code, cases, cancelled=lambda: is_cancelled(run),
            reviewed_only=not (local_public_run or source_is_approved(run)),
            warnings_as_errors=not local_public_run, run_id=run["id"],
            toolchain=toolchains.get(run.get("toolchain_id")),
        )
        probing = local_public_run and report["outcome"] == "passed"
        if probing:
            report["probes_pending"] = True
        accepted = finalize_run(run, report["outcome"], report)
        logger.info("run_finished id=%s accepted=%s outcome=%s", run["id"], accepted, report["outcome"])
        if accepted and probing:
            run_probes(run, code, exercise)
    except (RunnerError, ValueError) as error:
        code = (str(error) if isinstance(error, (RunnerError, toolchains.ToolchainError))
                else "workspace_hash_mismatch")
        finalize_run(run, "infrastructure_error", error_code=code)
        logger.warning("run_unavailable id=%s code=%s", run["id"], code)
    except Exception:
        finalize_run(run, "infrastructure_error", error_code="worker_internal_error")
        logger.error("worker_internal_error id=%s", run["id"])
    return True


def process_role_once(role):
    processors={'execution':process_one,'agent':process_agent_one,'course':process_package_one,'index':process_index_one}
    if role=='all': return any([processor() for processor in processors.values()])
    return processors[role]()


def main(argv=None):
    parser = argparse.ArgumentParser(description="LabGuide 独立执行 worker")
    parser.add_argument("--once", action="store_true")
    parser.add_argument('--role',choices=['execution','agent','course','index','all'],default='all')
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    logger.info('worker_started role=%s',args.role)
    backoff = 0.5
    last_reap=0
    while True:
        try:
            if args.role in ('execution','all') and time.monotonic()-last_reap>30:
                last_reap=time.monotonic()
                try: reap_orphans()
                except RunnerError: logger.warning('orphan_cleanup_unavailable')
            processed = process_role_once(args.role)
            backoff = 0.5
        except KeyboardInterrupt:
            break
        except Exception:
            logger.warning("worker_dependency_unavailable retry_in_seconds=%s", backoff)
            if args.once:
                raise SystemExit(1)
            time.sleep(backoff)
            backoff = min(backoff * 2, 10)
            continue
        if args.once:
            break
        if not processed:
            time.sleep(0.5)


if __name__=='__main__':main()
