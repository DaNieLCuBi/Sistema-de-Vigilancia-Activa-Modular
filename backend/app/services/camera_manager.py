import json, logging, os, queue, threading, time
from collections import Counter
from datetime import datetime
from pathlib import Path
import cv2
import hashlib
import uuid
import numpy as np
from ..core import config
from ..core.clock import local
from .capabilities import measure, DemoSession
from ..database.db import query

log=logging.getLogger('uvicorn.error')

def demo_source(name, source):
    selected = {s.strip().casefold() for s in os.getenv('VIGIA_DEMO_CAMERAS','').split(',') if s.strip()}
    clip = source.casefold().split('?')[0]
    return name.casefold() in selected or (
        clip.endswith('.mp4') and any(word in Path(clip).stem for word in ('poligono','polígono','demo_'))
    )

def archive_demo(cam, frame, event):
    folder = config.BASE / 'evidencias' / 'experimental'
    folder.mkdir(parents=True, exist_ok=True)
    stem = folder / uuid.uuid4().hex
    ok, jpg = cv2.imencode('.jpg', frame)
    if not ok:
        raise ValueError('Error al codificar evidencia experimental')
    record = dict(experimental=True, estado='REVISION_HUMANA', validado=False,
                  camara=cam.name, cid=cam.id, fecha=event['captura_iso'],
                  tipo_evento=event.get('tipo_evento','MANUAL' if event.get('manual') else 'OTRO'),
                  id=event['id'], confianza=float(event['confianza']),
                  especialistas=event.get("especialistas", {}),
                  modelo_inferencia=event.get("modelo_inferencia"), modelo_arma=event.get("modelo_arma"),
                  origen_arma=event.get('origen_arma'), tipo_arma=event.get('tipo_arma'),
                  persona_candidata=event.get('persona_candidata'),
                  relacion_arma=event.get('relacion_arma'), gesto_arma=event.get('gesto_arma'),
                  motivo=event.get('motivo'), imagen=stem.name+'.jpg',
                  sha256=hashlib.sha256(jpg).hexdigest())
    with stem.with_suffix('.jpg').open('xb') as file:
        file.write(jpg.tobytes())
    with stem.with_suffix('.json').open('x',encoding='utf8') as file:
        json.dump(record,file,ensure_ascii=False)
    log.info('EXPERIMENTAL REVISION_HUMANA cam=%s tipo=%s archivo=%s', cam.id, record['tipo_evento'], stem.name)

gamma=np.array([255*(i/255)**(1/1.45) for i in range(256)],dtype=np.uint8)

def local_capture(index):
    """Check actual frames, including drivers that open but never deliver video."""
    backends = (cv2.CAP_DSHOW, cv2.CAP_MSMF) if os.name=='nt' else (cv2.CAP_ANY,)
    for backend in backends:
        cap = None
        try:
            cap = cv2.VideoCapture(index, backend)
            if cap.isOpened():
                for _ in range(3):
                    ok, frame = cap.read()
                    if ok and frame is not None and frame.size:
                        return cap
        except cv2.error:
            pass
        if cap is not None:
            cap.release()
    raise OSError('Cámara local sin imagen')

def discover(active=()):
    names = {}
    if os.name=='nt':
        try:
            from pygrabber.dshow_graph import FilterGraph
            names = dict(enumerate(FilterGraph().get_input_devices()))
        except Exception:
            log.info('DirectShow sin nombres. Se usarán índices USB.')
    found = {int(c.source):names.get(int(c.source),c.name) for c in active
             if c.source.isdecimal() and c.jpeg is not None}
    limit = len(names) or int(os.getenv('USB_LIMIT','8'))
    for i in range(limit):
        if i in found:
            continue
        try:
            cap = local_capture(i)
        except OSError:
            continue
        cap.release()
        found[i] = names.get(i) or f'USB {i}'
    return found

def open_source(src):
    if src.isdecimal():
        return local_capture(int(src))
    if src.startswith(('rtsp://','rtsps://')):
        return cv2.VideoCapture(src,cv2.CAP_FFMPEG,[cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,5000,cv2.CAP_PROP_READ_TIMEOUT_MSEC,5000])
    return cv2.VideoCapture(str(config.BASE/'videos'/src))

