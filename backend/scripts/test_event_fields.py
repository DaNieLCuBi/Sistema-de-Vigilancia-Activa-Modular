"""Synthetic events, real worker and DB, no external delivery."""
import csv,io,os,secrets,tempfile,time,threading
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np

with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(PMV_ISOLATED_TEST='1',TELEGRAM_ENABLED='0',TELEGRAM_BOT_TOKEN='',GEMINI_API_KEY='',
                      DATABASE_URL='sqlite:///'+Path(tmp).as_posix()+'/db',ADMIN_PASSWORD=secrets.token_hex(12))
    from app.services.camera_manager import manager
    from app.api.dataset import records,export,COLUMNS
    from app.database.db import init
    init()
    cam=SimpleNamespace(id=7,name='Ensayo',test=False,light='DIA',options={})
    template=dict(confianza=.85,inmediato=True)
    cases=[
        dict(id='M-9',tipo_evento='INFRACCION_MOTO',pasajeros=2,cascos_ocupantes=['CON CASCO','DESCONOCIDO'],
             placa_detectada='SI',permanencia_seg=5.2,pasadas_30min=1,velocidad_kmh=23.1),
        dict(id='P-12',tipo_objeto='PEATON',casco_peaton='NO',permanencia_seg=1.2,pasadas_30min=0),
        dict(id='P-5-9',tipo_evento='PELEA',tipo_objeto='GRUPO_PERSONAS',permanencia_seg=3.5),
        dict(id='A-3',tipo_evento='ARMA_EN_ESCENA',origen_arma='modelo_propio',gesto_arma=None),
        dict(id='MANUAL-1',manual=True,confianza=1),
    ]
    with patch('app.services.reportero.ARCHIVO_HISTORIAL',tmp+'/log.txt'),patch('app.api.dispatch.enqueue_push'):
        worker=threading.Thread(target=manager.audit,daemon=True)
        worker.start()
        for sample in cases:
            assert manager.submit(cam,np.full((180,320,3),100,dtype=np.uint8),dict(template,**sample))
        manager.jobs.put(None)
        worker.join(15)
        assert not worker.is_alive()
    entries=sorted(records(),key=lambda row:row['datos']['id'])
    assert len(entries)==len(cases),len(entries)
    moto,person,fight,weapon,manual=entries
    assert moto['datos']['ocupantes']==2 and moto['datos']['casco_peaton'] is None
    assert moto['datos']['placa'] is None and moto['observaciones']['placa_detectada']=='SI'
    assert moto['observaciones']['cascos_ocupantes']==['CON CASCO','DESCONOCIDO']
    assert moto['datos']['velocidad_kmh']==23.1 and moto['datos']['permanencia_seg']==5.2
    assert person['datos']['casco_peaton']=='NO' and person['datos']['pasadas_30min']==0
    assert fight['datos']['agresion']=='SI' and fight['datos']['permanencia_seg']==3.5
    assert weapon['observaciones']['origen_arma']=='modelo_propio'
    assert weapon['observaciones']['arma_detectada']=='SI' and weapon['datos']['gesto_arma'] is None
    assert manual['datos']['confianza'] is None
    rows=list(csv.DictReader(io.StringIO(export().body.decode('utf-8-sig'))))
    assert len(rows)==5 and all(list(r)==COLUMNS and len(r)==17 and not r['nivel_riesgo'] for r in rows)
    print('OK 5 events, 17 fields, DB and CSV, unknowns preserved')
