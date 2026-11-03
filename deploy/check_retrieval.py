"""一次真实中文查询，重复运行使用查询缓存。"""
import json
from labguide_api.database import ROOT,app_engine
from labguide_api.learning import LOCAL_OWNER_ID
from labguide_api.model_budget import today_usage
from labguide_api.retrieval import prepare_retrieval,retrieve

if __name__=='__main__':
    query='文件最后一段没有结束标记时，应该怎样判断它算不算一行？'
    method=prepare_retrieval(LOCAL_OWNER_ID,'c-file-001','1.0.0',query)
    with app_engine().connect() as connection:
        items=retrieve(connection,'c-file-001','1.0.0',query,owner=LOCAL_OWNER_ID)
        usage=today_usage(connection)
    report={'query':query,'method':method,'items':items,'daily_project_requests':usage,
            'scope':'单个自编中文查询的功能验证，不是检索准确率基准'}
    (ROOT/'docs/reports/retrieval-2026-11-01.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'method':method,'source_sections':[item['section'] for item in items],'daily_project_requests':usage},ensure_ascii=False))
