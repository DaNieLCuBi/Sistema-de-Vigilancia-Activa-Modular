"""Benchmark presence per labelled frame. No DB or online fallback."""
import csv, json, time
import cv2
from app.services.forensics import registry,sha
from app.services.detector import DetectorVial
import os

def scores(tp,fp,fn):
    def ratio(n,d):
        return round(n/d,5) if d else None
    return dict(tp=tp,fp=fp,fn=fn,precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),
                f1=ratio(2*tp,2*tp+fp+fn))

def run(args):
    import torch
    from ultralytics import YOLO
    path=registry().get('experimental_'+args.experimental)
    if not path or sha(path.read_bytes())!=os.getenv('LAB_SHA256_'+args.experimental.upper()):
        print('Peso ausente o SHA-256 sin verificar')
        return 2
    gpu=args.device!='cpu'
    if gpu and not torch.cuda.is_available():
        print('CUDA no disponible')
        return 2
    if gpu:
        torch.cuda.reset_peak_memory_stats()
    model=YOLO(str(path))
    classes=DetectorVial._mapear_clases(model.names)
    target={'armas':'arma_fuego','casco':'casco','placas':'placa'}[args.experimental]
    print(json.dumps(dict(clases=classes,objetivo=target)))
    if target not in classes.values():
        print('Sin clase compatible')
        return 2
    labels={}
    if args.etiquetas:
        with args.etiquetas.open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                i=int(row['frame'])
                if i<=0 or i in labels or row['presente'] not in ('SI','NO'):
                    raise ValueError('Etiquetas inválidas o repetidas')
                labels[i]=row['presente']=='SI'
    tp=fp=fn=tn=n=0
    cap=cv2.VideoCapture(str(args.archivo))
    start=time.perf_counter()
    try:
        while n<args.frames:
            ok,frame=cap.read()
            if not ok:break
            n+=1
            pred=model.predict(frame,device=args.device,half=gpu,conf=args.umbral,imgsz=640,verbose=False)[0]
            found=any(classes.get(int(c))==target for c in pred.boxes.cls.tolist())
            if args.negativo and n not in labels:labels[n]=False
            if n in labels:
                tp+=found and labels[n]
                fp+=found and not labels[n]
                fn+=not found and labels[n]
                tn+=not found and not labels[n]
    finally:
        cap.release()
    elapsed=time.perf_counter()-start
    if not n or any(i>n for i in labels):
        print('Faltan fotogramas de prueba')
        return 2
    print(json.dumps(dict(modelo=args.experimental,sha256=sha(path.read_bytes()),umbral=args.umbral,
          dispositivo=args.device,frames=n,etiquetas=len(labels),fps=round(n/elapsed,2),
          vram_mib=round(torch.cuda.max_memory_allocated()/1048576,2) if gpu else None,
          tn=tn,**scores(tp,fp,fn))))
    return 1 if args.negativo and fp else 0
