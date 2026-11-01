"""展示当前开放范围和可运行的已审核示例，不公开教师参考实现。"""
from hashlib import sha256
import json

from fastapi import APIRouter,Response
from labguide_api.database import ROOT
from labguide_api.learning import Owner

router=APIRouter(tags=['runtime'])


@router.get('/runtime/capabilities')
def capabilities(response:Response,owner:Owner):
    response.headers['Cache-Control']='no-store'
    samples=[]
    for entry in json.loads((ROOT/'deploy/reviewed-sources.json').read_text()):
        path=(ROOT/entry['path']).resolve()
        if not path.is_relative_to(ROOT): continue
        content=path.read_bytes()
        if sha256(content).hexdigest()!=entry['sha256']: continue
        samples.append({'title':entry['title'],'sha256':entry['sha256'],'code':content.decode('utf-8')})
    return {'mode':'reviewed_local_demo','arbitrary_execution_enabled':False,'reviewed_samples':samples,
            'notice':'当前演示只执行已审核示例。编辑后的代码可以保存和获得提示，运行前需要维护者审阅。'}
