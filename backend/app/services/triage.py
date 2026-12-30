"""Advisory event triage. Never writes dispatch status or replaces a review."""
import json,re
from functools import lru_cache
from ..core.config import BASE
from ..database.db import query

@lru_cache(maxsize=1)
def tree():
    return json.loads((BASE/'laboratorio/cart.json').read_text(encoding='utf8'))

def predict(node,values):
    if len(node)==2:
        return node[0]
    key,_,threshold,left,right=node
    value=values.get(key)
    if value is None:
        a,b=predict(left,values),predict(right,values)
        return a if a==b else None
    yes=value==threshold if isinstance(threshold,str) else value<=threshold
    return predict(left if yes else right,values)

def extract_features(row,details=None):
    info=details or {}
    report=row['report'] if row['cid'] else ''
    found=re.search(r'^- Clases presentes: (.*)$',report,re.M)
    classes=set(found.group(1).upper().split(', ')) if found else set()
    kind='OTRO'
    if 'MOTO' in classes: kind='MOTO'
    elif 'AUTO' in classes: kind='AUTO'
    elif 'PERSONA' in classes:
        count=re.search(r'Personas detectadas: (\d+)',report)
        kind='GRUPO_PERSONAS' if count and int(count[1])>1 else 'PEATON'
    if info.get('tipo_objeto') in ('MOTO','AUTO','PEATON','GRUPO_PERSONAS'):
        kind=info['tipo_objeto']
    features={'tipo_objeto':kind}
    for key in ('modelo_inferencia','modelo_arma'):
        if info.get(key): features[key]=info[key]
    legacy_count=re.search(r'^- Ocupantes de motocicleta: (\d+)',report,re.M)
    if kind=='MOTO' and legacy_count and int(legacy_count[1])>0:
        features['ocupantes']=int(legacy_count[1])
    if info.get('tipo_evento')=='INFRACCION_MOTO':
        features['tipo_objeto']=kind='MOTO'
        if (info.get('pasajeros') or 0)>0:
            features['ocupantes']=int(info['pasajeros'])
    if info.get('manual'): features['manual']=True
    for key in ('presencia_arma_operador','gesto_arma_operador'):
        if info.get(key) in ('SI','NO'):
            features[key]=info[key]
    if info.get('tipo_evento') in ('ARMA','ARMA_EN_ESCENA') or 'ARMA' in classes:
        features['arma_detectada']='SI'
        if info.get('origen_arma') in ('modelo_propio','respaldo','revision_humana'):
            features['origen_arma']=info['origen_arma']
        for key in ('persona_candidata','relacion_arma'):
            if info.get(key): features[key]=info[key]
    if info.get('placa_detectada')=='SI':features['placa_detectada']='SI'
    if info.get('cascos_ocupantes'):features['cascos_ocupantes']=info['cascos_ocupantes']
    if info.get('sintetico'): features['sintetico']=True
    if not info.get('manual') and info.get('confianza') is not None:
        score=float(info['confianza'])
        if 0<=score<=1:features['confianza']=score
    if kind in ('PEATON','GRUPO_PERSONAS'):
        features['placa_oculta']='NO'
    if 'PELEA' in classes or info.get('tipo_evento')=='PELEA':
        features['agresion']='SI'
    for key in ('iluminacion','agresion','gesto_arma','casco_peaton','placa_oculta'):
        if info.get(key) in ('SI','NO','DIA','NOCHE'):features[key]=info[key]
    for key in ('ocupantes','permanencia_seg','velocidad_kmh','pasadas_30min'):
        if isinstance(info.get(key),(int,float)):features[key]=info[key]
    if info.get('placa') in ('VISIBLE','CUBIERTA','SEMICUBIERTA','SIN_PLACA'):
        features['placa_oculta']='NO' if info['placa']=='VISIBLE' else 'SI'
        features['placa']=info['placa']
    return features

def classify(row,details=None):
    features=extract_features(row,details)
    kind=features['tipo_objeto']
    level=predict(tree(),features)
    if level:
        return level,kind,'CART Java · experimental'
    fallback={'CRITICA':'ALERTA','CRÍTICA':'ALERTA','URGENTE':'ALERTA','ALTA':'ALERTA','MEDIA':'SOSPECHOSO','BAJA':'NORMAL'}
    return fallback.get(row['severity'],'POR VERIFICAR'),kind,'Severidad original'

def classify_pending(details=None,eid=None):
    rows=query('SELECT id,cid,report,severity,ml_features FROM events WHERE auto_nivel IS NULL AND (:i=0 OR id=:i)',i=eid or 0)
    for row in rows:
        if details is None and row.get('ml_features'):
            details_for_row=json.loads(row['ml_features'])
        else:
            details_for_row=details
        level,kind,source=classify(row,details_for_row)
        query('UPDATE events SET ml_features=:f,auto_nivel=:l,auto_tipo=:k,auto_fuente=:s WHERE id=:i AND auto_nivel IS NULL',
              f=row.get('ml_features') or json.dumps(extract_features(row,details_for_row)),l=level,k=kind,s=source,i=row['id'])
