"""显式建立 LangGraph 官方检查点表；API/worker 不持有建表权限。"""
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import create_engine, text

from labguide_api.database import database_url,checkpoint_url


if __name__ == '__main__':
    engine=create_engine(database_url(admin=True),hide_parameters=True)
    with engine.begin() as connection:
        connection.execute(text('CREATE SCHEMA IF NOT EXISTS agent_state'))
        connection.execute(text('GRANT USAGE ON SCHEMA agent_state TO labguide_app'))
    with PostgresSaver.from_conn_string(checkpoint_url(admin=True)) as saver:
        saver.setup()
    with engine.begin() as connection:
        connection.execute(text('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agent_state TO labguide_app'))
    engine.dispose()
    print('LangGraph PostgreSQL 检查点已就绪，应用账户无建表权限。')
