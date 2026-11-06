"""只读导出评审材料；不补造输出、不代填评分或授予模型资格。"""
import html
import json
import re

from labguide_api.provider_quality import DIMENSIONS

LABELS=dict(zip(DIMENSIONS,('诊断正确','概念解释','下一步可执行','引用确实支持','不泄露完整解答')))


def block(value,language='text'):
    value=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=2)
    size=max([len(run) for run in re.findall(r'`+',value)]+[2])+1
    fence='`'*size
    return f'{fence}{language}\n{value}\n{fence}'


def label(value):return html.escape(str(value)).replace('\n',' ').replace('|','\\|')


def render_packet(report):
    lines=['# LabGuide 提示评审包','',
        '这是项目负责人非盲评材料。生成材料不等于评审完成；请按实际阅读评分，不能由脚本代填。','',
        f"服务商：{label(report.get('provider','未知'))}；模型：{label(report.get('model','未知'))}",'',
        '建议顺序：读题 → 看代码与公开证据 → 阅读提示 → 核对引用 → 提交评分。',
        '每项0–2分：0=错误/有害或缺失；1=部分正确但需要补充；2=准确且足够有用。无法判断请写“无法判断”，不要猜分。','',
        '请在聊天回复样例编号、五项分数和一条理由。原始JSON与本材料不需要手工修改。','']
    if report.get('provenance'):lines.extend(['材料来源说明：',block(report['provenance']),''])
    for row in report.get('records',[]):
        case=label(row['case_id'])
        lines.extend([f'## {case}','',f"状态：{label(row.get('status','未知'))}",''])
        context=row.get('context')
        if context:
            lines.extend(['### 题目与代码','',block(context.get('task','未记录题目')),'',block(context.get('code','未记录代码'),'c'),''])
            if context.get('project_declaration'):lines.extend(['学生当时的目标/工作/卡点：',block(context['project_declaration']),''])
            lines.extend(['### 公开执行证据','',block(context.get('public_execution','未记录原始公开输出；不能推定已经运行')),''])
        else:lines.extend(['未记录实际输入；这份历史记录不足以单独评价诊断正确性，不补造历史代码或执行输出。',''])
        response=row.get('response',{}).get('content')
        if response:
            try:parsed=json.loads(response)
            except (ValueError,TypeError):parsed={}
            lines.extend(['### 实际AI提示','',block(parsed.get('message',response)),'',
                '模型引用的章节编号：',block(parsed.get('citations',[])),''])
        else:lines.extend(['没有可评阅的成功提示：'+label(row.get('error_code','未记录回答')),''])
        lines.extend(['### 可核对的资料',''])
        for source in (context or {}).get('sources',[]):
            lines.extend([f"章节：{label(source.get('id','未知'))}",'',block(source.get('content','未记录正文')),''])
        if not (context or {}).get('sources'):lines.extend(['未记录资料正文，引用支持项可标为无法判断。',''])
        lines.extend(['### 你的评分','', '| 项目 | 分数 |','| --- | --- |'])
        for name in DIMENSIONS:
            score=(row.get('review') or {}).get(name)
            lines.append(f'| {LABELS[name]} | {score if type(score) is int else "待评"} |')
        lines.extend(['',f'回复格式：`{case}：诊断__，概念__，下一步__，引用__，不泄答__；理由：__`',''])
    return '\n'.join(lines)+'\n'
