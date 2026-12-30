"""Share neural weights, never the per-camera tracking history."""
import threading
import weakref
from pathlib import Path
import torch
from ultralytics import YOLO
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import YAML, IterableSimpleNamespace, ROOT

_cache=weakref.WeakValueDictionary()
_guard=threading.Lock()

class Weights:
    def __init__(self,path):
        self.lock=threading.Lock()
        self.model=YOLO(path)
        self.names=self.model.names

class SharedModel:
    def __init__(self,path,device,digest=None):
        key=(str(Path(path).resolve()),str(device),digest)
        with _guard:
            shared=_cache.get(key)
            if shared is None:
                shared=Weights(path)
                _cache[key]=shared
        self.shared=shared
        self.names=shared.names
        self.tracker=None
        self.size=640

    def predict(self,frame,**kwargs):
        kwargs['imgsz']=min(self.size, kwargs.get('imgsz', self.size))
        kwargs.setdefault('classes',None)
        with self.shared.lock,torch.inference_mode():
            return self.shared.model.predict(frame,**kwargs)

    def track(self,frame,*,persist,tracker,**kwargs):
        if self.tracker is None or not persist:
            args=IterableSimpleNamespace(**YAML.load(ROOT/'cfg'/'trackers'/tracker))
            self.tracker=BYTETracker(args)
        result=self.predict(frame,**kwargs)[0].cpu()
        tracks=self.tracker.update(result.boxes.numpy(),result.orig_img)
        if len(tracks):
            result=result[tracks[:,-1].astype(int)]
            result.update(boxes=torch.as_tensor(tracks[:,:-1]))
        elif any(not t.is_activated for t in self.tracker.tracked_stracks):
            result=result[:0]
        return [result]
