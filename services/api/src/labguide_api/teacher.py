"""教师包的公开内容与私有参考/验收内容存入不同字段，学生路由只读已发布快照。"""
from hashlib import sha256
from typing import Annotated,Literal
from uuid import UUID,uuid4

from fastapi import APIRouter,Depends,Query,Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy import Boolean,Column,DateTime,Integer,String,Table,Text,Uuid,insert,select,update,func,text
from sqlalchemy.dialects.postgresql import JSONB,insert as pg_insert

from labguide_api.auth import teacher_principal
from labguide_api.contracts import Exercise,SaveWorkspace,CreateSession
from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.learning import canonical_hash
from labguide_api.tables import metadata,courses,exercise_versions,workspace_versions,sessions
from labguide_api.material_index import enqueue_index,index_status,retry_index
from labguide_api.concepts import bind_concepts

router=APIRouter(prefix='/teacher',tags=['teacher'])
Teacher=Annotated[dict,Depends(teacher_principal)]
packages=Table('course_packages',metadata,Column('id',Uuid,primary_key=True),Column('owner_id',Uuid),
    Column('course_id',String(64)),Column('title',Text),Column('public_snapshot',JSONB),Column('private_cases',JSONB),
    Column('reference_code',Text),Column('content_sha256',String(64)),Column('reviewed',Boolean),
    Column('status',String(16)),Column('created_at',DateTime(timezone=True)))
checks=Table('package_checks',metadata,Column('id',Uuid,primary_key=True),Column('package_id',Uuid),
    Column('status',String(16)),Column('attempt',Integer),Column('attempt_id',Uuid),
    Column('lease_expires_at',DateTime(timezone=True)),Column('result',JSONB),Column('created_at',DateTime(timezone=True)))
releases=Table('course_releases',metadata,Column('course_id',String(64),primary_key=True),
    Column('exercise_id',String(64),primary_key=True),Column('active_version',String(32)))
approvals=Table('source_approvals',metadata,Column('code_sha256',String(64),primary_key=True),
    Column('exercise_id',String(64),primary_key=True),Column('exercise_version',String(32),primary_key=True),Column('reviewed_by',Uuid))


class Case(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=64)
    input_file:str=Field(max_length=1048576)
    expected_stdout:str=Field(max_length=65536)
    args_mode:Literal['none','missing']|None=None
    expect_error:bool=False
    @field_validator('input_file','expected_stdout')
    @classmethod
    def valid_text(cls,value):
        try: size=len(value.encode('utf-8'))
        except UnicodeEncodeError: raise ValueError('Invalid text') from None
        if '\0' in value or size>1048576: raise ValueError('Input exceeds text boundary')
        return value


class PackageUpload(BaseModel):
    model_config=ConfigDict(extra='forbid')
    course_id:str=Field(pattern=r'^[a-zA-Z0-9._-]+$',max_length=64)
    title:str=Field(min_length=1,max_length=200)
    public_snapshot:Exercise
    private_cases:list[Case]=Field(min_length=1,max_length=12)
    reference_code:str
    @field_validator('reference_code')
    @classmethod
    def valid_code(cls,value): return SaveWorkspace.source_must_fit_storage(value)
    @field_validator('public_snapshot')
    @classmethod
    def runnable_snapshot(cls,value):
        SaveWorkspace.source_must_fit_storage(value.starter_code)
        CreateSession(exercise_id=value.exercise_id,exercise_version=value.version)
        if value.entrypoint!='main.c': raise ValueError('Current C profile uses main.c')
        if not 1<=len(value.public_tests)<=12 or not 1<=len(value.materials)<=30:
            raise ValueError('Provide 1–12 public cases and 1–30 student materials')
        if len(value.model_dump_json().encode('utf-8'))>2*1024*1024: raise ValueError('Public materials exceed 2 MiB')
        for case in value.public_tests:
            if set(case)!={'name','input_file','expected_stdout'}: raise ValueError('Public cases contain name, input_file, expected_stdout')
            Case.model_validate(case)
        return value


class Reviewed(BaseModel):
    model_config=ConfigDict(extra='forbid')
    reviewed:Literal[True]


def owned_package(connection,identifier,owner,lock=False):
    query=select(packages).where(packages.c.id==identifier,packages.c.owner_id==owner)
    if lock: query=query.with_for_update()
    row=connection.execute(query).mappings().one_or_none()
    if row is None: raise APIError(404,'package_not_found','Package was not found.')
    return row


