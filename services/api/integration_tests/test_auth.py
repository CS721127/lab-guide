from uuid import uuid4
import asyncio

from httpx import ASGITransport,AsyncClient
from sqlalchemy import create_engine,text

from labguide_api.database import database_url
from labguide_api.main import app


def test_two_real_accounts_cannot_read_each_others_learning_sessions():
    names=['probe-'+uuid4().hex[:16] for _ in range(2)]
    async def scenario():
        async with AsyncClient(transport=ASGITransport(app=app,client=('127.9.8.7',1234)),base_url='http://127.0.0.1') as client:
            tokens=[]
            for name in names:
                created=await client.post('/auth/register',json={'username':name,'password':'Synthetic-password-123!'})
                assert created.status_code==201,created.text
                logged=await client.post('/auth/login',json={'username':name,'password':'Synthetic-password-123!'})
                assert logged.status_code==200,logged.text
                tokens.append(logged.json()['token'])
            headers={'Authorization':'Bearer '+tokens[0],'Idempotency-Key':str(uuid4())}
            created=await client.post('/sessions',headers=headers,json={'exercise_id':'c-file-001','exercise_version':'1.0.0'})
            assert created.status_code==201,created.text
            identifier=created.json()['id']
            denied=await client.get('/sessions/'+identifier,headers={'Authorization':'Bearer '+tokens[1]})
            assert denied.status_code==404
            assert (await client.get('/auth/me',headers={'Authorization':'Bearer '+tokens[0]})).json()['role']=='student'
            assert (await client.post('/auth/logout',headers={'Authorization':'Bearer '+tokens[0]})).status_code==204
            assert (await client.get('/sessions/'+identifier,headers={'Authorization':'Bearer '+tokens[0]})).status_code==401
    engine=create_engine(database_url(admin=True),hide_parameters=True)
    try:
        from labguide_api.course_import import import_sample_course
        import_sample_course()
        asyncio.run(scenario())
    finally:
        with engine.begin() as connection:
            for name in names:
                owner=connection.execute(text('SELECT id FROM users WHERE username=:name'),{'name':name}).scalar_one_or_none()
                if owner:
                    connection.execute(text('DELETE FROM request_intents WHERE owner_id=:id'),{'id':owner})
                    connection.execute(text('DELETE FROM sessions WHERE owner_id=:id'),{'id':owner})
                    connection.execute(text('DELETE FROM users WHERE id=:id'),{'id':owner})
            connection.execute(text("DELETE FROM auth_attempts WHERE bucket='127.9.8.7'"))
        engine.dispose()
