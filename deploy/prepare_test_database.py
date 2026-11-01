"""独立测试库，避免常驻 worker 领取集成检查中的合成任务。"""
import os
import subprocess
from sqlalchemy import create_engine,text
from labguide_api.database import ROOT,database_url

if __name__=='__main__':
    engine=create_engine(database_url(admin=True).set(database='labguide'),isolation_level='AUTOCOMMIT',hide_parameters=True)
    with engine.connect() as connection:
        exists=connection.execute(text("SELECT 1 FROM pg_database WHERE datname='labguide_test'")).first()
        if not exists: connection.execute(text('CREATE DATABASE labguide_test'))
        connection.execute(text('REVOKE ALL ON DATABASE labguide_test FROM PUBLIC'))
        connection.execute(text('GRANT CONNECT ON DATABASE labguide_test TO labguide_app'))
    engine.dispose()
    env={**os.environ,'LABGUIDE_DB_NAME':'labguide_test','PYTHONPATH':str(ROOT/'services/api/src')}
    subprocess.run([str(ROOT/'.venv/bin/alembic'),'upgrade','head'],env=env,cwd=ROOT,check=True)
    subprocess.run([str(ROOT/'.venv/bin/python'),'deploy/prepare_agent_checkpoints.py'],env=env,cwd=ROOT,check=True)
    print('独立测试库已就绪；运行集成检查时设置 LABGUIDE_DB_NAME=labguide_test。')
