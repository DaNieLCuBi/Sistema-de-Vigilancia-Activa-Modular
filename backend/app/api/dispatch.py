import time,os,json,hashlib,base64,requests
from urllib.parse import urlsplit
from ..core.clock import LIMA
from datetime import datetime,timezone
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives import hashes,serialization
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from ..core.security import roles,secret
from ..core.config import BASE
from ..database.db import query
from .citizen import evidence
from ..services.alert_card import attach_card

router=APIRouter(prefix='/api/despacho')
agent=roles('AGENTE')
guard=roles('AGENTE','ADMIN','FUNCIONARIO')
def allowed(u,cid):
    if cid and u['role']!='ADMIN' and not query('SELECT uid FROM permissions WHERE uid=:u AND cid=:c',u=u['id'],c=cid):
        raise HTTPException(403)

@router.get('')
def list_cases(request:Request,response:Response,history:bool=False,u=Depends(agent)):
    rows=query("""SELECT e.id,e.cid,e.camera,e.created,e.report,e.ml_features,e.nivel_riesgo,e.tipo_objeto,e.auto_tipo,e.auto_nivel,e.categoria,e.severity,e.lat,e.lon,e.ubicacion,e.descripcion,e.digest,e.image,e.estado,e.agente_id,c.settings,COALESCE(e.nivel_riesgo,e.auto_nivel) AS nivel,
    COALESCE(e.tipo_objeto,e.auto_tipo) AS tipo,CASE WHEN e.nivel_riesgo IS NULL THEN e.auto_fuente ELSE 'Revisión humana' END AS fuente
    FROM events e LEFT JOIN cameras c ON c.id=e.cid WHERE (:history=1 OR e.estado<>'CERRADO') AND
    (e.cid=0 OR e.cid IN (SELECT cid FROM permissions WHERE uid=:u)) ORDER BY e.id DESC LIMIT 100""",history=int(history),u=u['id'])
    for row in rows:
        attach_card(row)
        opts=json.loads(row.pop('settings') or '{}')
        name=row.pop('image')
        row['medio']=('video' if name.lower().endswith('.mp4') else 'foto') if name else None
        row['ubicacion_actual']=bool(row['cid'] and (row['lat'] is None or row['lon'] is None))
        if row['ubicacion_actual']:
            row.update(lat=opts.get('lat'),lon=opts.get('lon'),ubicacion=opts.get('ubicacion'))
    for row in rows: row['propio']=row.pop('agente_id')==u['id']
    etag='"'+hashlib.sha256(json.dumps(rows,ensure_ascii=False).encode()).hexdigest()+'"'
    if request.headers.get('if-none-match')==etag:
        return Response(status_code=304,headers={'ETag':etag})
    response.headers['ETag']=etag
    return rows

@router.post('/{eid}/tomar')
def take(eid:int,u=Depends(agent)):
    r=case(eid,u)
    if not query("UPDATE events SET agente_id=:a,estado='EN ATENCION' WHERE id=:i AND estado='PENDIENTE' RETURNING id",i=eid,a=u['id']):
        raise HTTPException(409,'Ya asignado')

def case(eid,u):
    rows=query('SELECT * FROM events WHERE id=:i',i=eid)
    if not rows:raise HTTPException(404)
    allowed(u,rows[0]['cid'])
    return rows[0]

@router.post('/{eid}/cerrar')
async def close(eid:int,request:Request,u=Depends(agent)):
    r=case(eid,u)
    if r['agente_id']!=u['id']:raise HTTPException(403)
    path,digest=await evidence(request,True)
    if not query("""UPDATE events SET estado='CERRADO',cierre=:t,foto_cierre=:f,hash_cierre=:h
    WHERE id=:i AND agente_id=:a AND estado='EN ATENCION' RETURNING id""",f=path.name,h=digest,t=datetime.now(LIMA).isoformat(),i=eid,a=u['id']):
        path.unlink(missing_ok=True)
        raise HTTPException(409)
    return {'sha256':digest}

@router.get('/{eid}/foto')
def photo(eid:int,cierre:bool=False,u=Depends(guard)):
    r=case(eid,u)
    name=r['foto_cierre' if cierre else 'image']
    if not name:raise HTTPException(404)
    path=BASE/'evidencias'/name
    if not path.exists():raise HTTPException(404)
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=r['hash_cierre' if cierre else 'digest']:raise HTTPException(409)
    return Response(data,headers={'Cache-Control':'private, no-store'},media_type='video/mp4' if name.endswith('.mp4') else 'image/jpeg')

def enc(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')

key=ec.derive_private_key(int.from_bytes(hashlib.sha256(('push:'+secret).encode()).digest(),'big'),ec.SECP256R1())
public=enc(key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint))

@router.get('/push')
def vapid(u=Depends(agent)):
    return dict(key=public)

@router.post('/push')
def subscribe(data:dict,request:Request,u=Depends(agent)):
    ep=data.get('endpoint','')
    if not isinstance(ep,str) or len(ep)>2048 or not ep.startswith(('https://fcm.googleapis.com/','https://updates.push.services.mozilla.com/','https://web.push.apple.com/','https://wns2-par02p.notify.windows.com/')):
        raise HTTPException(422,'Proveedor push no admitido')
    import base64
    body=request.headers['authorization'].removeprefix('Bearer ').split('.')[1]
    expires=int(json.loads(base64.urlsafe_b64decode(body+'==='))['exp'])
    query('INSERT INTO pushes VALUES (:e,:u,:v,:t) ON CONFLICT(endpoint) DO UPDATE SET uid=:u,version=:v,expires=:t',e=ep,u=u['id'],v=u['version'],t=expires)

def notify(cid):
    # Empty Web Push payload. The authenticated client fetches the details.
    rows=query("""SELECT endpoint FROM pushes p JOIN users u ON p.uid=u.id WHERE u.role='AGENTE'
    AND p.version=u.version AND p.expires>:t AND (:c=0 OR EXISTS(SELECT 1 FROM permissions WHERE uid=u.id AND cid=:c))""",t=int(time.time()),c=cid)
    for r in rows:
        ep=r['endpoint']
        claims=dict(aud='https://'+urlsplit(ep).netloc,exp=int(time.time())+3600,sub=os.getenv('VAPID_SUBJECT','mailto:admin@example.org'))
        msg='eyJ0eXAiOiJKV1QiLCJhbGciOiJFUzI1NiJ9.'+enc(json.dumps(claims).encode())
        a,b=decode_dss_signature(key.sign(msg.encode(),ec.ECDSA(hashes.SHA256())))
        token=msg+'.'+enc(a.to_bytes(32,'big')+b.to_bytes(32,'big'))
        try:
            res=requests.post(ep,headers={'TTL':'120','Urgency':'high','Authorization':f'vapid t={token}, k={public}'},allow_redirects=False,timeout=4)
            if res.status_code in (404,410):query('DELETE FROM pushes WHERE endpoint=:e',e=ep)
        except requests.RequestException:pass

import queue,threading
jobs=queue.Queue(64)
def enqueue_push(cid):
    try: jobs.put_nowait(cid)
    except queue.Full: pass

def worker():
    while True:
        try: notify(jobs.get())
        except Exception: pass
        finally: jobs.task_done()
threading.Thread(target=worker,daemon=True).start()
