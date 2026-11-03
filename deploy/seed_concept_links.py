"""为已有自编示例补充一次性概念关系；不重写课程快照或调用模型。"""
import json
from sqlalchemy import select
from labguide_api.concepts import bind_concepts
from labguide_api.database import ROOT,app_engine
from labguide_api.tables import exercise_versions

def main():
    count=0
    with app_engine().begin() as connection:
        for item in json.loads((ROOT/'data/sample_courses/concept_links.json').read_text())['items']:
            for version in item['versions']:
                if connection.execute(select(exercise_versions.c.exercise_id).where(exercise_versions.c.exercise_id==item['exercise_id'],
                    exercise_versions.c.version==version)).first():
                    bind_concepts(connection,item['exercise_id'],version,item['concepts']);count+=1
    print(f'已确认{count}个自编课程版本的人工概念关系，未改写课程快照或请求模型。')

if __name__=='__main__':main()
