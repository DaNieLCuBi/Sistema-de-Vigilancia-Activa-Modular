import hashlib,uuid,io,time,json,base64
from ..core.clock import LIMA
from datetime import datetime,timezone
from fastapi import APIRouter,HTTPException,Request,BackgroundTasks
from pydantic import BaseModel,Field,ValidationError
from typing import Literal
from PIL import Image
from ..database.db import query
from ..core import config
from .auth import attempts,lock

router=APIRouter(prefix='/api/ciudadano')
class Report(BaseModel):
    categoria:Literal['Seguridad / Robo / Sospechoso','Limpieza / Basura / Desmonte','Orden Urbano / Obstrucción Vial','Alumbrado / Infraestructura Dañada','Emergencia / Accidente']
    descripcion:str=Field(min_length=4,max_length=700)
    lat:float=Field(ge=-90,le=90)
    lon:float=Field(ge=-180,le=180)

@router.get('/contactos')
def contacts():
    return query('SELECT * FROM contacts ORDER BY grupo,nombre')

def valid_mp4(data):
    if data[4:8]!=b'ftyp': return False
    pos=0
    seen=set()
    while pos+8<=len(data):
        length=int.from_bytes(data[pos:pos+4],'big')
        tag=data[pos+4:pos+8]
        if length==1:
            length=int.from_bytes(data[pos+8:pos+16],'big')
        if length<8 or pos+length>len(data): return False
        if tag==b'moov' and b'vide' not in data[pos:pos+length]: return False
        seen.add(bytes(tag))
        pos+=length
    return pos==len(data) and {b'mdat',b'moov'}<=seen

async def evidence(req,photo=False):
    data=bytearray()
    async for chunk in req.stream():
        if len(data)+len(chunk)>12*1024*1024: raise HTTPException(413,'Máximo 12 MB')
        data.extend(chunk)
    digest=hashlib.sha256(data).hexdigest()
    ext='jpg'
    if not photo and valid_mp4(data):
        ext='mp4'
    else:
        try:
            with Image.open(io.BytesIO(data)) as img:
                if img.format!='JPEG' or img.width*img.height>24000000: raise ValueError()
                img.load()
        except Exception:
            raise HTTPException(422,'Adjunta una foto JPEG válida o un video MP4')
    path=config.BASE/'evidencias'/(uuid.uuid4().hex+'.'+ext)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return path,digest

@router.post('/reportar',status_code=201)
async def submit(request:Request,tasks:BackgroundTasks):
    with lock:
        q=attempts['report:'+request.client.host]
        now=time.time()
        while q and q[0]<now-600:q.popleft()
        if len(q)>=6:raise HTTPException(429,'Límite de reportes alcanzado')
        q.append(now)
    try:
        body=Report.model_validate_json(base64.b64decode(request.headers.get('X-Reporte',''),validate=True))
    except (ValidationError,ValueError):
        raise HTTPException(422,'Comprueba los datos y la ubicación')
    path,digest=await evidence(request)
    stamp=datetime.now(LIMA).isoformat()
    report=f'1. Reporte ciudadano · {body.categoria}\n2. Declaración sin verificar · {body.descripcion}\n3. Ubicación · {body.lat}, {body.lon}\n4. Pendiente de revisión humana.'
    try:
        eid=query("""INSERT INTO events(cid,camera,created,severity,report,digest,image,lat,lon,categoria,descripcion)
        VALUES (0,'Ciudadanía',:t,:s,:r,:h,:f,:lat,:lon,:categoria,:descripcion) RETURNING id""",t=stamp,s='URGENTE' if body.categoria.startswith('Emergencia') else 'POR VERIFICAR',r=report,h=digest,f=path.name,**body.model_dump())[0]['id']
    except Exception:
        path.unlink(missing_ok=True)
        raise
    from ..services.triage import classify_pending
    classify_pending(eid=eid)
    from .dispatch import notify
    tasks.add_task(notify,0)
    if config.GEMINI_API_KEY:
        from ..services.reportero import revisar_reporte
        tasks.add_task(revisar_reporte,eid,path,report)
    return dict(id=eid,sha256=digest)