def pattern(cid):
    frame=np.full((450,800,3),(37,30,18),np.uint8)
    for i in range(0,800,40):
        cv2.line(frame,(i,0),(i,450),(55,46,30))
        cv2.line(frame,(0,i),(800,i),(55,46,30))
    x=int(400+240*np.sin(time.time()+cid))
    cv2.circle(frame,(x,225),68,(155,211,48) if cid%2 else (240,150,75),3,cv2.LINE_AA)
    cv2.drawMarker(frame,(400,225),(170,170,170),cv2.MARKER_CROSS,32,1)
    cv2.putText(frame,'TEST  /  %02d    '%cid+time.strftime('%H:%M:%S'),(24,417),0,.65,(190,205,208),1,cv2.LINE_AA)
    return frame

def dispose(detector):
    if detector and detector.pose_thread:
        detector._pose_queue.put(None)
        detector.pose_thread.join()

class Capture:
    def __init__(self,row,manager):
        self.id,self.name,self.source=row['id'],row['name'],row['source']
        self.options=json.loads(row['settings'])
        self.manager=manager
        self.lock=threading.Lock()
        self.reset=threading.Event()
        self.stop=threading.Event()
        self.jpeg=self.frame=None
        self.track_epoch=0
        self.dataset_sample=None
        self.light=None
        self.scene,self.total={},Counter()
        self.status='Iniciando'
        self.engine=None
        self.fps=0
        self.test=self.source.startswith('test:')
        self.experimental=demo_source(self.name,self.source)
        self.specialists_enabled=not self.test
        self.lab=DemoSession()
        self.last_annotations=None
        self.ai_fps=0
        self.ai_status='Inactiva' if self.test else 'Cargando'
        self.pending=queue.Queue(maxsize=1)
        self.worker=threading.Thread(target=self.infer,daemon=True)
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def infer(self):
        detector=None
        seen=set()
        last=0
        frames=0
        t=time.monotonic()
        try:
            while not self.stop.is_set():
                try:
                    stamp,frame,opt,light,captured=self.pending.get(timeout=.25)
                except queue.Empty:
                    continue
                try:
                    target=(self.manager.device,opt['pose'])
                    if self.engine!=target or self.reset.is_set():
                        self.reset.clear()
                        self.engine=None
                        self.capability_snapshot=None
                        self.lab.stamp=0
                        self.lab.last.clear()
                        self.dataset_sample=None
                        self.last_annotations=None
                        dispose(detector)
                        detector=None
                        from .measurements import Tracks
                        tracks=Tracks()
                        seen.clear()
                        last=0
                        from .detector import DetectorVial
                        detector=DetectorVial(device=target[0],pose=target[1],
                                             experimental=bool(self.specialists_enabled))
                        self.engine=target
                        self.ai_status='Calentando'
                        continue
                    size=480 if self.manager.real_count>1 else 640
                    for model in (detector.model_general,detector.model_especial,detector.model_casco,detector.model_armas):
                        if model is not None:
                            model.size=size
                    config.zones.set(opt['roi'])
                    detector.configurar_nivel_confianza(self.manager.level)
                    annotated,events=detector.analizar_fotograma(frame)
                    if self.stop.is_set() or opt is not self.options or target[0]!=self.manager.device:
                        continue
                    if getattr(tracks,'epoch',None)!=self.track_epoch:
                        tracks=Tracks()
                        tracks.epoch=self.track_epoch
                    samples=tracks.update(getattr(detector,'dataset_tracks',{}),stamp,frame.shape[1],opt)
                    if not self.experimental:
                        self.dataset_sample=(stamp,light,samples,captured)
                    for event in events:
                        event['modelo_inferencia']=detector.modelo_inferencia
                        if self.experimental:
                            event['especialistas']=detector.especialistas
                        event['captura_iso']=captured
                        event['iluminacion']=light
                        sample=samples.get(event['id'])
                        if sample:
                            event.update({k:v for k,v in sample.items() if k!='confianza'})
                        if event.get('tipo_evento')=='PELEA':
                            event.update(tipo_objeto='GRUPO_PERSONAS',agresion='SI')
                            involved=event.get('ids_involucrados',[])
                            if involved and all(k in samples for k in involved):
                                event['permanencia_seg']=min(samples[k]['permanencia_seg'] for k in involved)
                                for k in involved:samples[k]['agresion']='SI'
                    scene={k:int(v) for k,v in detector.conteos_escena.items()}
                    caps=measure(detector,opt['pose'],scene,config.PERMITIR_ARMAS_EN_POSE)
                    mask=cv2.inRange(cv2.absdiff(annotated,frame),(0,0,0),(0,0,0))
                    # Publish one immutable snapshot. Slow inference must not expire it before display.
                    finished=time.monotonic()
                    if finished-stamp < .85:
                        self.last_annotations=(min(stamp+.85,finished+.45),opt,annotated,cv2.bitwise_not(mask))
                    else:
                        self.last_annotations=None
                    now=time.monotonic()
                    frames+=1
                    if now-t>=1:
                        self.ai_fps=round(frames/(now-t),1)
                        t,frames=now,0
                    with self.lock:
                        if not self.experimental:
                            self.scene=scene
                            self.total.update(scene)
                        elif not opt['pose']:
                            self.lab.update(detector,captured,now)
                        self.capability_snapshot=(stamp,opt['pose'],caps)
                        self.ai_status='Activa'
                    for ev in sorted(events,key=lambda e:e.get('prioridad',0),reverse=True):
                        if ev['id'] not in seen and (ev.get('inmediato') or now-last>=4):
                            if self.manager.submit(self,annotated,ev):
                                seen.add(ev['id'])
                                last=now
                except Exception as exc:
                    self.ai_status='Error de IA'
                    self.engine=None
                    self.ai_fps=0
                    self.last_annotations=None
                    log.error('IA cámara %s: %s %s',self.id,type(exc).__name__,'')
                    self.stop.wait(2)
        finally:
            dispose(detector)

    def run(self):
        cap=None
        if not self.test:
            self.worker.start()
        try:
            while not self.stop.is_set():
                try:
                    if not self.test:
                        self.status='Conectando'
                        cap=open_source(self.source)
                        if not cap.isOpened():
                            raise OSError()
                        cap.set(cv2.CAP_PROP_BUFFERSIZE,1)
                        if self.source.isdecimal():
                            cap.set(cv2.CAP_PROP_FPS,30)
                    rate=cap.get(cv2.CAP_PROP_FPS) if self.source.lower().endswith('.mp4') else 30
                    period=1/max(1,min(30,rate or 30))
                    t=deadline=time.monotonic()
                    frames=index=0
                    previous=None
                    while not self.stop.is_set():
                        start=time.monotonic()
                        opt=self.options
                        if self.test:
                            frame=pattern(self.id)
                        else:
                            if previous!=opt['focus'] and self.source.isdecimal():
                                cap.set(cv2.CAP_PROP_AUTOFOCUS,int(opt['focus']))
                                if not opt['focus']:
                                    cap.set(cv2.CAP_PROP_FOCUS,35)
                                previous=opt['focus']
                            ok,frame=cap.read()
                            if not ok and self.source.lower().endswith('.mp4'):
                                self.track_epoch+=1
                                cap.set(cv2.CAP_PROP_POS_FRAMES,0)
                                ok,frame=cap.read()
                            if not ok or frame is None:
                                raise OSError()
                        width=config.VIDEO_WIDTH
                        if frame.shape[:2]!=(width*9//16,width):
                            frame=cv2.resize(frame,(width,width*9//16))
                        h,w=frame.shape[:2]
                        a,b=int(w/opt['zoom']),int(h/opt['zoom'])
                        x,y=int((w-a)*opt['x']),int((h-b)*opt['y'])
                        if a!=w:
                            frame=cv2.resize(frame[y:y+b,x:x+a],(w,h))
                        brightness=cv2.mean(cv2.cvtColor(cv2.resize(frame,(160,90)),cv2.COLOR_BGR2GRAY))[0]
                        self.light=None if brightness<=1 or brightness>=254 else ('NOCHE' if brightness<65 else 'DIA')
                        if opt['night']=='ON' or (opt['night']=='AUTO' and brightness<65):
                            frame=cv2.LUT(frame,gamma)
                        if not self.test:
                            if index%self.manager.skip==0:
                                try:
                                    self.pending.get_nowait()
                                except queue.Empty:
                                    pass
                                self.pending.put_nowait((start,frame,opt,self.light,local()))
                            index+=1
                            cached=self.last_annotations
                            if cached and cached[1] is opt and start < cached[0] and cached[2].shape == frame.shape:
                                frame=cv2.copyTo(cached[2],cached[3],frame.copy())
                        jpeg=cv2.imencode('.jpg',frame,[cv2.IMWRITE_JPEG_QUALITY,80])[1].tobytes()
                        frames+=1
                        if start-t>=1:
                            self.fps=round(frames/(start-t),1)
                            frames,t=0,start
                        with self.lock:
                            first_image=self.jpeg is None
                            self.frame,self.jpeg=frame,jpeg
                            self.status='Prueba' if self.test else 'En vivo'
                        if self.source.isdecimal() and first_image:
                            self.manager.sync_tests()
                        deadline=max(deadline+period,time.monotonic())
                        self.stop.wait(max(0,deadline-time.monotonic()))
                except Exception as exc:
                    with self.lock:
                        self.track_epoch+=1
                        self.dataset_sample=None
                        self.status='Reconectando' 
                        self.jpeg=self.frame=None
                        self.fps=0
                        self.scene={}
                    log.warning('Cámara %s: %s',self.id,type(exc).__name__)
                    if self.source.isdecimal():
                        self.manager.sync_tests()
                    if cap is not None:
                        cap.release()
                        cap=None
                    self.stop.wait(4)
                finally:
                    if cap is not None:
                        cap.release()
                        cap=None
        finally:
            if not self.test:
                self.worker.join()

class CameraManager:
    def __init__(self):
        self.active={}
        self.jobs=queue.Queue(16)
        self.outbox=queue.Queue(16)
        self.lock=threading.RLock()
        self.dropped=0
        self.telegram=False
        self.real_count=0
        self.skip=config.FRAME_SKIP or 2
        self.tests={}
        self.closing=False

    def start(self, defaults):
        self.closing=False
        self.tests.clear()
        import torch
        self.cuda=torch.cuda.is_available()
        import platform
        self.hardware={'cpu':platform.processor() or 'CPU','cuda:0':torch.cuda.get_device_name(0) if self.cuda else None}
        self.device='cuda:0' if self.cuda and config.INFERENCE_DEVICE!='cpu' else 'cpu'
        self.configured=bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)
        self.telegram=self.configured and os.getenv('TELEGRAM_ENABLED','1')=='1'
        self.delivery='Sin verificar' if self.configured else 'Sin configurar'
        self.level=query("SELECT value FROM settings WHERE name='level'")[0]['value']
        devices=discover()
        if devices:
            index=min(devices)
            src=str(index)
            name=devices[index][:70]
            existing=query('SELECT name,source FROM cameras')
            used={r['name'] for r in existing}
            if not any(r['source'].isdecimal() and int(r['source'])==index for r in existing):
                suffix=0
                while name in used:
                    suffix+=1
                    name=f'{devices[index][:45]} · USB {index} ({suffix})'
                query('INSERT INTO cameras(name,source,settings) VALUES (:n,:s,:o) ON CONFLICT DO NOTHING',
                      n=name,s=src,o=defaults)
                log.info('Cámara local %s registrada: %s',index,name)
        for fn in [self.audit,self.notify]:
            threading.Thread(target=fn,daemon=True).start()
        for row in query("SELECT * FROM cameras ORDER BY CASE WHEN source='0' THEN 0 ELSE 1 END,id"):
            self.replace(row['id'],row)

    def sync_tests(self):
        with self.lock:
            if self.closing:
                return
            live=any(c.source.isdecimal() and c.jpeg is not None for c in self.active.values())
            for cid,row in self.tests.items():
                if live and cid in self.active:
                    self.active.pop(cid).stop.set()
                elif not live and cid not in self.active:
                    self.active[cid]=Capture(row,self)

    def replace(self,cid,row=None):
        with self.lock:
            old=self.active.pop(cid,None)
            if old:
                old.stop.set()
            self.tests.pop(cid,None)
            if row and json.loads(row['settings'])['enabled']:
                if row['source'].startswith('test:'):
                    self.tests[cid]=row
                else:
                    self.active[cid]=Capture(row,self)
            self.real_count=sum(not cam.test for cam in self.active.values())
            self.skip=config.FRAME_SKIP or (3 if self.real_count>=4 else 2)
            self.sync_tests()

    def close(self):
        with self.lock:
            self.closing=True
        threads=list(self.active.values())
        for cam in threads:
            cam.stop.set()
        for cam in threads:
            cam.thread.join(6)
        self.jobs.put(None)
        self.jobs.join()
        self.outbox.put(None)
        self.outbox.join()
        self.active.clear()

    def submit(self,cam,frame,event):
        try:
            event=dict(event)
            event.setdefault('iluminacion',getattr(cam,'light',None))
            event['sintetico']=cam.test
            event.setdefault('captura_iso',local())
            self.jobs.put_nowait((cam,frame.copy(),event))
            return True
        except queue.Full:
            self.dropped+=1
            return False

    def audit(self):
        reporter=None
        while True:
            job=self.jobs.get()
            try:
                if job is None:
                    return
                cam,frame,ev=job
                if getattr(cam,'experimental',False):
                    archive_demo(cam,frame,ev)
                    continue
                if reporter is None:
                    from .reportero import ReporteroIA
                    reporter=ReporteroIA()
                manual=bool(ev.get('manual'))
                urgent=bool(ev.get('inmediato'))
                path,v=reporter.procesar_alerta_con_retorno(frame,ev['id'],ev['confianza'],
                    detalles=dict(ev,fuente_video=cam.name),es_manual=manual,es_prioritaria=urgent,forzar_fallback=cam.test)
                if manual or urgent or v['confirmado']:
                    from .triage import extract_features
                    signals=extract_features(dict(cid=cam.id,report=v['resumen']),ev)
                    eid=query('INSERT INTO events(cid,camera,created,severity,report,digest,image,lat,lon,ubicacion,ml_features) VALUES (:c,:n,:t,:s,:r,:d,:f,:lat,:lon,:loc,:signals) RETURNING id',
                        signals=json.dumps(signals),
                        lat=cam.options.get('lat'),lon=cam.options.get('lon'),loc=cam.options.get('ubicacion'),
                        c=cam.id,n=cam.name,t=ev['captura_iso'],
                        s=v['severidad'],r=v['resumen'],d=v['sha256'],f=Path(path).name)[0]['id']
                    from .triage import classify_pending
                    classify_pending(ev,eid)
                    if not cam.test:
                        from ..api.dispatch import enqueue_push
                        enqueue_push(cam.id)
                    if self.telegram and config.TELEGRAM_BOT_TOKEN and not cam.test:
                        from .notificador import formatear_mensaje_alerta
                        message=formatear_mensaje_alerta(ev['id'],ev['confianza'],dict(ev,fuente_video=cam.name),v['severidad'],v['resumen'],v['sha256'],v.get('placa_leida',''))
                        self.delivery="En cola"
                        try:
                            self.outbox.put_nowait((message,path))
                        except queue.Full:
                            self.delivery="Error: cola llena"
                            raise
            except Exception as exc:
                self.dropped+=1
                log.error('Auditoría o cola: %s',type(exc).__name__)
            finally:
                self.jobs.task_done()

    def notify(self):
        while True:
            item=self.outbox.get()
            try:
                if item is None:
                    return
                from .notificador import enviar_alerta_telegram, enviar_documento_telegram
                if item[0]=='HISTORY':
                    ok=enviar_documento_telegram(item[1],'Historial SEM-LIMA-001')
                    self.delivery='Conectado' if ok else 'Error'
                    if not ok:
                        self.dropped+=1
                    continue
                ok=enviar_alerta_telegram(*item)
                self.delivery='Conectado' if ok else 'Error'
                if not ok:
                    self.dropped+=1
            except Exception:
                self.delivery="Error"
                self.dropped+=1
            finally:
                self.outbox.task_done()

manager=CameraManager()


