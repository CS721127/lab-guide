"""worker 的持久领取与结果提交；数据库时钟决定尝试是否仍有效。"""
from uuid import uuid4
from hashlib import sha256
import os

from sqlalchemy import and_, func, or_, select, text, update

from labguide_api.database import app_engine
from labguide_api.tables import execution_runs as runs, workspace_versions, exercise_versions


def local_code_enabled():
    """Only the loopback development launcher enables open public runs."""
    return os.environ.get("LABGUIDE_LOCAL_OWN_CODE") == "1"


def claim_run():
    with app_engine().begin() as connection:
        for _ in range(8):
            row = connection.execute(select(runs).where(or_(
                runs.c.status == "queued",
                and_(runs.c.status == "running", runs.c.lease_expires_at < func.clock_timestamp()),
            )).order_by(runs.c.created_at).with_for_update(skip_locked=True).limit(1)).mappings().one_or_none()
            if row is None:
                return None
            if row["cancel_requested"] or row["attempt"] >= 2:
                connection.execute(update(runs).where(runs.c.id == row["id"]).values(
                    status="cancelled" if row["cancel_requested"] else "failed",
                    outcome=None if row["cancel_requested"] else "infrastructure_error",
                    error_code=None if row["cancel_requested"] else "worker_attempts_exhausted",
                    finished_at=func.now()))
                continue
            claimed = connection.execute(update(runs).where(runs.c.id == row["id"]).values(
                status="running", attempt=row["attempt"] + 1, attempt_id=uuid4(),
                lease_expires_at=func.clock_timestamp() + text("INTERVAL '120 seconds'"),
                started_at=func.now(),
            ).returning(runs)).mappings().one()
            return dict(claimed)
        return None


def run_inputs(run):
    with app_engine().connect() as connection:
        code = connection.execute(select(workspace_versions.c.code).where(
            workspace_versions.c.id == run["workspace_version_id"],
            workspace_versions.c.session_id == run["session_id"],
        )).scalar_one()
        snapshot = connection.execute(select(exercise_versions.c.snapshot).where(
            exercise_versions.c.exercise_id == run["exercise_id"],
            exercise_versions.c.version == run["exercise_version"],
        )).scalar_one()
        if sha256(code.encode("utf-8")).hexdigest() != run["code_sha256"]:
            raise ValueError("workspace_hash_mismatch")
        return code, snapshot


def is_cancelled(run):
    with app_engine().connect() as connection:
        valid = connection.execute(select(runs.c.id).where(
            runs.c.id == run["id"], runs.c.attempt_id == run["attempt_id"],
            runs.c.status == "running", runs.c.lease_expires_at >= func.clock_timestamp(),
            runs.c.cancel_requested.is_(False),
        )).scalar_one_or_none()
        return valid is None


def source_is_approved(run):
    from labguide_api.teacher import approvals
    with app_engine().connect() as connection:
        return connection.execute(select(approvals.c.code_sha256).where(
            approvals.c.code_sha256==run['code_sha256'],approvals.c.exercise_id==run['exercise_id'],
            approvals.c.exercise_version==run['exercise_version'])).first() is not None


def finalize_run(run, outcome, result=None, error_code=None):
    with app_engine().begin() as connection:
        row = connection.execute(select(runs).where(
            runs.c.id == run["id"], runs.c.attempt_id == run["attempt_id"],
            runs.c.status == "running",
        ).with_for_update()).mappings().one_or_none()
        if row is None:
            return False
        cancelled = row["cancel_requested"]
        if row["kind"] == "verification":
            result = {"passed": None if outcome == "infrastructure_error" else outcome == "passed",
                      "summary": "执行服务不可用，本次未得出验收结论。" if outcome == "infrastructure_error" else
                      "当前版本通过独立验收。" if outcome == "passed" else "当前版本未通过独立验收；请结合公开运行与课程资料继续检查。"}
        accepted = connection.execute(update(runs).where(runs.c.id == row["id"],
            runs.c.lease_expires_at >= func.clock_timestamp()).values(
            status="cancelled" if cancelled else "failed" if outcome == "infrastructure_error" else "finished",
            outcome=None if cancelled else outcome, result=None if cancelled else result,
            error_code=None if cancelled else error_code, finished_at=func.now(), lease_expires_at=None,
        ).returning(runs.c.id)).scalar_one_or_none()
        if accepted:
            from labguide_api.history import record_observation
            record_observation(connection,row['session_id'],row['workspace_version_id'],'execution_observed',
                {'run_id':str(row['id']),'kind':row['kind'],'outcome':None if cancelled else outcome,
                 'cancelled':cancelled,'code_sha256':row['code_sha256']},'run:'+str(row['id']))
        return accepted is not None


def attach_probes(run_id, observations):
    """探测在公开运行完成之后进行；把实际表现并入该次运行的结果，并去掉“正在探测”标记。"""
    with app_engine().begin() as connection:
        result = connection.execute(select(runs.c.result).where(runs.c.id == run_id, runs.c.status == "finished")
                                    .with_for_update()).scalar_one_or_none()
        if result is None:
            return False
        merged = {key: value for key, value in result.items() if key != "probes_pending"}
        if observations is not None:
            merged["probes"] = observations
        connection.execute(update(runs).where(runs.c.id == run_id).values(result=merged))
        return True
