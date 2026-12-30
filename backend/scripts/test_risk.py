import os,secrets,tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as tmp:
    password=secrets.token_urlsafe(20)
    os.environ.update(PMV_ISOLATED_TEST='1',GEMINI_API_KEY='',TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',ADMIN_PASSWORD=password,DATABASE_URL='sqlite:///'+Path(tmp).as_posix()+'/test.db')
    from app.main import app
    from app.database.db import query
    with patch('app.services.camera_manager.discover',return_value={}), TestClient(app) as c:
        def auth(name):
            token=c.post('/api/auth/login',json=dict(name=name,password=password)).json()['token']
            return dict(Authorization='Bearer '+token)
        root=auth('admin')
        url='/api/analytics/riesgo'
        assert c.get(url).status_code==401
        for role in ['FUNCIONARIO','OPERADOR']:
            c.post('/api/users',headers=root,json=dict(name=role,password=password,role=role)).raise_for_status()
            h=auth(role)
            assert c.get(url,headers=h).status_code==403
            assert c.put('/api/analytics/revision/1',headers=h,json=dict(level='NORMAL',kind='AUTO')).status_code==403
        sim=c.get(url+'?source=simulado',headers=root).json()
        assert sim['counts']==[2499,252,249] and sim['total']==3000
        assert len(sim['hourly'])==24 and sim['peaks']==[7,8]
        assert sum(sum(x[1:]) for x in sim['hourly'])==501
        assert list(map(sum,zip(*sim['objects'].values())))==sim['counts']
        print(sim['objects'])
        assert c.get(url,headers=root).json()['total']==0
        query("""INSERT INTO events(cid,camera,created,severity,report,digest,image)
            VALUES (0,'Demo','2026-11-15T01:15:00+00:00','URGENTE','test','test','test')""")
        path=url+'?day=2026-11-14'
        assert c.get(path,headers=root).json()['pending'][20]==1
        for level in ('ALERTA','SOSPECHOSO','NORMAL',None):
            c.put('/api/analytics/revision/1',headers=root,json=dict(level=level,kind='AUTO' if level else None)).raise_for_status()
            stats=c.get(path,headers=root).json()
            assert stats['total']==1
            assert stats['hourly'][20]==[int(level==s) for s in ('NORMAL','SOSPECHOSO','ALERTA')]
        assert c.get(url+'?day=2026-11-15',headers=root).json()['total']==0
        from app.services.triage import classify_pending
        classify_pending()
        assert c.get(url+'?source=historial',headers=root).json()['total']==1
        assert c.get(path,headers=root).json()['hourly'][20]==[0,0,1]
        assert query('SELECT estado FROM events')[0]['estado']=='PENDIENTE'
        # A missing observation is not a negative observation.
        hist=url+'?source=historial&java=true'
        first=c.get(hist,headers=root).json()
        assert first['java']['eventos'][0]['weka']=='SIN_DATOS'
        query("""INSERT INTO events(cid,camera,created,severity,report,digest,image)
            VALUES (7,'Demo 2','2026-11-16T18:00:00-05:00','MEDIA','- Clases presentes: MOTO','test','other')""")
        classify_pending(dict(ocupantes=2,placa='CUBIERTA'),2)
        result=c.get(hist,headers=root).json()
        assert result['total']==2 and result['counts']==[0,0,2],result['counts']
        signals=result['java']['eventos'][0]['variables']
        assert signals['ocupantes']=='2' and signals['placa']=='CUBIERTA'
        for model in ('cart','weka'):
            assert result['java'][model]['total']==2
            assert sum(result['java'][model]['pending'])==1
            assert sum(result['java'][model]['counts'])==1
        assert len(c.get(path+'&java=true',headers=root).json()['java']['eventos'])==1
        assert 'java' not in c.get(url+'?source=simulado&java=true',headers=root).json()
        assert c.get(hist,headers=h).status_code==403
        assert len(query("SELECT id FROM events WHERE estado='PENDIENTE'"))==2
        print('OK · S3, permisos, empates, hora de Lima, revisiones y separación de datos')
