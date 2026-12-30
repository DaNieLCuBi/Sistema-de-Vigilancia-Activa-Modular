"""Run in a fresh Python process with backend on PYTHONPATH."""
import os
os.environ.update(PMV_ISOLATED_TEST='1',TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',GEMINI_API_KEY='')
import os, secrets, tempfile,time
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

def test_node():
    with tempfile.TemporaryDirectory() as tmp:
        password=secrets.token_urlsafe(18)
        os.environ.update(DATABASE_URL='sqlite:///'+Path(tmp).as_posix()+'/test.db',
                          ADMIN_PASSWORD=password,GEMINI_API_KEY='',TELEGRAM_BOT_TOKEN='')
        from app.main import app
        from app.services.camera_manager import manager
        with patch('app.services.camera_manager.discover',return_value={}), patch('app.api.monitoring.BASE',Path(tmp)), patch('app.services.reportero.ARCHIVO_HISTORIAL',tmp+'/registro_alertas.txt'), TestClient(app) as client:
            def login(name):
                res=client.post('/api/auth/login',json=dict(name=name,password=password))
                return {'Authorization':'Bearer '+res.json()['token']}
            root=login('admin')
            assert client.get('/api/experimental/alerts').status_code==401
            assert client.get('/api/experimental/alerts',headers=root).status_code==200
            from app.core import config
            from app.services import notificador
            with patch.object(config,'env_file',Path(tmp)/'.env'), patch.object(config,'TELEGRAM_BOT_TOKEN',''), patch.object(config,'TELEGRAM_CHAT_ID',''), patch.object(config,'GEMINI_API_KEY',''), patch.dict(os.environ), patch('app.services.notificador.requests.post') as post:
                values={'TELEGRAM_BOT_TOKEN':'123456:'+secrets.token_hex(20),'TELEGRAM_CHAT_ID':'123456789','GEMINI_API_KEY':secrets.token_hex(22)}
                endpoint='/api/admin/credenciales'
                assert client.get(endpoint).status_code==401
                result=client.post(endpoint,headers=root,json=values)
                assert result.is_success and all(v not in result.text for v in values.values())
                assert all(v in config.env_file.read_text() for v in values.values())
                assert client.post(endpoint,headers=root,json={'TELEGRAM_CHAT_ID':'987654321'}).is_success
                assert notificador.telegram_settings()==(values['TELEGRAM_BOT_TOKEN'],'987654321')
                assert client.post(endpoint,headers=root,json={'GEMINI_API_KEY':'bad\nX=1'}).status_code==422
                assert values['GEMINI_API_KEY'] not in client.get(endpoint,headers=root).text
                post.return_value.status_code=200
                post.return_value.json.return_value={'ok':True}
                assert client.post('/api/admin/probar_telegram',headers=root).is_success
                assert post.call_args.kwargs['data']['chat_id']=='987654321'
                from app.services.reportero import ReporteroIA
                with patch('app.services.reportero.genai.Client') as client_factory:
                    reporter=ReporteroIA()
                    new_key=secrets.token_hex(24)
                    assert client.post(endpoint,headers=root,json={'GEMINI_API_KEY':new_key}).is_success
                    reporter._refresh()
                    assert client_factory.call_args.kwargs['api_key']==new_key
                    assert client_factory.call_count==2

            assert client.get('/api/cameras').status_code==401
            for i in [1,2]:
                assert client.post('/api/cameras',headers=root,json=dict(name='Demo '+str(i),source='test:'+str(i),settings=dict(ubicacion='Cruce A',lat=-12.1,lon=-77.2))).is_success
            for role in ['OPERADOR','FUNCIONARIO']:
                body=dict(name=role,role=role,password=password,cameras=[1],control=[1])
                uid=client.post('/api/users',headers=root,json=body).json()['id']
                h=login(role)
                assert client.get('/api/experimental/alerts',headers=h).status_code==(403 if role=='OPERADOR' else 200)
                if role=='FUNCIONARIO':
                    with patch.object(manager.active[1], 'experimental', True), patch.object(manager.active[2], 'experimental', True):
                        for cid in (1,2):
                            manager.active[cid].lab.history.append(dict(fecha='2026-12-24T12:00:00-05:00'))
                        rows=client.get('/api/experimental/alerts',headers=h).json()
                        assert [row['cid'] for row in rows]==[1]
                        data=client.get('/api/analytics',headers=root).json()
                        assert len(data['experimental'])==2 and not data['cameras']
                assert len(client.get('/api/cameras',headers=h).json())==1
                assert client.get('/api/admin/credenciales',headers=h).status_code==403
                assert client.post('/api/admin/credenciales',headers=h,json={}).status_code==403
                assert client.post('/api/admin/probar_telegram',headers=h).status_code==403
                assert client.post('/api/dispositivo',headers=h,json={'dispositivo':'cpu'}).status_code==403
                assert client.put('/api/cameras/1/modo',headers=h,json={'modo':'MODO_SISTEMA_1'}).status_code==403
                assert client.get('/api/estado',headers=h).status_code==(403 if role=='OPERADOR' else 200)
                for path in ['analytics','users','video_feed/1?extra=2','video_feed/2','cameras/discover']:
                    assert client.get('/api/'+path,headers=h).status_code==403
                assert client.put('/api/level/3',headers=h).status_code==403
                operator=role=='OPERADOR'
                assert client.get('/api/alerts',headers=h).status_code==(403 if operator else 200)
                assert client.patch('/api/cameras/1',headers=h,json={}).status_code==(403 if operator else 200)
                if operator:
                    assert client.post('/api/manual/1',headers=h).status_code==403
                assert client.put('/api/users/'+str(uid),headers=root,json=body).is_success
                assert client.get('/api/auth/me',headers=h).status_code==401
                assert client.delete('/api/users/'+str(uid),headers=root).is_success
            import asyncio
            from types import SimpleNamespace
            from app.api.monitoring import feed
            from app.core.security import resolve
            async def check_feed():
                req=SimpleNamespace(headers={'authorization':root['Authorization']})
                stream=feed(1,req,'2',resolve(root['Authorization'][7:])).body_iterator
                try:
                    for cid in [1,2]:
                        chunk=await asyncio.wait_for(anext(stream),2)
                        assert f'X-Camera: {cid}'.encode() in chunk
                        assert chunk.split(b'\r\n\r\n',1)[1].startswith(b'\xff\xd8')
                finally:
                    await stream.aclose()
            asyncio.run(check_feed())
            assert all(c.jpeg and c.thread.is_alive() for c in manager.active.values())
            assert client.post('/api/manual/1',headers=root).status_code==202
            manager.jobs.join()
            eid=client.get('/api/alerts',headers=root).json()[0]['id']
            assert client.get(f'/api/alerts/{eid}/image',headers=root).content.startswith(b'\xff\xd8')
            assert client.post('/api/cameras',headers=root,json=dict(name='Sin GPS',source='rtsp://example.invalid/x')).status_code==422
            for name,cams in [('agente1',[1]),('agente2',[2])]:
                login=dict(name=name,password=password)
                assert client.post('/api/users',headers=root,json=dict(**login,role='AGENTE',cameras=cams)).is_success
                token=client.post('/api/auth/agente',json=login).json()['token']
                auth={'Authorization':'Bearer '+token}
                rows=client.get('/api/despacho',headers=auth).json()
                with patch('app.api.dispatch.BASE',Path(tmp)):
                    photo=client.get(f'/api/despacho/{eid}/foto',headers=auth)
                if cams==[1]:
                    assert rows[0]['ubicacion']=='Cruce A' and rows[0]['lat']==-12.1 and not rows[0]['ubicacion_actual']
                    assert rows[0]['medio']=='foto' and photo.content.startswith(b'\xff\xd8')
                    assert client.put('/api/cameras/1',headers=root,json=dict(name='Nueva',settings=dict(ubicacion='Cruce B',lat=-11,lon=-76))).is_success
                    assert client.get('/api/despacho',headers=auth).json()[0]['ubicacion']=='Cruce A'
                else:
                    assert not rows and photo.status_code==403
            host={'host':'prueba.trycloudflare.com'}
            assert client.get('/dashboard.html',headers=host).status_code==404
            assert client.get('/app-ciudadana.html',headers=host).status_code==200
            assert client.put('/api/level/3',headers=root).is_success
            assert client.get('/api/analytics',headers=root).json()['level']==3
            assert client.delete('/api/users/1',headers=root).status_code==409
            assert client.get('/').is_success
            print('OK: RBAC, revocation, cameras, audit, SHA-256, level, frontend')

if __name__=='__main__':
    test_node()

