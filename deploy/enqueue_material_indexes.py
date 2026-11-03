"""为已有公开版本补上唯一索引任务；不重试失败，不在此脚本调用模型。"""
from sqlalchemy import select
from labguide_api.database import app_engine
from labguide_api.tables import exercise_versions
from labguide_api.material_index import enqueue_index

if __name__=='__main__':
    with app_engine().begin() as connection:
        versions=connection.execute(select(exercise_versions.c.exercise_id,exercise_versions.c.version)).all()
        for exercise_id,version in versions:enqueue_index(connection,exercise_id,version)
    print(f'已确认{len(versions)}个公开课程版本的唯一索引任务，缓存可复用；此步骤未请求模型。')
