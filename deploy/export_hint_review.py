"""无网络导出中文Markdown；支持候选报告或已有真实NVIDIA演示。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from labguide_api.database import ROOT
from labguide_api.review_packet import render_packet
from labguide_api.provider_quality import DIMENSIONS


def smoke_report(raw):
    hint=next(item for item in raw['hints']['items'] if item['status']=='finished')
    basis=next(step['basis'] for step in hint['trace'] if step['action']=='project_context')
    code=None
    for source in json.loads((ROOT/'deploy/reviewed-sources.json').read_text()):
        path=(ROOT/source['path']).resolve()
        if not path.is_relative_to(ROOT):continue
        data=path.read_bytes()
        if sha256(data).hexdigest()==basis['workspace']['code_sha256']:code=data.decode('utf-8');break
    if code is None:raise ValueError('Cannot reconstruct the exact saved code hash')
    if (basis['task']['exercise_id'],basis['task']['version'])!=('c-file-001','1.0.0'):
        raise ValueError('This importer only supports the frozen demo exercise')
    from labguide_api.course_import import build_sample_snapshot
    _,snapshot=build_sample_snapshot()
    models=[step for step in hint['trace'] if step['action']=='model']
    return {'provider':models[-1].get('provider','nvidia'),'model':models[-1]['model'],
        'provenance':{'scope':'已有真实开发演示；不是新增模型实验或独立盲评',
            'reconstructed':'题目按种子版本补齐，源码按实际SHA-256匹配；不是完整原始模型消息重放',
            'session_id':raw['session_id'],'hint_id':hint['id'],'workspace':basis['workspace']},
        'records':[{'case_id':'local-eof-demo','status':'completed','review':{key:None for key in DIMENSIONS},
            'context':{'task':snapshot['statement'],'code':code,'project_declaration':hint['project_context'],
                'public_execution':[{'run_id':run['id'],'status':run['status'],'outcome':run['outcome'],'result':run['result']}
                    for run in raw['runs']['items'] if run['kind']=='public' and run['workspace_version_id']==hint['workspace_version_id']],
                'sources':hint['result']['sources']},
            'response':{'content':json.dumps({'message':hint['result']['message'],
                'citations':[source['id'] for source in hint['result']['sources']]},ensure_ascii=False)}}]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    raw=args.report.read_bytes();report=json.loads(raw)
    if args.smoke:report=smoke_report(report)
    content=render_packet(report)
    content+='\n原报告SHA-256：'+sha256(raw).hexdigest()+'\n'
    if args.output.exists():
        if args.output.read_text()==content:print('评审包已存在且内容相同；没有改写。');return
        raise SystemExit('目标已存在且内容不同；请指定新文件名，避免覆盖手写评语。')
    with args.output.open('x') as output:output.write(content)
    print(str(args.output))


if __name__=='__main__':main()
