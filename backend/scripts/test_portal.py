import os,tempfile,secrets,base64,json,hashlib
from pathlib import Path
from unittest.mock import patch
import cv2,numpy as np
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    pwd=secrets.token_urlsafe(20)
    os.environ.update(PMV_ISOLATED_TEST='1',ADMIN_PASSWORD=pwd,DATABASE_URL='sqlite:///'+root.as_posix()+'/test.db',TELEGRAM_BOT_TOKEN='',GEMINI_API_KEY='')
    from app.main import app
    from app.core import config
    from app.database.db import init
    init()
    with patch.object(config,'BASE',root),patch('app.api.dispatch.BASE',root),patch('app.api.monitoring.BASE',root),patch('app.services.camera_manager.discover',return_value={}),TestClient(app) as c:
        def bearer(r):
            return {'Authorization':'Bearer '+r.json()['token']}
        admin=bearer(c.post('/api/auth/login',json=dict(name='admin',password=pwd)))
        for path in ['app-ciudadana.html','sw.js','manifest.json','app-ciudadana.js','styles-pwa.css','ciudad0.svg']:
            assert c.get('/'+path).status_code==200
        assert len(c.get('/api/noticias').json())==4
        print('Directorio',len(c.get('/api/ciudadano/contactos').json()))
        story=dict(titulo='Aviso',resumen='Texto',contenido='Detalle',categoria='Seguridad')
        assert c.post('/api/noticias',json=story).status_code==401
        n=c.post('/api/noticias',headers=admin,json=story).json()['id']
        assert len(c.get('/api/noticias').json())==4
        assert c.put('/api/noticias/'+str(n),headers=admin,json=dict(story,publicado=True)).is_success
        assert len(c.get('/api/noticias').json())==5
        assert c.delete('/api/noticias/'+str(n),headers=admin).is_success
        uid=c.post('/api/users',headers=admin,json=dict(name='patrulla',role='AGENTE',password=pwd)).json()['id']
        creds=dict(name='patrulla',password=pwd)
        assert c.post('/api/auth/login',json=creds).status_code==403
        assert c.post('/api/auth/agente',json=dict(name='admin',password=pwd)).status_code==403
        assert c.post('/api/auth/agente-turno',json={'pin':'12345678'}).status_code in (404,405)
        agent=bearer(c.post('/api/auth/agente',json=creds))
        for path in ['cameras','analytics','alerts','users','admin/credenciales','noticias/gestion']:
            assert c.get('/api/'+path,headers=agent).status_code==403,path
        assert c.get('/api/despacho',headers=admin).status_code==403
        assert c.post('/api/despacho/push',headers=agent,json={'endpoint':'http://localhost'}).status_code==422
        assert c.post('/api/despacho/push',headers=agent,json={'endpoint':'https://fcm.googleapis.com/test'}).is_success
        headers={'X-Reporte':base64.b64encode(json.dumps(dict(categoria='Limpieza / Basura / Desmonte',descripcion='Prueba',lat=-12,lon=-77)).encode()).decode()}
        jpg=cv2.imencode('.jpg',np.zeros((96,128,3),np.uint8))[1].tobytes()
        with patch('app.api.dispatch.requests.post') as send:
            res=c.post('/api/ciudadano/reportar',content=jpg,headers=headers)
            assert res.status_code==201,res.text
            assert send.called
        assert res.json()['sha256']==hashlib.sha256(jpg).hexdigest()
        alert=c.get('/api/alerts',headers=admin).json()[0]
        assert alert['cid']==0 and alert['auto_nivel']=='POR VERIFICAR'
        first=c.get('/api/despacho',headers=agent)
        assert first.json()[0]['lat']==-12
        conditional={**agent,'If-None-Match':first.headers['etag']}
        assert c.get('/api/despacho',headers=conditional).status_code==304
        url='/api/despacho/'+str(res.json()['id'])
        assert c.post(url+'/cerrar',content=jpg,headers=agent).status_code==403
        assert c.post(url+'/tomar',headers=agent).is_success
        assert c.get('/api/despacho',headers=conditional).json()[0]['estado']=='EN ATENCION'
        assert c.post(url+'/tomar',headers=agent).status_code==409
        assert c.post(url+'/cerrar',content=jpg,headers=agent).is_success
        assert c.get(url+'/foto?cierre=1',headers=admin).content==jpg
        assert not c.get('/api/despacho',headers=agent).json()
        assert c.get('/api/despacho?history=true',headers=agent).json()[0]['estado']=='CERRADO'
        file=root/'movie.mp4'
        writer=cv2.VideoWriter(str(file),cv2.VideoWriter_fourcc(*'mp4v'),10,(160,120))
        for _ in range(5):writer.write(np.zeros((120,160,3),np.uint8))
        writer.release()
        with patch('app.api.dispatch.requests.post'):
            result=c.post('/api/ciudadano/reportar',content=file.read_bytes(),headers=headers)
            assert result.status_code==201
            assert c.get('/api/alerts/'+str(result.json()['id'])+'/image',headers=admin).content==file.read_bytes()
        print('OK portal, noticias, contraseña, JWT, RBAC, push simulado, reporte, asignación, cierre y evidencia')
