import os,tempfile,secrets,json,csv,io,time
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as tmp:
    pwd=secrets.token_hex(10)
    os.environ.update(PMV_ISOLATED_TEST="1",ADMIN_PASSWORD=pwd,DATABASE_URL="sqlite:///"+Path(tmp).as_posix()+"/db",TELEGRAM_BOT_TOKEN="",GEMINI_API_KEY="")
    from app.main import app,manager
    from app.database.db import query
    from app.api import dataset
    from app.services.measurements import Tracks
    tr=Tracks()
    for stamp,x in enumerate((10,50,90)):
        val=tr.update({'M-1':dict(box=[x,0,x,1],tipo_objeto='MOTO')},stamp,100,{'distancia_m':10})['M-1']
    assert val['pasadas_30min']==1 and val['permanencia_seg']==2 and val['velocidad_kmh']==43.2,val
    with patch.object(manager,'start'),patch.object(manager,'close'),patch.object(dataset,'RESULTS',Path(tmp)/'outputs'),TestClient(app) as c:
        h={'Authorization':'Bearer '+c.post('/api/auth/login',json={'name':'admin','password':pwd}).json()['token']}
        assert c.get('/api/dataset').status_code==401
        assert c.post('/api/dataset/entrenar',headers=h).status_code==422
        cam=SimpleNamespace(test=False,name='C1',track_epoch=0,dataset_sample=(time.monotonic(),'DIA',{'P-1':{'tipo_objeto':'PEATON','permanencia_seg':0}},'2026-12-01T00:00:00-05:00'))
        with patch.dict(manager.active,{1:cam}):
            assert c.post('/api/dataset/muestra/1',headers=h).json()['nuevas']==1
            assert c.post('/api/dataset/muestra/1',headers=h).json()['nuevas']==0
        assert c.put('/api/dataset/revision/-1',headers=h,json={'tipo_objeto':'PEATON','gesto_arma':'NO','nivel_riesgo':'NORMAL'}).is_success
        for i in range(60):
            f={'tipo_objeto':'MOTO','ocupantes':i%3+1,'confianza':.7}
            query("""INSERT INTO events(cid,created,camera,report,severity,image,digest,ml_features,nivel_riesgo)
              VALUES(1,:t,'Test','','MEDIA','img',:d,:f,:n)""",t=f'2026-12-02T13:{i:02d}:00-05:00',d=str(i//2 if i<2 else i),f=json.dumps(f),n=dataset.LEVELS[i%3])
        rows=list(csv.reader(io.StringIO(c.get('/api/dataset/csv?validado=true',headers=h).content.decode('utf-8-sig'))))
        # Two matching hashes with conflicting labels are both excluded.
        assert all(r[0] not in ('1','2') for r in rows[1:])
        assert len(rows)==60 and all(len(r)==17 for r in rows)
        res=c.post('/api/dataset/entrenar',headers=h)
        assert res.is_success,res.text
        metrics=res.json()
        assert metrics['prueba']==12 and all(sum(map(sum,m['matriz']))==12 for m in metrics['modelos'].values())
        assert (dataset.RESULTS/metrics['version']/'j48.model').is_file()
        print('OK 17 columnas, captura, calibración, revisión, separación temporal y entrenamiento Java CART/J48')
