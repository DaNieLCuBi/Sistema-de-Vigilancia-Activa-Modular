import re,json
from ..services.capabilities import status as capability_status
from typing import Literal,Annotated
from urllib.parse import urlsplit
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from ..core.config import BASE
from ..core.security import current,admin,access,supervisor
from ..database.db import query,transaction
from ..services.camera_manager import manager,discover

router=APIRouter(prefix='/api/cameras')
Unit=Annotated[float,Field(ge=0,le=1)]
Polygon=Annotated[list[tuple[Unit,Unit]],Field(min_length=3,max_length=32)]

class Controls(BaseModel):
    zoom:float=Field(1,ge=1,le=5)
    x:Unit=.5
    y:Unit=.5
    focus:bool=True
    night:Literal['AUTO','ON','OFF']='AUTO'

class Options(Controls):
    distancia_m:float|None=Field(None,gt=0,le=1000)
    ubicacion:str=Field("",max_length=180)
    lat:float|None=Field(None,ge=-90,le=90)
    lon:float|None=Field(None,ge=-180,le=180)
    pose:bool=True
    enabled:bool=True
    roi:list[Polygon]=Field(default_factory=list,max_length=16)

class Camera(BaseModel):
    name:str=Field(min_length=1,max_length=70)
    source:str=Field('',max_length=2048)
    settings:Options=Options()

def find(cid):
    rows=query('SELECT * FROM cameras WHERE id=:i',i=cid)
    if not rows:
        raise HTTPException(404,'Cámara inexistente')
    return rows[0]

@router.get('')
def cameras(u=Depends(current)):
    if u['role']=='AGENTE':
        raise HTTPException(403)
    root=u['role']=='ADMIN'
    perms={r['cid']:r['control'] for r in query('SELECT * FROM permissions WHERE uid=:i',i=u['id'])}
    result=[]
    for row in query("SELECT * FROM cameras ORDER BY CASE WHEN source='0' THEN 0 WHEN source LIKE 'test:%' THEN 2 ELSE 1 END,id"):
        i=row['id']
        if not root and i not in perms:
            continue
        cam=manager.active.get(i)
        ctrl=root or (u['role']=='FUNCIONARIO' and bool(perms[i]))
        opts=json.loads(row['settings'])
        result.append(dict(id=i,name=row['name'],control=ctrl,settings=opts if root else
            {k:opts[k] for k in Controls.model_fields} if ctrl else {},
            status=cam.status if cam else 'Pausada',fps=cam.fps if cam else 0,ai_fps=cam.ai_fps if cam else 0,ia=cam.ai_status if cam else None,
            laboratorio=cam.lab.view(cam) if getattr(cam,"experimental",False) and not opts["pose"] else None,
            capacidades=capability_status(cam,opts["pose"]), experimental=getattr(cam,'experimental',False),
            test=row['source'].startswith('test:'),local=row['source'].isdecimal(),modo='MODO_SISTEMA_2' if opts['pose'] else 'MODO_SISTEMA_1'))
    return result

@router.get('/discover',dependencies=[Depends(admin)])
def devices():
    with manager.lock:
        active=list(manager.active.values())
    return discover(active)

@router.post('',dependencies=[Depends(admin)])
def create(body:Camera):
    return save(None,body)

@router.put('/{cid}',dependencies=[Depends(admin)])
def save(cid:int,body:Camera):
    with manager.lock:
        old=find(cid) if cid else None
        src=body.source.strip() or (old['source'] if old else '')
        valid=re.fullmatch(r'[0-9]{1,3}|test:[0-9]{1,3}',src)
        if valid and src.isdecimal():
            src=str(int(src))
        if src.startswith(('rtsp://','rtsps://')):
            try:
                valid=urlsplit(src).hostname and not any(ch.isspace() for ch in src)
            except ValueError:
                valid=False
        if re.fullmatch(r'[\w .-]+\.mp4',src,re.I):
            path=(BASE/'videos'/src).resolve()
            valid=path.parent==BASE/'videos' and path.is_file()
        if not valid:
            raise HTTPException(422,'Usa índice USB, RTSP, test:1 o un MP4 de backend/videos')
        body.settings.ubicacion=body.settings.ubicacion.strip()
        if not src.startswith('test:') and (len(body.settings.ubicacion)<4 or None in (body.settings.lat,body.settings.lon)):
            raise HTTPException(422,'Indica dirección, latitud y longitud de la cámara')
        with transaction() as run:
            if run('SELECT id FROM cameras WHERE (name=:n OR source=:s) AND id<>:i',n=body.name,s=src,i=cid or -1):
                raise HTTPException(409,'Nombre o fuente ya registrada')
            sql='INSERT INTO cameras(name,source,settings) VALUES (:n,:s,:o)' if old is None else 'UPDATE cameras SET name=:n,source=:s,settings=:o WHERE id=:i'
            row=run(sql+' RETURNING *',n=body.name,s=src,o=body.settings.model_dump_json(),i=cid)[0]
        manager.replace(row['id'],row)
        return {'id':row['id']}

@router.patch('/{cid}')
def control(cid:int,body:Controls,u=Depends(supervisor)):
    access(u,cid,True)
    with manager.lock:
        opts=json.loads(find(cid)['settings'])
        opts.update(body.model_dump())
        query('UPDATE cameras SET settings=:o WHERE id=:i',o=json.dumps(opts),i=cid)
        if cid in manager.active:
            manager.active[cid].options=opts

@router.delete('/{cid}',dependencies=[Depends(admin)])
def remove(cid:int):
    with manager.lock:
        find(cid)
        query('DELETE FROM cameras WHERE id=:i',i=cid)
        manager.replace(cid)

class Mode(BaseModel):
    modo:Literal['MODO_SISTEMA_1','MODO_SISTEMA_2']

@router.put('/{cid}/modo',dependencies=[Depends(admin)])
def change_mode(cid:int,body:Mode):
    with manager.lock:
        opts=json.loads(find(cid)['settings'])
        opts['pose']=body.modo=='MODO_SISTEMA_2'
        query('UPDATE cameras SET settings=:s WHERE id=:i',s=json.dumps(opts),i=cid)
        if cid in manager.active:
            manager.active[cid].options=opts
    return body
