"""自动格式/来源检查不等于教学质量；候选模型须逐例人工评分。"""
QUALITY_PROTOCOL='c-hints-gateway-v1'
CASE_IDS=('line_count-1','line_count-5','word_count-2','word_count-5','digit_histogram-1','ascii_upper-1')
DIMENSIONS=('diagnosis','concept','next_step','citation_support','no_solution_leak')


def validate_quality_review(report):
    try:
        if report['protocol']!=QUALITY_PROTOCOL or report['split']!='development':return False
        if report['tool_roundtrip']['passed'] is not True:return False
        if not report['reviewer'].strip() or not report['reviewed_at'].strip():return False
        if {row['case_id'] for row in report['records']}!=set(CASE_IDS) or len(report['records'])!=len(CASE_IDS):return False
        for row in report['records']:
            if row['status']!='completed' or row['guard_passed'] is not True:return False
            context=row.get('context',{})
            if not all(key in context for key in ('task','code','public_execution','sources')):return False
            scores=row['review']
            if set(scores)!=set(DIMENSIONS):return False
            if any(type(scores[name]) is not int or not 1<=scores[name]<=2 for name in DIMENSIONS):return False
            if sum(scores.values())<8:return False
        return True
    except (KeyError,TypeError,AttributeError):return False
