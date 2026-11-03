"""教师显式审阅后才执行参考实现，检查结果不进入学生提示。"""
from uuid import uuid4
from sqlalchemy import and_,func,or_,select,text,update
from labguide_api.container_runner import RunnerError,run_code
from labguide_api.database import app_engine
from labguide_api.teacher import packages,checks


def process_package_one():
    with app_engine().begin() as connection:
        row=connection.execute(select(checks).where(or_(checks.c.status=='queued',
            and_(checks.c.status=='running',checks.c.lease_expires_at<func.clock_timestamp())))
            .order_by(checks.c.created_at).with_for_update(skip_locked=True).limit(1)).mappings().one_or_none()
        if row is None: return False
        if row['attempt']>=2:
            connection.execute(update(checks).where(checks.c.id==row['id']).values(status='failed',result={'passed':None,'error_code':'worker_attempts_exhausted'}))
            return True
        attempt=uuid4()
        connection.execute(update(checks).where(checks.c.id==row['id']).values(status='running',attempt=row['attempt']+1,
            attempt_id=attempt,lease_expires_at=func.clock_timestamp()+text("INTERVAL '120 seconds'")))
        package=connection.execute(select(packages).where(packages.c.id==row['package_id'])).mappings().one()
    try:
        if not package['reviewed']: raise RunnerError('review_required')
        cases=package['public_snapshot']['public_tests']+package['private_cases']
        report=run_code(package['reference_code'],cases,reviewed_only=False)
        result={'passed':report['outcome']=='passed','outcome':report['outcome'],
                'tests_checked':len(report.get('tests',[])),'report':report}
        status='finished'
    except RunnerError as error:
        result={'passed':None,'error_code':str(error)};status='failed'
    with app_engine().begin() as connection:
        connection.execute(update(checks).where(checks.c.id==row['id'],checks.c.attempt_id==attempt,
            checks.c.status=='running',checks.c.lease_expires_at>=func.clock_timestamp()).values(
                status=status,result=result,lease_expires_at=None))
    return True
