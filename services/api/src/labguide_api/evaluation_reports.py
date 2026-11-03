"""教师只读固定开发报告的汇总，不允许浏览任意路径或读取原始模型内容。"""
import json
from fastapi import APIRouter,Response
from labguide_api.database import ROOT
from labguide_api.evaluation_summary import summarize
from labguide_api.teacher import Teacher

router=APIRouter(prefix='/teacher',tags=['evaluations'])
REPORT_FILES={name:ROOT/'docs/reports'/f'{name}.json' for name in
    ('development-baseline-2026-11-01','development-ablation-2026-11-03')}


def report_summaries():
    items=[]
    for identifier,path in REPORT_FILES.items():
        try:
            report=json.loads(path.read_text())
            items.append({'id':identifier,'status':'available','model':report.get('settings',{}).get('model'),
                'profiles':summarize(report)})
        except (OSError,ValueError,KeyError,TypeError):
            items.append({'id':identifier,'status':'unavailable','profiles':{}})
    return {'items':items,'scope':'固定开发子集的提示生成原型，含失败分母；非完整产品交互或学习成效实验。正在写入的报告可能暂时不可用。'}


@router.get('/evaluations')
def evaluation_reports(teacher:Teacher,response:Response):
    response.headers['Cache-Control']='no-store'
    return report_summaries()
