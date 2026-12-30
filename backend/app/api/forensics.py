import json
from pathlib import Path
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict
from ..core.security import admin
from ..core.clock import local
from ..database.db import query
from ..services import forensics as lab

router=APIRouter(prefix='/api/forense',dependencies=[Depends(admin)])
pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='forense')
slots=threading.BoundedSemaphore(4)

class RequestRun(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    modelo:str
    zona:Literal['completa','persona','cabeza','manos']='completa'
    roi:tuple[float,float,float,float]|None=None
    filtro:bool=False
    autorizar_externo:bool=False

@router.get('/especificacion')
def specification():
    text=(Path(__file__).resolve().parents[3]/'docs'/'PMV.md').read_text(encoding='utf8')
    return {'contenido':text.split('<!-- FIN ESPECIFICACION -->')[0]}

@router.get('/opciones')
def options():
    return dict(modelos=list(lab.registry()),disco=lab.disk())

@router.post('/{eid}',status_code=202)
def submit(eid:int,body:RequestRun,u=Depends(admin)):
    if body.modelo=='experimental_armas':
        raise HTTPException(409,'Armas · Experimental se evalúa exclusivamente por la acción bajo demanda de reportes manuales')
    if body.modelo not in lab.registry() or (body.modelo=='gemini' and not body.autorizar_externo):
        raise HTTPException(422,'Modelo no disponible o envío externo sin autorizar')
    if (body.zona=='completa') != (body.roi is None):
        raise HTTPException(422,'Indica una región para el recorte')
    if body.roi:
        x,y,w,h=body.roi
        if min(x,y)<0 or min(w,h)<=0 or x+w>1 or y+h>1:
            raise HTTPException(422,'ROI fuera de la imagen')
    row=lab.event(eid)
    if not row:
        raise HTTPException(404)
    if lab.disk()['alerta']:
        raise HTTPException(507,'Espacio insuficiente para reanálisis')
    if not slots.acquire(False):
        raise HTTPException(429,'Cola forense ocupada')
    rid=uuid.uuid4().hex
    try:
        query("INSERT INTO forensic_runs(id,event_id,actor,created,state,model) VALUES(:i,:e,:a,:t,'EN_COLA',:m)",
              i=rid,e=eid,a=u['id'],t=local(),m=body.modelo)
        pool.submit(lab.process,rid,row,body.model_dump(),u['id']).add_done_callback(lambda _:slots.release())
    except Exception:
        slots.release()
        raise
    return dict(run_id=rid)

@router.get('/{eid}/estado/{rid}')
def progress(eid:int,rid:str):
    rows=query('SELECT state FROM forensic_runs WHERE id=:r AND event_id=:e',r=rid,e=eid)
    if not rows:
        raise HTTPException(404)
    return rows[0]

@router.get('/{eid}/expediente')
def dossier(eid:int):
    row=lab.event(eid)
    if not row:
        raise HTTPException(404)
    items=query('SELECT * FROM forensic_runs WHERE event_id=:e ORDER BY created,id',e=eid)
    for item in items:
        text=item.pop('payload')
        if text:
            if lab.sha(text.encode())!=item['digest']:
                raise HTTPException(409,'Hash de corrida inválido')
            item['registro']=json.loads(text)
    try:
        lab.read_original(row)
        integrity='VERIFICADA'
    except (OSError,ValueError):
        integrity='NO VERIFICADA'
    stamp=local(row['created'])
    expires=datetime.fromisoformat(stamp)+timedelta(days=lab.disk()['retencion_dias'])
    f=json.loads(row['ml_features'] or '{}')
    return dict(event_id=eid,integridad=integrity,fecha=stamp,origen=row['camera'],modelo=f.get('modelo_inferencia'),
                evidence_hash_sha256=row['digest'],revision_retencion=expires.isoformat(),corridas=items)

