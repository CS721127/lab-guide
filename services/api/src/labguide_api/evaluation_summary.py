"""命令行与教师面板共用的确定性汇总，不把请求完成率写成诊断准确率。"""
from collections import defaultdict
import statistics

def summarize(report):
    grouped=defaultdict(list)
    for row in report['records']:grouped[row['profile']].append(row)
    output={}
    for profile,rows in grouped.items():
        families=defaultdict(list)
        for row in rows:families[row['family']].append(row)
        reviewed=[row for row in rows if row.get('diagnosis_correct') is not None]
        output[profile]={'attempted':len(rows),'completed':sum(row['status']=='completed' for row in rows),
            'json_valid':sum(bool(row.get('json_valid')) for row in rows),
            'citation_ids_valid':sum(bool(row.get('citation_ids_valid')) for row in rows),
            'manually_reviewed':len(reviewed),'diagnosis_accuracy':sum(row['diagnosis_correct'] for row in reviewed)/len(reviewed) if reviewed else None,
            'median_duration_ms':statistics.median(row['duration_ms'] for row in rows),
            'observed_total_tokens':sum(row.get('response',{}).get('usage',{}).get('total_tokens',0) for row in rows),
            'family_completion_rates':{family:sum(row['status']=='completed' for row in items)/len(items) for family,items in families.items()},
            'uncertainty':'目前仅报告家族原始结果；少量家族不估计可靠的总体区间。完整独立重复后再做家族bootstrap。',
            'cost':'未知，不能从token计数推造账单','task_completion':'未测，提示生成成功不能替代完成任务或真实学习收益。'}
    return output