@router.post('/packages',status_code=201)
def upload(body:PackageUpload,teacher:Teacher):
    value=body.model_dump(mode='json',exclude_none=True)
    with app_engine().begin() as connection:
        connection.execute(text('SELECT pg_advisory_xact_lock(35423705)'))
        previous=connection.execute(select(packages).where(packages.c.owner_id==teacher['id'],
            packages.c.content_sha256==canonical_hash(value)).limit(1)).mappings().one_or_none()
        if previous: return jsonable_encoder(dict(previous))
        row=connection.execute(insert(packages).values(id=uuid4(),owner_id=teacher['id'],
            **value,content_sha256=canonical_hash(value)).returning(packages)).mappings().one()
    return jsonable_encoder(dict(row))


@router.get('/packages')
def list_packages(teacher:Teacher,limit:int=Query(20,ge=1,le=100)):
    with app_engine().connect() as connection:
        rows=connection.execute(select(packages.c.id,packages.c.title,packages.c.course_id,packages.c.status,
            packages.c.public_snapshot['exercise_id'].astext.label('exercise_id'),
            packages.c.public_snapshot['version'].astext.label('exercise_version'),
            packages.c.reviewed,packages.c.created_at).where(packages.c.owner_id==teacher['id'])
            .order_by(packages.c.created_at.desc()).limit(limit)).mappings().all()
        return jsonable_encoder({'items':[dict(row) for row in rows]})


@router.get('/packages/{identifier}')
def preview(identifier:UUID,teacher:Teacher,response:Response):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        package=owned_package(connection,identifier,teacher['id'])
        results=connection.execute(select(checks).where(checks.c.package_id==identifier)
            .order_by(checks.c.created_at.desc()).limit(5)).mappings().all()
        snapshot=package['public_snapshot']
        material_index=index_status(connection,snapshot['exercise_id'],snapshot['version']) if package['status']=='published' else None
        return jsonable_encoder({**dict(package),'checks':[dict(row) for row in results],'material_index':material_index})


@router.post('/packages/{identifier}/review')
def review(identifier:UUID,body:Reviewed,teacher:Teacher):
    with app_engine().begin() as connection:
        package=owned_package(connection,identifier,teacher['id'],True)
        connection.execute(update(packages).where(packages.c.id==identifier).values(reviewed=True))
    return {'id':str(identifier),'reviewed':True}


@router.post('/packages/{identifier}/checks',status_code=202)
def check_package(identifier:UUID,teacher:Teacher):
    with app_engine().begin() as connection:
        package=owned_package(connection,identifier,teacher['id'],True)
        if not package['reviewed']: raise APIError(409,'review_required','Review reference code before executing it.')
        existing=connection.execute(select(checks).where(checks.c.package_id==identifier,checks.c.status.in_(('queued','running')))).mappings().one_or_none()
        if existing: return jsonable_encoder(dict(existing))
        row=connection.execute(insert(checks).values(id=uuid4(),package_id=identifier).returning(checks)).mappings().one()
        return jsonable_encoder(dict(row))


