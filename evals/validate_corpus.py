"""固定开发语料在受限容器中回归；不会修改冻结清单或把失败改成期望。"""
from hashlib import sha256
import json
from pathlib import Path
import time

from labguide_api.container_runner import run_code
from labguide_api.database import ROOT


def validate():
    folder=ROOT/'evals/dataset';cases=json.loads((folder/'cases.json').read_text())
    manifest=json.loads((folder/'manifest.json').read_text())
    for name,digest in manifest['files'].items():
        if sha256((folder/name).read_bytes()).hexdigest()!=digest: raise ValueError('Frozen dataset hash mismatch')
    results=[];started=time.monotonic()
    for index,case in enumerate(cases):
        source=(folder/case['code_path']).read_text()
        # 已检查的自编固定语料，不接受模型生成源码或任意路径。
        report=run_code(source,case['public_tests']+case['private_tests'],reviewed_only=False)
        expected_pass=case['expected_state']=='correct_boundary'
        matched=(report['outcome']=='passed')==expected_pass
        results.append({'id':case['id'],'family':case['family'],'split':case['split'],'expected_state':case['expected_state'],
            'matched':matched,'outcome':report['outcome'],'report':report})
        print(f"{index+1}/60 {case['id']}: {report['outcome']} expected_state_matched={matched}",flush=True)
    summary={'manifest_sha256':sha256((folder/'manifest.json').read_bytes()).hexdigest(),
        'count':len(results),'matched':sum(item['matched'] for item in results),'duration_seconds':round(time.monotonic()-started,2),
        'scope':'自编固定语料与独立oracle的容器回归；不调用模型，不代表提示准确率或真实学习效果','results':results}
    (ROOT/'docs/reports/corpus-validation-2026-11-01.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    if summary['matched']!=len(results): raise SystemExit('存在预期不符的语料，结果已保留，须修正并重新冻结后再做模型实验。')
    return summary

if __name__=='__main__':validate()
