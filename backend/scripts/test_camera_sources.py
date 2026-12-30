"""Run separately with backend on PYTHONPATH. No network or physical device required."""
import os
os.environ.update(PMV_ISOLATED_TEST='1',TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',GEMINI_API_KEY='')
import os, tempfile, time, secrets
from pathlib import Path
from unittest.mock import patch, Mock
import cv2
import numpy as np
from fastapi.testclient import TestClient

def wait_for(fn,seconds=10):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if fn():
            return
        time.sleep(.1)
    raise AssertionError('Timeout esperando una imagen procesada')

def test_sources():
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        password=secrets.token_urlsafe(16)
        os.environ.update(ADMIN_PASSWORD=password,DATABASE_URL='sqlite:///'+base.as_posix()+'/test.db',
                          TELEGRAM_BOT_TOKEN='',GEMINI_API_KEY='',YOLO_AUTOINSTALL='false',YOLO_OFFLINE='true')
        from app.main import app
        from app.api.cameras import Options
        from app.database.db import init,query
        from app.services import camera_manager as cm
        from app.services import detector
        init()
        query("INSERT INTO cameras(name,source,settings) VALUES ('Test','test:1',:s)",s=Options().model_dump_json())
        def login(client):
            data=client.post('/api/auth/login',json={'name':'admin','password':password}).json()
            return {'Authorization':'Bearer '+data['token']}
        img=np.zeros((360,640,3),np.uint8)
        cap=Mock()
        cap.read.return_value=(True,img)
        cap.get.return_value=12
        model=Mock(pose_thread=None,dataset_tracks={},modelo_inferencia='simulado.pt',clases_general={0:'persona'},model_casco=None,model_armas=None,tracked_pose=None)
        model.analizar_fotograma.side_effect=lambda frame:(frame,[dict(id='TEST',confianza=.95)])
        model.conteos_escena={'personas_detectadas':2}
        with patch.object(cm,'discover',return_value={1:'USB 1',0:'USB 0'}), patch.object(cm,'open_source',return_value=cap), patch.object(detector,'DetectorVial',return_value=model), patch('app.services.reportero.ReporteroIA') as reporter:
            reporter.return_value.procesar_alerta_con_retorno.return_value=('test.jpg',dict(confirmado=True,severidad='MEDIA',resumen='Prueba',sha256='test'))
            for _ in range(2):
                with TestClient(app) as client:
                    headers=login(client)
                    wait_for(lambda: len(cm.manager.active)==1 and 2 in cm.manager.active and cm.manager.active[2].jpeg and cm.manager.active[2].scene)
                    rows=client.get('/api/cameras',headers=headers).json()
                    assert len(rows)==2 and rows[0]['name']=='USB 0' and rows[1]['status']=='Pausada'
                    assert client.get('/api/analytics',headers=headers).json()['cameras'][0]['total']['personas_detectadas']>=2
                    assert client.get('/api/snapshot/2',headers=headers).status_code==200
                    cm.manager.jobs.join()
                    alert=client.get('/api/alerts',headers=headers).json()[0]
                    assert alert['cid']==2
                    assert alert['observaciones']['modelo_inferencia']=='simulado.pt'
            print('OK USB 0, prioridad, reinicio sin duplicados, alerta S2 y estadísticas')
        query('DELETE FROM cameras WHERE id=2')
        (base/'videos').mkdir()
        video=cv2.VideoWriter(str(base/'videos'/'clip.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),10,(640,360))
        assert video.isOpened()
        for i in range(12):
            cv2.circle(img,(20*i,180),12,(0,210,155),-1)
            video.write(img)
        video.release()
        with patch.object(cm,'discover',return_value={}), patch('app.api.cameras.BASE',base), patch.object(cm.config,'BASE',base), TestClient(app) as client:
            headers=login(client)
            assert cm.manager.active[1].test
            result=client.post('/api/cameras',headers=headers,json=dict(name='Video',source='clip.mp4',settings=dict(lat=-12,lon=-77,ubicacion='Prueba')))
            assert result.is_success,result.text
            cid=result.json()['id']
            cam=cm.manager.active[cid]
            wait_for(lambda: cam.jpeg and cam.scene,90)
            caps=next(x for x in client.get('/api/cameras',headers=headers).json() if x['id']==cid)['capacidades']
            assert caps['casco']==caps['arma_fuego']=='No disponible'
            assert client.get('/api/snapshot/'+str(cid),headers=headers).is_success
            assert any(c['id']==cid and c['scene'] for c in client.get('/api/analytics',headers=headers).json()['cameras'])
            assert client.put(f'/api/cameras/{cid}/modo',headers=headers,json={'modo':'MODO_SISTEMA_1'}).is_success
            assert client.post('/api/dispositivo',headers=headers,json={'dispositivo':'cpu'}).is_success
            wait_for(lambda: cam.engine==('cpu',False) and cam.ai_status=='Activa' and cam.status=='En vivo',90)
            old=cam.jpeg
            wait_for(lambda: cam.jpeg is not old and cam.jpeg is not None,60)
            assert cm.manager.active[cid] is cam
            assert client.get('/api/estado',headers=headers).json()['activo']=='cpu'
            if cm.manager.cuda:
                assert client.post('/api/dispositivo',headers=headers,json={'dispositivo':'cuda:0'}).is_success
                wait_for(lambda: cam.engine==('cuda:0',False) and cam.ai_status=='Activa' and cam.status=='En vivo',90)
                assert cm.manager.active[cid] is cam
            assert client.post('/api/cameras',headers=headers,json=dict(name='RTSP' ,source='rtsp://example.invalid/live',settings={'enabled':False,'lat':-12,'lon':-77,'ubicacion':'Prueba'})).is_success
            print('OK MP4, inferencia real, captura, S3 y registro RTSP pausado')

if __name__=='__main__':
    test_sources()
