import json,re
from ..core.clock import local
from .triage import extract_features


def event_features(row):
    f=extract_features(row)
    f.update(json.loads(row['ml_features'] or '{}'))
    f.update(tipo_objeto=row['tipo_objeto'] or row['auto_tipo'] or f['tipo_objeto'],nivel_riesgo=row['nivel_riesgo'])
    if row['cid'] and not f.get('manual') and f.get('confianza') is None and 'MANUAL-' not in row['report']:
        match=re.search(r'Confianza del detector:\s*(\d+(?:[.,]\d+)?)\s*%',row['report'])
        if match:f['confianza']=float(match[1].replace(',','.'))/100
    return f


def attach_card(row):
    # Keep the original report and operational decision intact for audit.
    if row.get("created"): row["created"]=local(row["created"])
    f=event_features(row)
    row.pop('ml_features',None)
    row['observaciones']=f
    return row
