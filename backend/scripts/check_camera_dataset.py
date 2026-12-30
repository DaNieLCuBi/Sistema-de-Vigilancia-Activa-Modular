"""Local opt-in camera smoke test, isolated DB. Run with an explicit USB index."""
import os, sys, tempfile, secrets, time, csv, io
from pathlib import Path
from unittest.mock import patch
from datetime import datetime
from fastapi.testclient import TestClient

def check(index):
    with tempfile.TemporaryDirectory() as tmp:
        pwd=secrets.token_hex(12)
        os.environ.update(PMV_ISOLATED_TEST='1',ADMIN_PASSWORD=pwd,DATABASE_URL='sqlite:///'+Path(tmp).as_posix()+'/check.db',
                          GEMINI_API_KEY='',TELEGRAM_ENABLED='0',TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',YOLO_OFFLINE='true',YOLO_AUTOINSTALL='false')
        from app.main import app,manager
        from app.api.dataset import COLUMNS,DAYS,LIMA
        from app.database.db import init,query
        from app.api.cameras import Options
        init()
        query("INSERT INTO cameras(name,source,settings) VALUES('USB prueba',:src,:opts)",src=str(index),opts=Options(pose=False).model_dump_json())
        with patch('app.services.camera_manager.discover',return_value={}),patch('app.services.reportero.ARCHIVO_HISTORIAL',tmp+'/log.txt'),patch('app.api.dispatch.enqueue_push'),TestClient(app) as c:
            auth={'Authorization':'Bearer '+c.post('/api/auth/login',json=dict(name='admin',password=pwd)).json()['token']}
            for pose in (False,True):
                if pose:
                    c.put('/api/cameras/1/modo',headers=auth,json={'modo':'MODO_SISTEMA_2'}).raise_for_status()
                cam=manager.active[1]
                deadline=time.monotonic()+35
                while time.monotonic()<deadline:
                    if cam.dataset_sample and cam.engine and cam.engine[1]==pose and cam.jpeg:break
                    time.sleep(.15)
                else:raise AssertionError((cam.status,cam.ai_status))
                c.post('/api/manual/1',headers=auth).raise_for_status()
                manager.jobs.join()
                observations=0
                deadline=time.monotonic()+6
                while time.monotonic()<deadline and not observations:
                    response=c.post('/api/dataset/muestra/1',headers=auth)
                    if response.is_success:observations=response.json()['nuevas']
                    else:time.sleep(.25)
                print('pose',pose,'AI',cam.ai_status,'samples',observations,flush=True)
            manager.jobs.join()
            view=c.get('/api/dataset',headers=auth).json()
            stream=io.StringIO(c.get('/api/dataset/csv',headers=auth).content.decode('utf-8-sig'))
            reader=csv.DictReader(stream)
            rows=list(reader)
            assert reader.fieldnames==COLUMNS and len(COLUMNS)==17 and len(rows)>=2
            manual={r['id'] for r in query("SELECT id FROM events WHERE ml_features LIKE '%manual%'")}
            assert len(manual)==2
            for r in rows:
                dt=datetime.fromisoformat(r['fecha_hora']).astimezone(LIMA)
                assert len(r)==17 and int(r['hora'])==dt.hour and r['dia_semana']==DAYS[dt.weekday()]
                assert r['camara']=='USB prueba' and r['iluminacion'] in ('DIA','NOCHE','')
                assert not r['nivel_riesgo'] and not r['gesto_arma']
                if int(r['id']) in manual:assert not r['confianza']
            print('CSV',len(rows),'rows',len(reader.fieldnames),'columns','manual',len(manual),'labels',view['aptos'])
            print('nonempty', {k:sum(bool(r[k]) for r in rows) for k in COLUMNS})
if __name__=='__main__':
    check(int(sys.argv[1]))
