import asyncio,time,hashlib
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from fastapi.responses import StreamingResponse
from typing import Literal
from ..core.security import admin,supervisor,current,access,resolve
from ..core.config import BASE
from ..database.db import query
from ..services.camera_manager import manager
from ..services.alert_card import attach_card

router=APIRouter(prefix='/api')

def camera(cid,u):
    access(u,cid)
    cam=manager.active.get(cid)
    if not cam:
        raise HTTPException(409,'Cámara inactiva')
    return cam

@router.get('/video_feed/{cam_id}')
def feed(cam_id:int,request:Request,extra:str='',u=Depends(current)):
    try:
        ids=list(dict.fromkeys([cam_id]+[int(i) for i in extra.split(',') if i]))
    except ValueError:
        raise HTTPException(422)
    cams=[camera(cid,u) for cid in ids]
    token=request.headers['authorization'].removeprefix('Bearer ')
    def verify():
        user=resolve(token)
        for cid in ids:
            access(user,cid)
    async def frames():
        check=0
        last={}
        while not any(cam.stop.is_set() for cam in cams):
            if time.monotonic()>=check:
                try:
                    await asyncio.to_thread(verify)
                except HTTPException:
                    return
                check=time.monotonic()+2
            for cam in cams:
                with cam.lock:
                    jpg=cam.jpeg
                if jpg and jpg is not last.get(cam.id):
                    last[cam.id]=jpg
                    header=f'--frame\r\nContent-Type: image/jpeg\r\nX-Camera: {cam.id}\r\nContent-Length: {len(jpg)}\r\n\r\n'
                    yield header.encode()+jpg+b'\r\n'
            await asyncio.sleep(.008)
    return StreamingResponse(frames(),media_type='multipart/x-mixed-replace; boundary=frame')

@router.post('/manual/{cid}',status_code=202)
def report(cid:int,body:dict|None=None,u=Depends(current)):
    if u['role']=='OPERADOR' and not u['manual']:
        raise HTTPException(403)
    cam=camera(cid,u)
    with cam.lock:
        declarations=dict(body or {})
        if declarations:
            declarations={k:v for k,v in declarations.items()
                          if k in ('presencia_arma_operador','gesto_arma_operador')}
        if cam.frame is None or not manager.submit(cam,cam.frame,
                dict(id='MANUAL-'+str(u['id']),confianza=1.,manual=True,**declarations)):
            raise HTTPException(503,'Sin imagen o cola llena')
    return {'accepted':True}

@router.post('/alerts/{eid}/evaluar-armas-experimental')
def evaluar_armas_manual(eid:int,u=Depends(admin)):
    rows=query('SELECT * FROM events WHERE id=:e',e=eid)
    if not rows:
        raise HTTPException(404)
    r=rows[0]
    if r['cid']: access(u,r['cid'])
    observaciones={}
    try:
        import json
        observaciones=json.loads(r['ml_features'] or '{}')
    except (ValueError,TypeError):
        pass
    if not observaciones.get('manual'):
        raise HTTPException(409,'La evaluación manual solo está disponible para reportes manuales')
    p=BASE/'evidencias'/r['image']
    if not p.is_file() or (digest:=hashlib.sha256(p.read_bytes()).hexdigest())!=r['digest']:
        raise HTTPException(409,'Evidencia ausente o hash inválido')
    import cv2
    from ultralytics import YOLO
    weight=BASE/'models'/ 'experimental'/'armas.pt'
    if not weight.is_file():
        raise HTTPException(503,'armas.pt no disponible')
    import json as jsonlib
    manifest=jsonlib.loads((BASE/'models'/ 'experimental'/'manifest.json').read_text(encoding='utf8'))
    record,= [x for x in manifest if x['archivo']=='armas.pt']
    import hashlib as hl
    if hl.sha256(weight.read_bytes()).hexdigest()!=record['sha256_local']:
        raise HTTPException(409,'armas.pt no coincide con custodia')
    frame=cv2.imread(str(p))
    if frame is None:
        raise HTTPException(409,'Captura no decodificable')
    model=YOLO(str(weight))
    result=model.predict(frame,conf=.65,imgsz=640,device='cpu',verbose=False)[0]
    detecciones=[]
    for box in result.boxes:
        name=model.names[int(box.cls.item())]
        if name in ('gun','knife'):
            detecciones.append({'clase':name,'confianza':round(float(box.conf.item()),4),
                                'caja':[round(float(v),1) for v in box.xyxy[0].tolist()]})
    return {'estado':'armas.pt · cuarentena · no confirmada',
            'umbral':.65,'detecciones':detecciones,
            'advertencia':'Posibles falsos positivos en objetos cotidianos (celulares, buses, reflejos). Requiere revisión humana.',
            'declaracion_operador':{
                'presencia_arma_operador':observaciones.get('presencia_arma_operador'),
                'gesto_arma_operador':observaciones.get('gesto_arma_operador')},
            'jerarquia_humana':'La declaración del operador conserva prioridad.'}

