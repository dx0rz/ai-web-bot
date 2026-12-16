"""Integration tests: run against a disposable MongoDB, never an existing database."""
import importlib
import os
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from pymongo import MongoClient

from app.demo import COOKIE, HARD_CAP, VISITOR_CAP, utc_now


class StubStream:
    def __enter__(self):
        return self

    def __exit__(self, *ignored):
        return None

    def __iter__(self):
        for value in ['First ', 'second']:
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=value))])


@pytest.fixture(scope='module')
def backend():
    uri = os.getenv('TEST_MONGO_URI')
    if not uri:
        pytest.skip('Set TEST_MONGO_URI to a local/disposable MongoDB')
    with pytest.MonkeyPatch.context() as env:
        env.setenv('APP_ENV','production')
        env.setenv('JWT_SECRET','demo-test-jwt-secret-for-integration-only')
        env.setenv('COOKIE_SECURE','true')
        env.setenv('MONGO_URI',uri)
        env.setenv('MONGO_DB_NAME',f'test_{uuid4().hex}')
        env.setenv('DEMO_MODE','true')
        env.setenv('OPENAI_BASE_URL','https://api.groq.com/openai/v1')
        env.setenv('OPENAI_MODEL','openai/gpt-oss-20b')
        env.setenv('OPENAI_API_KEY','test-only-no-external-api')
        m = importlib.import_module('app.main')
        original = m.openai_client.chat.completions.create
        calls = []
        def create(**kwargs):
            calls.append(kwargs)
            if kwargs['messages'][-1]['content'] == 'Force provider failure':
                raise RuntimeError('test-only-no-external-api')
            return StubStream()
        env.setattr(m.openai_client.chat.completions,'create',create)
        admin_email='demo-admin@example.org'
        m.users_col.insert_one({'email':admin_email,'username':'Test admin','role':'admin',
                                'password_hash':m.hash_password('fixture-password-not-a-secret')})
        try:
            with TestClient(m.app,base_url='https://testserver') as c:
                yield m,c,calls,admin_email
        finally:
            MongoClient(uri).drop_database(m.db.name)


def test_admin_protected_and_docs_hidden(backend):
    m,c,_,email=backend
    assert c.get('/').status_code==200
    for route in ('/admin','/admin/demo','/api/admin/demo','/api/admin/stats'):
        assert c.get(route).status_code==401
    assert c.get('/openapi.json').status_code==404
    assert c.get('/docs').status_code==404
    assert c.post('/api/admin/bootstrap-invite').status_code==403
    assert c.post('/api/auth/login',json={'email':email,'password':'fixture-password-not-a-secret'}).status_code==200
    assert c.get('/admin/demo').status_code==200
    assert c.patch('/api/admin/demo',json={'cap':HARD_CAP+1,'paused':False}).status_code==422
    assert c.post('/api/chat/stream',json={'message':'Not a public path'}).status_code==403
    assert c.post('/api/chat/upload',files={'files':('file.txt',b'a')},data={'session_id':'unused'}).status_code==403


def test_visitor_stream_and_failed_attempt(backend):
    m,c,calls,_=backend
    p=TestClient(m.app,base_url='https://testserver')
    assert p.get('/demo').status_code==200
    before=len(calls)
    for message in ('Force provider failure','One','Two'):
        r=p.post('/demo/stream',json={'message':message})
        assert r.status_code==200 and '"type": "meta"' in r.text
        assert 'test-only-no-external-api' not in r.text
        if message=='Force provider failure': assert 'temporarily unavailable' in r.text
        else: assert 'second' in r.text and '"type": "done"' in r.text
    assert p.post('/demo/stream',json={'message':'Too many'}).status_code==429
    assert len(calls)-before==VISITOR_CAP
    assert c.get('/api/admin/demo').json()['last_error']['status']=='provider_unavailable'


def test_global_cap_atomic_under_concurrent_visitors_and_pause(backend):
    m,c,calls,_=backend
    used=c.get('/api/admin/demo').json()['used']
    assert c.patch('/api/admin/demo',json={'cap':used+4,'paused':False}).status_code==200
    def ask(index):
        token=jwt.encode({'sub': f'{index:032x}', 'aud':'dx0rx-guest-demo', 'exp':int(utc_now().timestamp())+90},m.JWT_SECRET,algorithm='HS256')
        with TestClient(m.app,base_url='https://testserver') as p:
            return p.post('/demo/stream',headers={'Cookie':f'{COOKIE}={token}'},json={'message':'Parallel request'}).status_code
    before=len(calls)
    with ThreadPoolExecutor(max_workers=12) as pool:
        results=list(pool.map(ask,range(20)))
    assert results.count(200)==4, results
    assert results.count(429)==16, results
    assert len(calls)-before==4
    assert c.get('/api/admin/demo').json()['used']==used+4
    assert c.patch('/api/admin/demo',json={'cap':20,'paused':True}).status_code==200
    assert ask(999)==429
    assert c.patch('/api/admin/demo',json={'cap':20,'paused':False}).status_code==200
    assert ask(999)==200
    m.db.demo_state.delete_one({'_id':'singleton'})
    before=len(calls)
    p=TestClient(m.app,base_url='https://testserver')
    p.get('/demo')
    assert p.post('/demo/stream',json={'message':'Counter missing'}).status_code==503
    assert len(calls)==before
