"""Predicciones de S3 independientes de la prioridad y del despacho de S2."""
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from .triage import extract_features
from ..core.config import BASE

LAB = BASE / 'laboratorio'
FIELDS = ('hora','iluminacion','tipo_objeto','ocupantes','casco_peaton','placa',
          'placa_oculta','agresion','gesto_arma','permanencia_seg','velocidad_kmh','pasadas_30min')
LOCK = threading.Lock()
_cache = {}
_version = None


def features(row, hour):
    values = extract_features(row)
    values.update(json.loads(row.get('ml_features') or '{}'))
    kind = row['tipo_objeto'] or values.get('tipo_objeto')
    values['hora'] = hour
    values.setdefault('iluminacion', 'DIA' if 6 <= hour < 18 else 'NOCHE')
    values['tipo_objeto'] = kind if kind in ('MOTO','PEATON','GRUPO_PERSONAS','AUTO') else ''
    if kind in ('PEATON','GRUPO_PERSONAS'):
        values.update(placa='NA',placa_oculta='NO')
    elif values.get('placa') is None and values.get('placa_oculta')=='NO':
        values.pop('placa_oculta')
    if values.get('gesto_arma') not in ('SI','NO'):
        values.pop('gesto_arma',None)
    return tuple(str(values.get(key,'')) for key in FIELDS)


def predict_batch(inputs):
    from ..api.java_lab import jdk
    global _version
    sources = [LAB/'src'/(f+'.java') for f in ('Historial','ConWeka','ArbolDecision')]
    jars = [LAB/'lib'/name for name in ('weka.jar','bounce.jar')]
    csv = LAB/'eventos_cruce.csv'
    with LOCK:
        version = tuple(f.stat().st_mtime_ns for f in [*sources,*jars,csv])
        if version != _version or len(_cache)>50000:
            _cache.clear()
            _version = version
        missing = sorted(set(inputs)-_cache.keys())
        if missing:
            compiler, java = jdk()
            with tempfile.TemporaryDirectory(dir=LAB,prefix='hist-') as folder:
                cp = os.pathsep.join(map(str,[folder,*jars]))
                def run(cmd, payload=''):
                    proc = subprocess.run(cmd,input=payload,cwd=folder,capture_output=True,
                                          encoding='utf8',errors='replace',timeout=45)
                    if proc.returncode:
                        raise RuntimeError((proc.stderr or proc.stdout)[-1200:])
                    return proc.stdout
                run([compiler,'-proc:none','-encoding','UTF-8','-cp',cp,'-d',folder,*sources])
                header = '\t'.join(('index',*FIELDS))
                lines = ['\t'.join((str(i),*x)) for i,x in enumerate(missing)]
                out = run([java,'-Xmx384m','-Dfile.encoding=UTF-8','-Duser.home='+folder,
                           '-DWEKA_HOME='+str(Path(folder)/'wekafiles'),'-cp',cp,'Historial',csv],
                          '\n'.join([header,*lines])+'\n')
                predictions = {}
                for line in out.splitlines():
                    if line.startswith('RESULT\t'):
                        _,idx,a,b = line.split('\t')
                        predictions[missing[int(idx)]] = (a,b)
                if len(predictions)!=len(missing):
                    raise RuntimeError('Java devolvió resultados incompletos.')
                _cache.update(predictions)
        return [_cache[x] for x in inputs]


def analyze(rows, summarize):
    inputs = [features(row,dt.hour) for row,dt in rows]
    try:
        predictions = predict_batch(inputs) if inputs else []
    except (OSError,RuntimeError,subprocess.TimeoutExpired) as exc:
        return {'error':str(exc)}
    details = []
    for (row,dt), (cart,weka), vals in zip(rows,predictions,inputs):
        details.append(dict(id=row['id'],fecha=dt.isoformat(timespec='seconds'),hora=dt.hour,
                            tipo=row['tipo_objeto'] or 'OTRO', origen=row['camera'],
                            registrado=row['nivel_riesgo'],revisado=bool(row['revisado']),
                            cart=cart,weka=weka,variables=dict(zip(FIELDS,vals))))
    result = {model:summarize((r['hora'],r['tipo'],r[model]) for r in details)
              for model in ('cart','weka')}
    result['eventos'] = details
    return result
