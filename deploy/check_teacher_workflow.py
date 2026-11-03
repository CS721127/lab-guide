"""真实本地教师工作流；仅使用本地凭据，自编固定课程，不调用模型。"""
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
import time
from uuid import uuid4

import httpx

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8000'


def require(response,status):
    if response.status_code!=status:
        try: code=response.json().get('error',{}).get('code','unexpected_response')
        except ValueError: code='unexpected_response'
        raise RuntimeError(f'{response.request.method} {response.request.url.path}: {response.status_code} {code}')
    return response.json() if status!=204 else None


def post(client,path,body=None,status=200,intent=False):
    headers={'Idempotency-Key':str(uuid4())} if intent else {}
    return require(client.post(path,json=body,headers=headers),status)


def wait_check(client,identifier,check_id):
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        package=require(client.get('/teacher/packages/'+identifier),200)
        check=next((item for item in package['checks'] if item['id']==check_id),None)
        if check and check['status'] in ('finished','failed'):
            if check['status']!='finished' or not (check['result'] or {}).get('passed'):
                raise RuntimeError('reference_regression_failed')
            return check
        time.sleep(0.3)
    raise RuntimeError('reference_regression_timeout')


def publish_package(client,body):
    package=post(client,'/teacher/packages',body,201)
    identifier=package['id']
    post(client,f'/teacher/packages/{identifier}/review',{'reviewed':True})
    check=post(client,f'/teacher/packages/{identifier}/checks',status=202)
    checked=wait_check(client,identifier,check['id'])
    result=post(client,f'/teacher/packages/{identifier}/publish')
    return identifier,checked,result


def wait_run(client,identifier):
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        row=require(client.get('/runs/'+identifier),200)
        if row['status'] in ('finished','failed','cancelled'): return row
        time.sleep(0.3)
    raise RuntimeError('execution_timeout')


