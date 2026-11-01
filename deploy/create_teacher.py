"""创建本地维护者账户；不重置已有账户，不输出密码。"""
import argparse
import json
import os
import secrets
from uuid import uuid4
from sqlalchemy import create_engine,insert,select
from labguide_api.auth import users,password_hash
from labguide_api.database import ROOT,database_url

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--username',default='teacher');args=parser.parse_args()
    if not args.username.isascii() or not args.username.replace('-','').replace('_','').isalnum() or not 3<=len(args.username)<=40:
        raise SystemExit('名称需3–40个英文字母、数字、连字符或下划线。')
    engine=create_engine(database_url(admin=True),hide_parameters=True)
    path=ROOT/'.local/teacher-account.json'
    with engine.begin() as connection:
        if connection.execute(select(users.c.id).where(users.c.username==args.username.lower())).first():
            raise SystemExit('此账户已存在，未修改其角色或密码。')
        password=secrets.token_urlsafe(20)
        connection.execute(insert(users).values(id=uuid4(),username=args.username.lower(),password_hash=password_hash(password),role='teacher'))
        descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(descriptor,'w') as file:
            json.dump({'username':args.username.lower(),'password':password},file)
    engine.dispose()
    print('本地教师账户已创建。请自行打开 .local/teacher-account.json 查看登录信息；密码不会显示在终端或聊天。')
