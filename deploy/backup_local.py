"""本机私有备份及新建临时数据库恢复演练，不覆盖主库或现有测试库。"""
import argparse
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
import re
import subprocess
from uuid import uuid4

from sqlalchemy import create_engine,text
from labguide_api.database import ROOT,database_url


def container_command(command):
    return ['docker','compose','exec','-T','db','sh','-c',
        'export PGPASSWORD="$(cat /run/secrets/db_admin_password)"; exec '+command]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--verify-restore',action='store_true')
    parser.add_argument('--report-name',default='backup-restore-'+datetime.now(timezone.utc).strftime('%Y-%m-%d'))
    args=parser.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9._-]{1,80}',args.report_name):raise SystemExit('Invalid report name')
    directory=ROOT/'.local/backups';directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    name='labguide-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:8]+'.dump'
    path=directory/name
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(descriptor,'wb') as output:
        result=subprocess.run(container_command('pg_dump -U labguide_admin -d labguide -Fc --no-owner --no-privileges'),
            cwd=ROOT,stdout=output,stderr=subprocess.PIPE,timeout=120)
    if result.returncode: raise SystemExit('备份未成功，保留文件供本机排查；没有覆盖任何现有备份。')
    report={'backup_file':str(path.relative_to(ROOT)),'size_bytes':path.stat().st_size,
            'sha256':sha256(path.read_bytes()).hexdigest(),'mode':'0600','contains':'业务数据库与检查点；不含.env和NVIDIA明文密钥',
            'restore_verified':False,'scope':'本机备份；没有上传到外部服务'}
    if args.verify_restore:
        database='labguide_restore_'+uuid4().hex[:12]
        control=create_engine(database_url(admin=True).set(database='labguide'),isolation_level='AUTOCOMMIT',hide_parameters=True)
        created=False;restored=None
        try:
            with control.connect() as connection:
                connection.execute(text(f'CREATE DATABASE {database}'));created=True
                connection.execute(text(f'REVOKE ALL ON DATABASE {database} FROM PUBLIC'))
            with path.open('rb') as source:
                result=subprocess.run(container_command(f'pg_restore -U labguide_admin -d {database} --no-owner --no-privileges --exit-on-error'),
                    cwd=ROOT,stdin=source,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=120)
            if result.returncode: raise RuntimeError('Restore check failed')
            restored=create_engine(database_url(admin=True).set(database=database),hide_parameters=True)
            with restored.connect() as connection:
                revision=connection.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
                counts={name:connection.execute(text(f'SELECT count(*) FROM {name}')).scalar_one() for name in
                    ('exercise_versions','sessions','workspace_versions','execution_runs','model_requests','material_vectors')}
                checkpoints=connection.execute(text('SELECT count(*) FROM agent_state.checkpoints')).scalar_one()
                invalid_hashes=connection.execute(text("SELECT count(*) FROM workspace_versions WHERE code_sha256<>encode(sha256(convert_to(code,'UTF8')),'hex')")).scalar_one()
            if invalid_hashes: raise RuntimeError('Restored code integrity mismatch')
            report.update(restore_verified=True,restored_revision=revision,restored_counts=counts,restored_checkpoints=checkpoints,invalid_code_hashes=invalid_hashes)
        finally:
            if restored:restored.dispose()
            if created:
                with control.connect() as connection:connection.execute(text(f'DROP DATABASE {database}'))
            control.dispose()
    (ROOT/'docs/reports'/f'{args.report_name}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
