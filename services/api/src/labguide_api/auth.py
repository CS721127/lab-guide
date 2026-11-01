"""本地账户，密码使用 scrypt，数据库只保存令牌哈希。"""
from hashlib import sha256,scrypt
import hmac
import os
import secrets
from uuid import NAMESPACE_URL,UUID,uuid4,uuid5

from dotenv import dotenv_values
from fastapi import APIRouter,Request,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import Column,DateTime,String,Table,Text,Uuid,delete,func,insert,select,text
from sqlalchemy.exc import IntegrityError

from labguide_api.database import ROOT,app_engine
from labguide_api.errors import APIError
from labguide_api.tables import metadata

router=APIRouter(tags=['accounts'])
LOCAL_OWNER_ID=uuid5(NAMESPACE_URL,'labguide:local-development-owner')
users=Table('users',metadata,Column('id',Uuid,primary_key=True),Column('username',String(40)),
    Column('password_hash',Text),Column('role',String(16)))
logins=Table('auth_sessions',metadata,Column('token_hash',String(64),primary_key=True),
    Column('user_id',Uuid),Column('expires_at',DateTime(timezone=True)))


def password_hash(password):
    salt=secrets.token_bytes(16)
    digest=scrypt(password.encode(),salt=salt,n=16384,r=8,p=1,dklen=32)
    return salt.hex()+':'+digest.hex()


def password_matches(password,stored):
    try:
        salt,digest=stored.split(':')
        actual=scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1,dklen=32)
        return hmac.compare_digest(actual.hex(),digest)
    except (ValueError,TypeError): return False


def current_principal(request:Request):
    if hasattr(request.state,'principal'): return request.state.principal
    authorization=request.headers.get('Authorization','')
    if authorization:
        if not authorization.startswith('Bearer ') or len(authorization)>200:
            raise APIError(401,'identity_required','Log in again.')
        digest=sha256(authorization[7:].encode()).hexdigest()
        with app_engine().connect() as connection:
            row=connection.execute(select(users).join(logins,users.c.id==logins.c.user_id).where(
                logins.c.token_hash==digest,logins.c.expires_at>func.clock_timestamp())).mappings().one_or_none()
        if row is None: raise APIError(401,'identity_required','Log in again.')
        principal={'id':row['id'],'username':row['username'],'role':row['role'],'authenticated':True}
    else:
        local=dotenv_values(ROOT/'.env',interpolate=False)
        if os.environ.get('LABGUIDE_AUTH_REQUIRED',local.get('LABGUIDE_AUTH_REQUIRED','0'))=='1':
            raise APIError(401,'identity_required','Log in to access this workspace.')
        principal={'id':LOCAL_OWNER_ID,'username':'本机单人工作区','role':'student','authenticated':False}
    request.state.principal=principal
    return principal


def teacher_principal(request:Request):
    principal=current_principal(request)
    if principal['role']!='teacher' or not principal['authenticated']:
        raise APIError(403,'teacher_required','Teacher account required.')
    return principal


def rate_limit(request):
    bucket=request.client.host if request.client else 'local'
    with app_engine().begin() as connection:
        attempts=connection.execute(text('''INSERT INTO auth_attempts(bucket,window_started,attempts)
            VALUES (:bucket,clock_timestamp(),1) ON CONFLICT(bucket) DO UPDATE SET
            attempts=CASE WHEN auth_attempts.window_started<clock_timestamp()-INTERVAL '15 minutes' THEN 1 ELSE auth_attempts.attempts+1 END,
            window_started=CASE WHEN auth_attempts.window_started<clock_timestamp()-INTERVAL '15 minutes' THEN clock_timestamp() ELSE auth_attempts.window_started END
            RETURNING attempts'''),{'bucket':bucket}).scalar_one()
    if attempts>10: raise APIError(429,'login_rate_limited','Too many attempts. Retry later.')


class Credentials(BaseModel):
    model_config=ConfigDict(extra='forbid')
    username:str=Field(min_length=3,max_length=40,pattern=r'^[A-Za-z0-9_.-]+$')
    password:str=Field(min_length=8,max_length=128,repr=False)


@router.post('/auth/register',status_code=201)
def register(body:Credentials,request:Request):
    rate_limit(request)
    identifier=uuid4()
    try:
        with app_engine().begin() as connection:
            connection.execute(insert(users).values(id=identifier,username=body.username.lower(),
                password_hash=password_hash(body.password),role='student'))
    except IntegrityError:
        raise APIError(409,'username_taken','Choose another username.') from None
    return {'id':str(identifier),'username':body.username.lower(),'role':'student'}


@router.post('/auth/login')
def login(body:Credentials,request:Request,response:Response):
    rate_limit(request)
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        user=connection.execute(select(users).where(users.c.username==body.username.lower())).mappings().one_or_none()
    stored=user['password_hash'] if user else '00'*16+':'+'00'*32
    if not password_matches(body.password,stored) or user is None:
        raise APIError(401,'login_failed','Username or password is incorrect.')
    token=secrets.token_urlsafe(32)
    with app_engine().begin() as connection:
        connection.execute(insert(logins).values(token_hash=sha256(token.encode()).hexdigest(),user_id=user['id'],
            expires_at=func.clock_timestamp()+text("INTERVAL '12 hours'")))
    return {'token':token,'user':{'id':str(user['id']),'username':user['username'],'role':user['role']},'expires_in':43200}


@router.get('/auth/me')
def me(request:Request,response:Response):
    response.headers['Cache-Control']='no-store'
    result=current_principal(request)
    return {**result,'id':str(result['id'])}


@router.post('/auth/logout',status_code=204)
def logout(request:Request):
    current_principal(request)
    token=request.headers.get('Authorization','')[7:]
    with app_engine().begin() as connection:
        connection.execute(delete(logins).where(logins.c.token_hash==sha256(token.encode()).hexdigest()))
    return Response(status_code=204)
