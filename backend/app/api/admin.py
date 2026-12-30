from fastapi import APIRouter, Depends, HTTPException, Request
from ..core import config
from ..core.security import admin
from ..services.camera_manager import manager
from ..services.notificador import probar_telegram
from pathlib import Path
import hashlib,json
from ..services import detector as detector_service

router=APIRouter(prefix='/api/admin',dependencies=[Depends(admin)])

@router.get('/credenciales')
def read_credentials():
    return config.masked_credentials()

@router.post('/credenciales')
async def update_credentials(request:Request):
    if request.headers.get('content-type','').split(';')[0]!='application/json':
        raise HTTPException(415,'Se requiere JSON')
    try:
        data=await request.json()
        with config.credential_lock:
            result=config.save_credentials(data)
            if 'TELEGRAM_BOT_TOKEN' in data or 'TELEGRAM_CHAT_ID' in data:
                if not manager.configured:
                    manager.telegram=bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)
                manager.configured=bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)
                manager.delivery='Sin verificar' if manager.configured else 'Sin configurar'
            return result
    except ValueError:
        raise HTTPException(422,'Comprueba el formato de las credenciales')
    except OSError:
        raise HTTPException(500,'No se pudo guardar la configuración')

@router.post('/probar_telegram')
def test_telegram():
    ok,status=probar_telegram()
    manager.delivery='Conectado' if ok else 'Error'
    if not ok:
        raise HTTPException(502,status)
    return {'ok':True,'message':status}

@router.get('/armas-anonimas')
def armas_anonimas():
    return {'enabled': bool(config.PERMITIR_ARMAS_CLASE_ANONIMA)}

@router.post('/armas-anonimas')
async def update_armas_anonimas(request:Request):
    data=await request.json()
    enabled=data.get('enabled') is True
    path=config.BASE/'models'/ 'experimental'/'armas.pt'
    if enabled:
        try:
            rows=json.loads((config.BASE/'models'/ 'experimental'/'manifest.json').read_text(encoding='utf8'))
            row,= [r for r in rows if r['archivo']=='armas.pt']
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            if digest!=row['sha256_local'] or digest!=row['sha256_publicado']:
                raise ValueError()
        except (OSError,ValueError,TypeError,StopIteration):
            raise HTTPException(409,'armas.pt no supera la validación de cuarentena')
        config.MODELO_ARMAS_PATH=str(path)
    else:
        config.MODELO_ARMAS_PATH=''
    config.PERMITIR_ARMAS_CLASE_ANONIMA=enabled
    detector_service.PERMITIR_ARMAS_CLASE_ANONIMA=enabled
    detector_service.MODELO_ARMAS_PATH=str(path) if enabled else ''
    for cam in list(manager.active.values()):
        cam.reset.set()
    return {'enabled':enabled}