@router.get('/alerts')
def alerts(before:int=0,u=Depends(supervisor)):
    clause='' if u['role']=='ADMIN' else ' AND (cid=0 OR cid IN (SELECT cid FROM permissions WHERE uid=:i))'
    rows=query('SELECT id,cid,camera,created,severity,report,categoria,descripcion,ml_features,digest,estado,lat,lon,ubicacion,hash_cierre,nivel_riesgo,tipo_objeto,auto_nivel,auto_tipo,auto_fuente FROM events WHERE (:b=0 OR id<:b)'+clause+' ORDER BY id DESC LIMIT 50',i=u['id'],b=before)

    return [attach_card(row) for row in rows]

@router.get('/alerts/{eid}/image')
def image(eid:int,u=Depends(supervisor)):
    rows=query('SELECT * FROM events WHERE id=:e',e=eid)
    if not rows:
        raise HTTPException(404)
    r=rows[0]
    if r['cid']: access(u,r['cid'])
    p=BASE/'evidencias'/r['image']
    if not p.is_file() or (digest:=hashlib.sha256(data:=p.read_bytes()).hexdigest())!=r['digest']:
        raise HTTPException(409,'Evidencia ausente o hash inválido')
    return Response(data,media_type='video/mp4' if p.suffix=='.mp4' else 'image/jpeg')

@router.get('/experimental/alerts')
def experimental_alerts(u=Depends(supervisor)):
    allowed = None if u['role']=='ADMIN' else {
        r['cid'] for r in query('SELECT cid FROM permissions WHERE uid=:i',i=u['id'])}
    rows = []
    for cam in list(manager.active.values()):
        if not getattr(cam,'experimental',False) or (allowed is not None and cam.id not in allowed):
            continue
        with cam.lock:
            rows.extend(dict(event,camara=cam.name,cid=cam.id) for event in cam.lab.history)
    return sorted(rows,key=lambda r:r['fecha'],reverse=True)[:100]


@router.get('/analytics',dependencies=[Depends(admin)])
def stats():
    result=[]
    lab=[]
    for cam in list(manager.active.values()):
        if getattr(cam,'experimental',False):
            with cam.lock:
                lab.append(cam.lab.view(cam))
            continue
        with cam.lock:
            result.append(dict(id=cam.id,name=cam.name,scene=cam.scene,total=dict(cam.total)))
    from ..core.config import perfil_operativo
    return dict(cameras=result,experimental=lab,profiles=[perfil_operativo(i) for i in (1,2,3)],level=manager.level,errors=manager.dropped,telegram=manager.telegram,delivery=manager.delivery)

@router.put('/level/{level}',dependencies=[Depends(admin)])
def level_change(level:int):
    if level not in (1,2,3):
        raise HTTPException(422)
    query("UPDATE settings SET value=:v WHERE name='level'",v=level)
    manager.level=level
    return level


@router.get('/snapshot/{cid}')
def snapshot(cid:int,u=Depends(current)):
    cam=camera(cid,u)
    with cam.lock:
        jpg=cam.jpeg
    if not jpg:
        raise HTTPException(503)
    return Response(jpg,media_type='image/jpeg')

@router.post('/operations/{action}',dependencies=[Depends(admin)])
def operate(action:Literal['reset','counts','telegram','history']):
    import queue
    from ..core import config
    if action in ('telegram','history'):
        if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
            raise HTTPException(409,'Configura Telegram en el servidor')
        if action=='telegram':
            manager.telegram=not manager.telegram
        else:
            try:
                manager.outbox.put_nowait(('HISTORY',str(BASE/'registro_alertas.txt')))
            except queue.Full:
                raise HTTPException(503,'Cola llena')
    else:
        for cam in list(manager.active.values()):
            if action=='reset':
                cam.reset.set()
            else:
                with cam.lock:
                    cam.total.clear()
    return {'ok':True}

from pydantic import BaseModel

class Device(BaseModel):
    dispositivo:Literal['cpu','cuda:0']

@router.get('/estado')
def state(u=Depends(supervisor)):
    cams=[c for c in list(manager.active.values()) if not c.test]
    pending=any(c.engine!=(manager.device,c.options['pose']) or c.ai_status!='Activa' for c in cams)
    return dict(dispositivo=manager.device,gpu_disponible=manager.cuda,
                hardware=manager.hardware,frame_skip=manager.skip,activo=None if pending or not cams else manager.device,cambiando=pending,
                telegram_enabled=manager.telegram,telegram=manager.delivery if u['role']=='ADMIN' else None)

@router.post('/dispositivo')
def switch(body:Device,u=Depends(admin)):
    if body.dispositivo=='cuda:0' and not manager.cuda:
        raise HTTPException(409,'CUDA no disponible')
    manager.device=body.dispositivo
    return state(u)
