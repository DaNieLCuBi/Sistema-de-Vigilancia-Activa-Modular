"""Administrator-only, real observations and offline supervised training."""
import csv, io, json, os, re, subprocess, tempfile, time
from datetime import datetime
from pathlib import Path
from typing import Literal
from collections import Counter
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, ConfigDict
from ..core.security import admin
from ..database.db import query
from ..services.camera_manager import manager
from ..services.alert_card import event_features
from .risk import LAB, LIMA, LEVELS
from .java_lab import jdk, LOCK

router=APIRouter(prefix='/api/dataset',dependencies=[Depends(admin)])
COLUMNS='id fecha_hora camara hora dia_semana iluminacion tipo_objeto ocupantes casco_peaton placa agresion gesto_arma velocidad_kmh permanencia_seg pasadas_30min confianza nivel_riesgo'.split()
DAYS='LUNES MARTES MIERCOLES JUEVES VIERNES SABADO DOMINGO'.split()
RESULTS=LAB/'propios'
Binary=Literal['SI','NO']

class Annotation(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    tipo_objeto:Literal['MOTO','PEATON','GRUPO_PERSONAS','AUTO','OTRO']
    nivel_riesgo:Literal['NORMAL','SOSPECHOSO','ALERTA']|None=None
    iluminacion:Literal['DIA','NOCHE']|None=None
    ocupantes:int|None=Field(None,ge=0,le=100)
    casco_peaton:Binary|None=None
    placa:Literal['VISIBLE','CUBIERTA','SEMICUBIERTA','SIN_PLACA','NA']|None=None
    agresion:Binary|None=None
    gesto_arma:Binary|None=None
    velocidad_kmh:float|None=Field(None,ge=0,le=500)
    permanencia_seg:float|None=Field(None,ge=0,le=1e8)
    pasadas_30min:int|None=Field(None,ge=0,le=10000)


def records():
    annotations={a['eid']:json.loads(a['features']) for a in query('SELECT eid,features FROM ml_annotations')}
    out=[]
    def add(eid,stamp,cam,features,digest,auto):
        if features.get('sintetico'):return
        dt=datetime.fromisoformat(stamp)
        dt=dt.astimezone(LIMA) if dt.tzinfo else dt.replace(tzinfo=LIMA)
        values={k:features.get(k) for k in COLUMNS}
        values.update(id=eid,fecha_hora=dt.isoformat(timespec='seconds'),camara=cam,hora=dt.hour,dia_semana=DAYS[dt.weekday()])
        if values['tipo_objeto']=='OTRO' and not values['nivel_riesgo']:
            values['tipo_objeto']=None
        if values['gesto_arma'] not in ('SI','NO'):
            values['gesto_arma']=None
        values.update(annotations.get(eid,{}))
        extra={key:features[key] for key in ('cascos_ocupantes','placa_detectada','arma_detectada','origen_arma','persona_candidata','relacion_arma') if features.get(key)}
        if annotations.get(eid,{}).get('gesto_arma') in ('SI','NO'):
            extra['origen_gesto']='revision_humana'
        out.append(dict(datos=values,observaciones=extra,propuesta=auto,huella=digest,corregido=eid in annotations))
    for row in query('SELECT id,cid,created,camera,report,digest,ml_features,auto_tipo,auto_nivel,nivel_riesgo,tipo_objeto FROM events'):
        f=event_features(row)
        add(row['id'],row['created'],row['camera'],f,row['digest'],row['auto_nivel'])
    for r in query('SELECT * FROM ml_samples'):
        add(-r['id'],r['created'],r['camera'],json.loads(r['features']),r['sample_key'],None)
    return sorted(out,key=lambda r:(r['datos']['fecha_hora'],r['datos']['id']))


def prepare(rows):
    seen=set()
    labels={}
    for row in rows:
        level=row['datos']['nivel_riesgo']
        if level in LEVELS:
            labels.setdefault(row['huella'],set()).add(level)
    clean=[]
    for r in rows:
        d=r['datos']
        if d['nivel_riesgo'] not in LEVELS or r['huella'] in seen or len(labels[r['huella']])!=1:continue
        if d['tipo_objeto'] in ('OTRO',None) and not any(d[k] is not None for k in COLUMNS[7:15]):continue
        seen.add(r['huella'])
        clean.append(d)
    cut=int(len(clean)*.8)
    while 0<cut<len(clean) and clean[cut-1]['fecha_hora']==clean[cut]['fecha_hora']:cut-=1
    counts=Counter(d['nivel_riesgo'] for d in clean[:cut])
    reasons=[]
    if len(clean)<30:reasons.append(f'Faltan {30-len(clean)} ejemplos únicos revisados para el mínimo piloto de 30.')
    missing=[k for k in LEVELS if counts[k]<2]
    if missing:reasons.append('Se necesitan al menos dos casos por clase en entrenamiento. Revisa '+', '.join(missing)+'.')
    return clean,cut,reasons


@router.get('')
def dataset():
    rows=records()
    clean,cut,reasons=prepare(rows)
    results=sorted(RESULTS.glob('*/resultado.json')) if RESULTS.exists() else []
    return dict(columnas=COLUMNS,filas=[{k:v for k,v in r.items() if k!='huella'} for r in reversed(rows)],
                aptos=len(clean),entrenamiento=cut,motivos=reasons,
                ultimo=json.loads(results[-1].read_text(encoding='utf8')) if results else None)


@router.put('/revision/{eid}')
def revise(eid:int,body:Annotation,u=Depends(admin)):
    if not any(r['datos']['id']==eid for r in records()):raise HTTPException(404)
    query("""INSERT INTO ml_annotations(eid,features,reviewer,updated) VALUES (:i,:f,:u,:t)
        ON CONFLICT(eid) DO UPDATE SET features=:f,reviewer=:u,updated=:t""",
        i=eid,f=body.model_dump_json(exclude_unset=True),u=u['id'],t=datetime.now(LIMA).isoformat())
    return {'ok':True}


@router.post('/muestra/{cid}')
def capture(cid:int):
    cam=manager.active.get(cid)
    if not cam or cam.test or not cam.dataset_sample:
        raise HTTPException(409,'Selecciona una cámara real con seguimiento activo.')
    stamp,light,samples,created=cam.dataset_sample
    if time.monotonic()-stamp>3 or not samples:
        raise HTTPException(409,'Sin detecciones recientes. Vuelve a intentar.')
    count=0
    for track,values in samples.items():
        # One example per continuous track, without storing images or creating dispatches.
        key=f'{cid}:{cam.track_epoch}:{track}:{round(stamp-values.get("permanencia_seg",0))}'
        if query("""INSERT INTO ml_samples(created,camera,features,sample_key) VALUES (:t,:c,:f,:k)
                ON CONFLICT(sample_key) DO NOTHING RETURNING id""",
                t=created,c=cam.name,f=json.dumps(dict(values,iluminacion=light)),k=key):count+=1
    return {'nuevas':count}


@router.get('/csv')
def export(validado:bool=False):
    rows=records()
    data=prepare(rows)[0] if validado else [r['datos'] for r in rows]
    buf=io.StringIO()
    writer=csv.DictWriter(buf,fieldnames=COLUMNS)
    writer.writeheader()
    for d in data:
        if d['camara'].lstrip().startswith(('=','+','-','@')):d['camara']="'"+d['camara']
        writer.writerow(d)
    return Response(buf.getvalue().encode('utf-8-sig'),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=vigia.csv'})


@router.post('/entrenar')
def train():
    if not LOCK.acquire(False):raise HTTPException(409,'El laboratorio está ocupado.')
    try:
        clean,cut,reasons=prepare(records())
        if reasons:raise HTTPException(422,' '.join(reasons))
        RESULTS.mkdir(exist_ok=True)
        compiler,java=jdk()
        with tempfile.TemporaryDirectory(dir=LAB) as temp:
            folder=Path(temp)
            cp=os.pathsep.join(map(str,[folder,LAB/'lib'/'weka.jar',LAB/'lib'/'bounce.jar']))
            cols=COLUMNS[3:4]+COLUMNS[5:15]+['nivel_riesgo']
            with (folder/'datos.tsv').open('w',encoding='utf8',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=cols,delimiter='\t',extrasaction='ignore')
                writer.writeheader()
                writer.writerows(clean)
            sources=[LAB/'src'/(name+'.java') for name in ('ArbolDecision','Evaluar','ConWeka','EntrenarPropio')]
            for cmd in ([compiler,'-proc:none','-encoding','UTF-8','-cp',cp,'-d',folder,*sources],
                        [java,'-Xmx512m','-Dfile.encoding=UTF-8','-Duser.home='+temp,'-DWEKA_HOME='+temp+'/wekafiles','-cp',cp,'EntrenarPropio',str(cut)]):
                proc=subprocess.run(cmd,cwd=folder,timeout=90,capture_output=True,encoding='utf8',errors='replace')
                if proc.returncode:raise HTTPException(500,proc.stderr[-1000:])
            matrices=json.loads((folder/'matrices.json').read_text())
            run=datetime.now(LIMA).strftime('%Y%m%d-%H%M%S-%f')
            result=dict(version=run,entrenamiento=cut,prueba=len(clean)-cut,clases=LEVELS,modelos={})
            for name,m in zip(('CART','J48'),matrices):
                result['modelos'][name]=dict(matriz=m,exactitud=round(100*sum(m[i][i] for i in range(3))/(len(clean)-cut),2),
                    sensibilidad_alerta=round(100*m[2][2]/sum(m[2]),2) if sum(m[2]) else None)
            dest=RESULTS/run
            dest.mkdir()
            for file in ('cart.json','j48.model','imputacion.properties','datos.tsv'):
                os.replace(folder/file,dest/file)
            (folder/'resultado.json').write_text(json.dumps(result),encoding='utf8')
            os.replace(folder/'resultado.json',dest/'resultado.json')
            return result
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise HTTPException(503,str(exc)) from exc
    finally:
        LOCK.release()
