"""Run in backend with .venv/Scripts/python -I -B scripts/audit_pt.py casco"""
from pathlib import Path
import os, sys, json, hashlib, time, tempfile

base=Path(__file__).resolve().parents[1]
root=base/'models'/'experimental'
name=sys.argv[1]
assert name in ('casco','armas','placas')
file=root/(name+'.pt')
record=next(i for i in json.loads((root/'manifest.json').read_text()) if i['archivo']==file.name)
digest=hashlib.sha256(file.read_bytes()).hexdigest()
if file.is_symlink() or digest != record['sha256_publicado'] or digest!=record['sha256_local']:
    raise ValueError('Peso sin verificar')
tmp=tempfile.TemporaryDirectory()
os.environ.update(PMV_ISOLATED_TEST='1',YOLO_OFFLINE='true',YOLO_AUTOINSTALL='false',
    YOLO_CONFIG_DIR=tmp.name, DATABASE_URL='sqlite:///:memory:', GEMINI_API_KEY='',
    TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',MODELO_ARMAS_PATH='',MODELO_ESPECIAL_PATH='',
    MODELO_CASCO_PATH='',USAR_YOLO_WORLD_RESPALDO='false',PERMITIR_ARMAS_EN_POSE='false')
import torch, ultralytics, cv2
from ultralytics.nn.tasks import DetectionModel
from ultralytics.nn.modules import Conv, C2f, Bottleneck, SPPF, Concat, Detect, DFL
from ultralytics.utils import IterableSimpleNamespace
from ultralytics.utils.loss import v8DetectionLoss, BboxLoss
from ultralytics.utils.tal import TaskAlignedAssigner
from torch.nn import Sequential,Conv2d,BatchNorm2d,SiLU,ModuleList,MaxPool2d,Upsample,BCEWithLogitsLoss
from torch.nn.modules.linear import Identity
torch.serialization.add_safe_globals([DetectionModel,Conv,C2f,Bottleneck,SPPF,Concat,Detect,DFL,
    IterableSimpleNamespace,v8DetectionLoss,BboxLoss,TaskAlignedAssigner,Sequential,Conv2d,
    BatchNorm2d,SiLU,ModuleList,MaxPool2d,Upsample,BCEWithLogitsLoss,Identity,set,torch.Size])
os.environ['TORCH_FORCE_WEIGHTS_ONLY_LOAD']='1'
sys.path[:0]=[str(base),str(base/'scripts')]
from app.services.detector import DetectorVial
os.environ['LAB_SHA256_'+name.upper()]=digest
if len(sys.argv)>2:
    import diagnosticar_escena
    sys.argv=['diagnosticar_escena.py',*sys.argv[2:],'--experimental',name]
    sys.exit(diagnosticar_escena.main())
model=ultralytics.YOLO(str(file))
img=cv2.imread(str(ultralytics.utils.ASSETS/'bus.jpg'))
info=dict(names=model.names,mapping=DetectorVial._mapear_clases(model.names),
    arch=[type(m).__name__ for m in model.model.model],params=sum(p.numel() for p in model.model.parameters()),
    train_size=model.ckpt.get('train_args',{}).get('imgsz'),ultralytics=ultralytics.__version__,
    task=model.task,torch=torch.__version__)
print(json.dumps(info),flush=True)
if torch.cuda.is_available():
    torch.cuda.reset_peak_memory_stats()
    def predict():
        return model.predict(img,device='cuda:0',imgsz=640,quantize=16,verbose=False)
    for _ in range(5):predict()
    torch.cuda.synchronize()
    start=time.perf_counter()
    for _ in range(60):predict()
    torch.cuda.synchronize()
    info.update(fps=round(60/(time.perf_counter()-start),2),vram_mib=round(torch.cuda.max_memory_allocated()/1048576,2),
                fp16=bool(model.predictor.model.fp16),gpu=torch.cuda.get_device_name())
if 'VIGIA_FIXTURES' in os.environ:
    info['fixtures']={}
    for p in sorted(Path(os.environ['VIGIA_FIXTURES']).glob('*.jpg')):
        img=cv2.imread(str(p))
        result=model.predict(img,device='cuda:0',imgsz=640,conf=.65,quantize=16,verbose=False)[0]
        info['fixtures'][p.name]=[[model.names[int(b.cls.item())],round(b.conf.item(),3)] for b in result.boxes]
print('AUDIT '+json.dumps(info))