def main():
    credentials=json.loads((ROOT/'.local/teacher-account.json').read_text())
    body=json.loads((ROOT/'data/teacher_examples/byte_count.json').read_text())
    observations=[]
    with httpx.Client(base_url=BASE,timeout=10,trust_env=False,follow_redirects=False) as teacher, \
         httpx.Client(base_url=BASE,timeout=10,trust_env=False,follow_redirects=False) as student:
        login=post(teacher,'/auth/login',credentials)
        assert login['user']['role']=='teacher'
        teacher.headers['Authorization']='Bearer '+login['token']
        require(student.get('/teacher/packages'),403)
        print('1/6 教师登录成功，学生访问教师路由被拒绝。',flush=True)

        identifier=post(teacher,'/teacher/packages',body,201)['id']
        assert post(teacher,'/teacher/packages',body,201)['id']==identifier
        preview=require(teacher.get('/teacher/packages/'+identifier),200)
        assert preview['reference_code']==body['reference_code']
        if preview['status']!='published': require(teacher.post(f'/teacher/packages/{identifier}/publish'),409)
        first,checked,_=publish_package(teacher,body)
        observations.append({'action':'publish','package_id':first,'version':'1.0.0','cases_checked':checked['result']['tests_checked']})
        exposed=require(student.get('/exercises/c-byte-001/versions/1.0.0'),200)
        assert 'private_cases' not in exposed and 'reference_code' not in exposed
        assert body['reference_code'] not in json.dumps(exposed,ensure_ascii=False)
        print('2/6 第一版真实公开+私有回归通过并发布；学生快照不含私有字段。',flush=True)

        old=post(teacher,'/sessions',{'exercise_id':'c-byte-001','exercise_version':'1.0.0'},201,True)
        newer=deepcopy(body);newer['public_snapshot']['version']='1.0.1'
        newer['public_snapshot']['statement']+=' 本版本补充：换行符也占字节。'
        newer['public_snapshot']['public_test_suite']='c-byte-public-1.0.1'
        second,checked,_=publish_package(teacher,newer)
        catalog=require(student.get('/exercises'),200)['items']
        assert next(item for item in catalog if item['exercise_id']=='c-byte-001')['version']=='1.0.1'
        new_session=post(teacher,'/sessions',{'exercise_id':'c-byte-001','exercise_version':'1.0.1'},201,True)
        post(teacher,'/teacher/courses/c-file-transfer/exercises/c-byte-001/rollback',{'version':'1.0.0'})
        catalog=require(student.get('/exercises'),200)['items']
        assert next(item for item in catalog if item['exercise_id']=='c-byte-001')['version']=='1.0.0'
        assert require(teacher.get('/sessions/'+old['id']),200)['exercise']['version']=='1.0.0'
        assert require(teacher.get('/sessions/'+new_session['id']),200)['exercise']['version']=='1.0.1'
        observations.append({'action':'publish_and_rollback','new_package_id':second,'published_version':'1.0.1',
            'active_version_after_rollback':'1.0.0','existing_session_versions_preserved':True})
        print('3/6 新版本发布和活动版本回滚成功，两个已有会话保留原版本。',flush=True)

        conflict=deepcopy(body);conflict['title']='版本冲突验收草稿（未发布）'
        conflict['public_snapshot']['statement']+=' 这条修改必须使用新版本号。'
        draft=post(teacher,'/teacher/packages',conflict,201)
        post(teacher,f"/teacher/packages/{draft['id']}/review",{'reviewed':True})
        check=post(teacher,f"/teacher/packages/{draft['id']}/checks",status=202)
        wait_check(teacher,draft['id'],check['id'])
        rejected=teacher.post(f"/teacher/packages/{draft['id']}/publish")
        require(rejected,409)
        assert rejected.json()['error']['code']=='published_version_conflict'
        observations.append({'action':'same_version_mutation_rejected','draft_package_id':draft['id']})
        print('4/6 已发布版本不能被修改，即使新内容的参考回归通过也拒绝覆盖。',flush=True)

        # 教师自己的合成验收会话，不向学生或模型交付私有参考答案。
        saved=require(teacher.put(f"/sessions/{old['id']}/workspace",headers={'Idempotency-Key':str(uuid4())},json={
            'code':body['reference_code'],'expected_workspace_version_id':old['workspace']['id']}),201)
        source=require(teacher.get('/teacher/workspace-versions/'+saved['id']),200)
        assert source['code']==body['reference_code']
        post(teacher,'/teacher/workspace-versions/'+saved['id']+'/review',{'reviewed':True})
        run=post(teacher,f"/sessions/{old['id']}/runs",{'workspace_version_id':saved['id']},202,True)
        assert wait_run(teacher,run['id'])['outcome']=='passed'
        verify=post(teacher,f"/sessions/{old['id']}/verify",{'workspace_version_id':saved['id']},202,True)
        verified=wait_run(teacher,verify['id'])
        assert verified['outcome']=='passed' and set(verified['result'])=={'passed','summary'}
        require(student.get('/sessions/'+old['id']),404)
        recommendations=require(teacher.get(f"/sessions/{old['id']}/recommendations"),200)
        assert recommendations['items']
        print('5/6 教师自有合成会话通过公开测试和独立验收，产生已发布迁移练习推荐。',flush=True)

        edited=require(teacher.put(f"/sessions/{old['id']}/workspace",headers={'Idempotency-Key':str(uuid4())},json={
            'code':body['reference_code']+'\n','expected_workspace_version_id':saved['id']}),201)
        session=require(teacher.get('/sessions/'+old['id']),200)
        assert session['verification_status']=='not_verified'
        caps=require(teacher.get('/runtime/capabilities',params={'session_id':old['id']}),200)
        assert not caps['current_code_approved'] and not caps['verification_passed']
        observations.append({'action':'owned_synthetic_learning_check','session_id':old['id'],
            'public_passed':True,'independent_passed':True,'private_result_fields_hidden':True,
            'student_cannot_read_teacher_workspace':True,'recommendations':[item['exercise_id'] for item in recommendations['items']],
            'edited_version_id':edited['id'],'edited_version_requires_new_review_and_verification':True})
        post(teacher,'/auth/logout',status=204)
        print('6/6 改动后旧审批与完成状态不沿用；本次登录已退出。',flush=True)
    report={'checked_at':datetime.now(timezone.utc).isoformat(),'client_review_date':'2026-11-03','passed':True,
        'scope':'本机真实教师API→数据库→独立worker→容器；自编固定课程及教师自有合成会话；不是学习效果试验',
        'nvidia_requests_added':0,'observations':observations}
    (ROOT/'docs/reports/teacher-workflow-2026-11-03.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print('教师真实工作流验收通过，安全结果已写入中文报告目录。')

if __name__=='__main__':main()
