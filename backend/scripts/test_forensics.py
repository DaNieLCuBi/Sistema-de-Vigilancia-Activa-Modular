import hashlib,os,tempfile,secrets,time
from pathlib import Path
from unittest.mock import patch
import cv2,numpy as np
from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    pwd=secrets.token_urlsafe(20)
    os.environ.update(PMV_ISOLATED_TEST='1',ADMIN_PASSWORD=pwd,DATABASE_URL='sqlite:///'+base.as_posix()+'/test.db',
                      TELEGRAM_BOT_TOKEN='',GEMINI_API_KEY='',MIN_FREE_MB='0')
    from app.main import app
    from app.database.db import query
    from app.core import config
    from app.services import forensics as lab
    from app.services.capabilities import status,wrist_candidate
    from types import SimpleNamespace as NS
    from app.core.config import perfil_operativo
    assert [perfil_operativo(i)['n_confirmar'] for i in (1,2,3)]==[12,8,4]
    assert {perfil_operativo(i)['arma'] for i in (1,2,3)}=={.65}
    from lab_metrics import scores
    assert scores(2,1,1)['f1']==.66667 and scores(0,0,0)['f1'] is None
    cam=NS(status='En vivo',ai_status='Activa',experimental=False,test=False,
           capability_snapshot=(time.monotonic(),False,{'personas':0,'motos':None}))
    assert status(cam,False)['personas']=='0 detecciones'
    assert status(cam,False)['arma_fuego']=='No disponible'
    assert status(cam,False)['motos']=='Desconocido'
    cam.experimental=True
    assert status(cam,False)['personas']=='Experimental'
    cam.status='Reconectando'
    assert status(cam,False)['personas']=='Desconocido'
    points=np.zeros((2,17,3))
    points[0,9]=[12,13,.92]
    result=NS(boxes=NS(id=np.array([8,9])),keypoints=NS(data=points))
    assert wrist_candidate(result,[10,10,20,20])=='P-8'
    points[1,10]=[14,14,.8]
    assert wrist_candidate(result,[10,10,20,20]) is None
    with patch('app.services.camera_manager.discover',return_value={}),patch.object(config,'BASE',base),TestClient(app) as c:
        def login(name):
            return {'Authorization':'Bearer '+c.post('/api/auth/agente' if name=='AGENTE' else '/api/auth/login',json=dict(name=name,password=pwd)).json()['token']}
        root=login('admin')
        spec=c.get('/api/forense/especificacion',headers=root).json()['contenido']
        assert 'RF-06' in spec and 'RNF-05' in spec and 'FIN ESPECIFICACION' not in spec
        assert 'Todos sospechosos' not in spec and '19,7' in spec
        (base/'evidencias').mkdir(exist_ok=True)
        file=base/'evidencias'/'test.jpg'
        cv2.imwrite(str(file),np.zeros((80,100,3),np.uint8))
        data=file.read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        query("INSERT INTO events(cid,camera,created,severity,report,digest,image) VALUES(0,'Prueba','2026-01-01T02:00:00+00:00','MEDIA','Prueba',:d,'test.jpg')",d=digest)
        original=query('SELECT * FROM events')
        path='/api/forense/1'
        for role in ('OPERADOR','FUNCIONARIO','AGENTE'):
            assert c.post('/api/users',headers=root,json=dict(name=role,role=role,password=pwd,cameras=[],control=[])).is_success
            for headers,code in [({},401),(login(role),403)]:
                for url in [path+'/expediente','/api/forense/opciones','/api/forense/especificacion','/api/dataset/csv','/api/admin/credenciales']:
                    assert c.get(url,headers=headers).status_code==code
                assert c.post(path,headers=headers,json={'modelo':'opencv'}).status_code==code
                assert c.put('/api/level/1',headers=headers).status_code==code
        assert c.post(path,headers=root,json=dict(modelo='../best.pt')).status_code==422
        for i in range(2):
            r=c.post(path,headers=root,json=dict(modelo='opencv',zona='cabeza',roi=[0,0,.5,.5],filtro=True))
            assert r.status_code==202,r.text
            assert c.get(path+'/estado/'+r.json()['run_id'],headers=root).is_success
            for _ in range(60):
                doc=c.get(path+'/expediente',headers=root).json()
                if all(x['state']=='REVISION_HUMANA' for x in doc['corridas']):break
                time.sleep(.05)
            assert doc['fecha'].startswith('2025-12-31T21')
            assert len(doc['corridas'])==i+1
            for item in doc['corridas']:
                assert item['digest']==lab.sha(lab.canonical(item['registro']).encode())
        assert len({x['digest'] for x in doc['corridas']})==2
        assert doc['integridad']=='VERIFICADA'
        assert file.read_bytes()==data and original==query('SELECT * FROM events')
        assert query("SELECT * FROM audit_log WHERE role='OPERADOR' AND status=403")
        assert query("SELECT * FROM audit_log WHERE role='ADMIN' AND status=202")
        assert not query('SELECT * FROM ml_samples')
        print('OK RBAC, custodia, dos versiones, Lima, bitácora, disponibilidad y muñecas')
