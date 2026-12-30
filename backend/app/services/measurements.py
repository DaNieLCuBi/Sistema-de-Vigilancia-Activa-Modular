"""Measurements are local to a camera and one continuous tracker identity."""
from collections import deque


class Tracks:
    def __init__(self):
        self.items = {}
        self.crop = None

    def update(self, observations, stamp, width, opt):
        crop = (opt.get('zoom',1),opt.get('x'),opt.get('y'))
        if crop != self.crop:
            self.items.clear()
            self.crop = crop
        self.items = {k:v for k,v in self.items.items() if 0 <= stamp-v['last'] < 3}
        for key, features in observations.items():
            box = features.pop('box')
            x = (float(box[0])+float(box[2]))/(2*width)
            state = self.items.setdefault(key,dict(start=stamp,last=stamp,x=x,passes=deque(),gate=None))
            old = state['x']
            elapsed = stamp-state['last']
            left,right = 1/3,2/3
            # Interpolate only adjacent observations. No attempt to re-identify a lost track.
            if elapsed > 1:
                state['gate']=None
            elif elapsed>0 and x!=old:
                for gate in ((left,right) if x>old else (right,left)):
                    if not (old<gate<=x or old>gate>=x):
                        continue
                    at = state['last']+elapsed*(gate-old)/(x-old)
                    first = state['gate']
                    if first and first[0]!=gate:
                        state['passes'].append(at)
                        dt = at-first[1]
                        distance = opt.get('distancia_m')
                        if distance and crop[0]==1 and dt>=0.15 and features['tipo_objeto'] in ('MOTO','AUTO'):
                            state['speed']=round(3.6*distance/dt,2)
                        state['gate']=None
                    elif (gate==left and x>old) or (gate==right and x<old):
                        state['gate']=(gate,at)
                    else:
                        state['gate']=None
            while state['passes'] and stamp-state['passes'][0]>1800:
                state['passes'].popleft()
            state.update(last=stamp,x=x)
            features.update(permanencia_seg=round(stamp-state['start'],2),pasadas_30min=len(state['passes']))
            if 'speed' in state:
                features['velocidad_kmh']=state['speed']
        return observations
