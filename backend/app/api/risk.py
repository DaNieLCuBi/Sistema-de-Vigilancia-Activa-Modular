"""Separate classroom labels from human-reviewed production events."""
import csv,json
from datetime import datetime,timezone,timedelta,date
from functools import lru_cache
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel
from ..database.db import query
from ..core.security import admin
from ..core.config import BASE

router=APIRouter(prefix='/api/analytics',dependencies=[Depends(admin)])
LAB=BASE/'laboratorio'
from ..core.clock import LIMA
LEVELS=('NORMAL','SOSPECHOSO','ALERTA')

class Review(BaseModel):
    level:Literal['NORMAL','SOSPECHOSO','ALERTA']|None
    kind:Literal['MOTO','PEATON','AUTO','GRUPO_PERSONAS','OTRO']|None

@router.put('/revision/{eid}')
def review(eid:int,body:Review,u=Depends(admin)):
    if bool(body.level)!=bool(body.kind):
        raise HTTPException(422,'Elige un nivel y un tipo de objeto')
    if not query("""UPDATE events SET nivel_riesgo=:l,tipo_objeto=:k,revisor=:u,revision_fecha=:t
                  WHERE id=:i RETURNING id""",l=body.level,k=body.kind,u=u['id'],t=datetime.now(LIMA).isoformat(),i=eid):
        raise HTTPException(404)
    return {'ok':True}

def summarize(rows):
    counts=[0]*3
    hourly=[[0,0,0] for _ in range(24)]
    pending=[0]*24
    objects={}
    for h,kind,level in rows:
        if level not in LEVELS:
            pending[h]+=1
            continue
        i=LEVELS.index(level)
        counts[i]+=1
        hourly[h][i]+=1
        objects.setdefault(kind or 'OTRO',[0]*3)[i]+=1
    combined=[b+c for a,b,c in hourly]
    peaks=[i for i,n in enumerate(combined) if n and n==max(combined)]
    return dict(counts=counts,hourly=hourly,objects=objects,peaks=peaks,pending=pending,total=sum(counts)+sum(pending))

@lru_cache(maxsize=1)
def simulated(csv_time,summary_time):
    with (LAB/'eventos_cruce.csv').open(encoding='utf8',newline='') as file:
        stats=summarize((int(r['hora']),r['tipo_objeto'],r['nivel_riesgo']) for r in csv.DictReader(file))
    stats['comparison']=json.loads((LAB/'resumen.json').read_text(encoding='utf8'))
    return stats

@router.get('/riesgo')
def risk(source:Literal['real','historial','simulado']='real',day:date|None=None,java:bool=False):
    if source=='simulado':
        return simulated(*[(LAB/name).stat().st_mtime_ns for name in ('eventos_cruce.csv','resumen.json')])
    day=day or datetime.now(LIMA).date()
    fields = "id,created,COALESCE(tipo_objeto,auto_tipo) AS tipo_objeto,COALESCE(nivel_riesgo,auto_nivel) AS nivel_riesgo"
    if java:
        fields += ",cid,camera,report,ml_features,CASE WHEN nivel_riesgo IS NULL THEN 0 ELSE 1 END AS revisado"
    sql = 'SELECT '+fields+' FROM events'
    if source=='historial':
        rows=query(sql+' ORDER BY id DESC')
    else:
        rows=query(sql+' WHERE created>=:lo AND created<:hi ORDER BY id DESC',
                   lo=(day-timedelta(days=1)).isoformat(),hi=(day+timedelta(days=2)).isoformat())
    selected=[]
    for row in rows:
        dt=datetime.fromisoformat(row['created'])
        local=dt.astimezone(LIMA) if dt.tzinfo else dt.replace(tzinfo=LIMA)
        if source=='historial' or local.date()==day:
            selected.append((row,local))
    stats=summarize((dt.hour,r['tipo_objeto'],r['nivel_riesgo']) for r,dt in selected)
    stats['day']='Todas las fechas' if source=='historial' else day.isoformat()
    if java:
        from ..services.history_java import analyze
        stats['java']=analyze(selected,summarize)
    return stats
