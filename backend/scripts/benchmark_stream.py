import os
os.environ.update(PMV_ISOLATED_TEST='1',TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',GEMINI_API_KEY='')
import os,time,tempfile,sys
from pathlib import Path
from unittest.mock import patch
import cv2,numpy as np
os.environ.update(YOLO_OFFLINE='true',YOLO_AUTOINSTALL='false',GEMINI_API_KEY='',TELEGRAM_BOT_TOKEN='')
from app.services import camera_manager as cm, detector
from app.api.cameras import Options
import torch
from collections import Counter
count=Counter()
original=detector.DetectorVial.analizar_fotograma
def measure(self,*args,**kwargs):
    result=original(self,*args,**kwargs)
    count[id(self)]+=1
    return result
detector.DetectorVial.analizar_fotograma=measure
print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    (base/'videos').mkdir()
    writer=cv2.VideoWriter(str(base/'videos'/'bench.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),30,(960,540))
    assert writer.isOpened()
    from ultralytics.utils import ASSETS
    scene=cv2.imread(str(ASSETS/'bus.jpg')) if os.getenv('BENCH_SCENE') else None
    if scene is not None:
        scene=cv2.resize(scene[320:775],(960,540))
    for i in range(120):
        frame=np.full((540,960,3),90,np.uint8)
        if scene is not None:
            frame=np.roll(scene,i//4,axis=1)
        cv2.circle(frame,(i*7,240),50,(230,140,90),-1)
        writer.write(frame)
    writer.release()
    for n in map(int,sys.argv[1:]):
        manager=cm.CameraManager()
        manager.level=2
        manager.device='cuda:0' if torch.cuda.is_available() else 'cpu'
        count.clear()
        with patch.object(cm.config,'BASE',base):
            for i in range(n):
                manager.replace(i,dict(id=i,name=str(i),source='bench.mp4',settings=Options(pose=bool(i%2)).model_dump_json()))
            cams=list(manager.active.values())
            until=time.monotonic()+60
            try:
                while len(count)<n or min(count.values())<3:
                    if time.monotonic()>until: raise RuntimeError([c.status for c in cams])
                    time.sleep(.1)
                if scene is not None:
                    print('PERSONAS',[c.scene.get('personas_detectadas') for c in cams])
                last=[None]*n
                video=[0]*n
                initial=count.copy()
                t=time.monotonic()
                while time.monotonic()-t<8:
                    for i,c in enumerate(cams):
                        if c.jpeg and c.jpeg is not last[i]:
                            video[i]+=1
                            last[i]=c.jpeg
                    time.sleep(.002)
                dt=time.monotonic()-t
                print('RESULT',n,'video',[round(x/dt,1) for x in video],'IA',[round((count[k]-initial[k])/dt,1) for k in count],flush=True)
            finally:
                for c in cams:c.stop.set()
                for c in cams:c.thread.join(15)