@router.post('/packages/{identifier}/publish')
def publish(identifier:UUID,teacher:Teacher):
    with app_engine().begin() as connection:
        connection.execute(text('SELECT pg_advisory_xact_lock(35423703)'))
        package=owned_package(connection,identifier,teacher['id'],True)
        passed=connection.execute(select(checks.c.id).where(checks.c.package_id==identifier,
            checks.c.status=='finished',checks.c.result['passed'].as_boolean().is_(True))).first()
        if not passed: raise APIError(409,'regression_required','A successful regression check is required.')
        snapshot=package['public_snapshot']; course_id=package['course_id']
        # 课程归属由服务端维护，不能用新的包接管其他教师或系统课程。
        course=connection.execute(select(courses).where(courses.c.id==course_id)).mappings().one_or_none()
        if course and course['owner_id']!=teacher['id']: raise APIError(403,'course_forbidden','This course is not yours.')
        if not course: connection.execute(insert(courses).values(id=course_id,title=package['title'],owner_id=teacher['id']))
        other=connection.execute(select(exercise_versions).where(exercise_versions.c.exercise_id==snapshot['exercise_id'])).mappings().all()
        if any(row['course_id']!=course_id for row in other): raise APIError(409,'exercise_conflict','Exercise identifier belongs to another course.')
        existing=next((row for row in other if row['version']==snapshot['version']),None)
        if existing:
            previous=connection.execute(select(packages.c.content_sha256).where(packages.c.status=='published',
                packages.c.public_snapshot['exercise_id'].astext==snapshot['exercise_id'],
                packages.c.public_snapshot['version'].astext==snapshot['version'])).scalars().all()
            if existing['content_sha256']!=canonical_hash(snapshot) or package['content_sha256'] not in previous:
                raise APIError(409,'published_version_conflict','Publish changed content as a new version.')
        else:
            connection.execute(insert(exercise_versions).values(exercise_id=snapshot['exercise_id'],version=snapshot['version'],
                course_id=course_id,snapshot=snapshot,content_sha256=canonical_hash(snapshot)))
        connection.execute(pg_insert(releases).values(course_id=course_id,exercise_id=snapshot['exercise_id'],active_version=snapshot['version'])
            .on_conflict_do_update(index_elements=[releases.c.course_id,releases.c.exercise_id],set_={'active_version':snapshot['version']}))
        connection.execute(update(packages).where(packages.c.id==identifier).values(status='published'))
        connection.execute(pg_insert(approvals).values(code_sha256=sha256(snapshot['starter_code'].encode()).hexdigest(),
            exercise_id=snapshot['exercise_id'],exercise_version=snapshot['version'],reviewed_by=teacher['id']).on_conflict_do_nothing())
        enqueue_index(connection,snapshot['exercise_id'],snapshot['version'])
        bind_concepts(connection,snapshot['exercise_id'],snapshot['version'],snapshot.get('concepts',[]))
        return {'status':'published','exercise_id':snapshot['exercise_id'],'version':snapshot['version']}


@router.post('/packages/{identifier}/material-index',status_code=202)
def retry_package_index(identifier:UUID,teacher:Teacher):
    with app_engine().begin() as connection:
        package=owned_package(connection,identifier,teacher['id'],True)
        if package['status']!='published':raise APIError(409,'publish_required','Publish the course before indexing it.')
        snapshot=package['public_snapshot']
        job=retry_index(connection,snapshot['exercise_id'],snapshot['version'])
        return {'job_id':str(job),'status':index_status(connection,snapshot['exercise_id'],snapshot['version'])['status']}


class Rollback(BaseModel):
    version:str=Field(min_length=1,max_length=32)


@router.post('/courses/{course_id}/exercises/{exercise_id}/rollback')
def rollback(course_id:str,exercise_id:str,body:Rollback,teacher:Teacher):
    with app_engine().begin() as connection:
        course=connection.execute(select(courses).where(courses.c.id==course_id,courses.c.owner_id==teacher['id'])).first()
        target=connection.execute(select(exercise_versions).where(exercise_versions.c.exercise_id==exercise_id,
            exercise_versions.c.version==body.version,exercise_versions.c.course_id==course_id)).first()
        if not course or not target: raise APIError(404,'course_not_found','Published version was not found.')
        connection.execute(update(releases).where(releases.c.course_id==course_id,releases.c.exercise_id==exercise_id).values(active_version=body.version))
    return {'active_version':body.version}


def reviewable_source(connection,identifier,teacher):
    row=connection.execute(select(workspace_versions,sessions.c.exercise_id,sessions.c.exercise_version,courses.c.owner_id)
        .join(sessions,workspace_versions.c.session_id==sessions.c.id)
        .join(exercise_versions,(exercise_versions.c.exercise_id==sessions.c.exercise_id)&(exercise_versions.c.version==sessions.c.exercise_version))
        .join(courses,courses.c.id==exercise_versions.c.course_id).where(workspace_versions.c.id==identifier)).mappings().one_or_none()
    if row is None or row['owner_id'] not in (None,teacher['id']):
        raise APIError(404,'workspace_not_found','Workspace was not found in a course you maintain.')
    return row


@router.get('/workspace-versions/{identifier}')
def source_preview(identifier:UUID,teacher:Teacher,response:Response):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        row=reviewable_source(connection,identifier,teacher)
        return jsonable_encoder({key:row[key] for key in ('id','code','code_sha256','exercise_id','exercise_version')})


@router.post('/workspace-versions/{identifier}/review')
def review_source(identifier:UUID,body:Reviewed,teacher:Teacher):
    with app_engine().begin() as connection:
        row=reviewable_source(connection,identifier,teacher)
        connection.execute(pg_insert(approvals).values(code_sha256=row['code_sha256'],exercise_id=row['exercise_id'],
            exercise_version=row['exercise_version'],reviewed_by=teacher['id']).on_conflict_do_nothing())
    return {'reviewed':True,'code_sha256':row['code_sha256']}
