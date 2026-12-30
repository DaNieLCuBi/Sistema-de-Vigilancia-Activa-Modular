# config.py

import os
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
env_file = BASE / '.env'
if env_file.is_file():
    for line in env_file.read_text(encoding='utf-8-sig').splitlines():
        key, sep, value = line.strip().partition('=')
        if sep and key.strip().isidentifier():
            value = value.strip()
            if len(value)>1 and value[0] in ('"', "'") and value[-1]==value[0]:
                value=value[1:-1]
            if key.strip() in ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID','GEMINI_API_KEY') and os.getenv('PMV_ISOLATED_TEST')!='1':
                os.environ[key.strip()]=value
            else:
                os.environ.setdefault(key.strip(),value)

# Credencial de la API de Google Gemini
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# Rutas de los modelos (Doble Modelo)
FRAME_SKIP=max(0,int(os.getenv('FRAME_SKIP','0')))
VIDEO_WIDTH=960 if os.getenv('VIDEO_WIDTH')=='960' else 640
MODELO_GENERAL_PATH = os.getenv("MODELO_GENERAL_PATH","yolo11n.pt")   # Sustituir por el checkpoint actualizado de tránsito/seguridad
MODELO_ESPECIAL_PATH = os.getenv("MODELO_ESPECIAL_PATH", "").strip()
MODELO_CASCO_PATH = os.getenv("MODELO_CASCO_PATH", "").strip()
MODELO_ARMAS_PATH = os.getenv("MODELO_ARMAS_PATH", "").strip()
PERMITIR_ARMAS_EN_POSE = os.getenv("PERMITIR_ARMAS_EN_POSE", "false").strip().lower() in {"1", "true", "on"}
PERMITIR_ARMAS_CLASE_ANONIMA = os.getenv("PERMITIR_ARMAS_CLASE_ANONIMA", "false").strip().lower() in {"1", "true", "on", "yes"}
USAR_YOLO_WORLD_RESPALDO = (
    os.getenv("USAR_YOLO_WORLD_RESPALDO", "false").strip().lower()
    in {"1", "true", "yes", "on"}
)
MODELO_YOLO_WORLD_PATH = os.getenv(
    "MODELO_YOLO_WORLD_PATH", "yolov8s-worldv2.pt"
).strip()
MODELO_POSE_PATH = (
    os.getenv("MODELO_POSE_PATH", "yolo11n-pose.pt").strip()
    or "yolo11n-pose.pt"
)
MODELO_VIOLENCIA_PATH = os.getenv("MODELO_VIOLENCIA_PATH", "").strip()
PELEA_VIOLENCIA_CONF_MIN = 0.35
YOLO_WORLD_VIOLENCIA_TERMINOS = (
    "person fighting",
    "fighting",
    "punching",
    "kicking",
    "physical altercation",
)
MODO_POSE_ACTIVO = False
POSE_ENABLED = True
DETECTAR_PELEA = True
INFERENCE_DEVICE = os.getenv("INFERENCE_DEVICE","auto")  # "auto", "cpu", "0", "1", etc.
N_CONFIRMAR = 8  # Frames de inferencia consecutivos para confirmar "sin casco".
DIFUMINAR_CABEZA = False
PRIVACIDAD_PIXEL_BLOCKS = 12

# Umbrales de casco independientes del nivel general de confianza.
UMBRAL_SIN_CASCO = 0.55
UMBRAL_CASCO_FIABLE = 0.55
UMBRAL_CASCO_WORLD = 0.35

# Colores BGR para no confundir casco con los estados de persona/motocicleta.
COLOR_CASCO_BGR = (255, 80, 0)
COLOR_SIN_CASCO_BGR = (220, 0, 220)
COLOR_CASCO_PENDIENTE_BGR = (0, 115, 180)
COLOR_MOTO_BGR = (180, 40, 0)
COLOR_ARMAS_BGR = (0, 0, 255)

# Pose y análisis temporal. El peso YOLO Pose se carga solo si existe localmente.
POSE_FRAME_INTERVAL = 2
POSE_WINDOW_FRAMES = 12
POSE_ACTION_MIN_HITS = 3
POSE_KEYPOINT_CONFIDENCE = 0.35
PELEA_DISTANCIA_MAX_REL = 0.45
PELEA_VELOCIDAD_MIN = 0.08
PELEA_MIN_FRAMES_CONSECUTIVOS = 2
PELEA_COOLDOWN_SEG = 20.0
PELEA_CAMBIO_POSTURA_MIN_GRADOS = 30.0
POSE_ARM_RAISED_MARGIN = 0.04
POSE_FALL_BOX_ASPECT = 1.8
POSE_FALL_MIN_HITS = 3
COLOR_POSE_BGR = (0, 255, 0)
COLOR_PELEA_BGR = (0, 80, 255)
COLOR_PERSONA_POSE_BGR = (255, 255, 0)
COLOR_PELEA_INDICIO_BGR = (0, 165, 255)

# Polígonos ROI en coordenadas normalizadas [0, 1]; vacío = todo el fotograma.
# Ejemplo: [{"name": "cruce", "points": [(0.1, 0.2), (0.9, 0.2), (0.9, 0.9), (0.1, 0.9)]}]
ROI_ZONES = []
MOTO_ASSOC_DISTANCE_NORMALIZED = 1.6

# Umbrales de confianza
UMBRAL_GENERAL = 0.45   # Confianza mínima para detectar motos y personas
UMBRAL_ESPECIAL = 0.35  # Confianza mínima para cascos, sin casco y placas
UMBRAL_ARMAS = 0.65
UMBRAL_ARMA = UMBRAL_ARMAS
# YOLO-World puntúa las armas de forma distinta a un checkpoint entrenado.
UMBRAL_ARMAS_WORLD_INFERENCIA = 0.01
UMBRAL_ARMAS_WORLD_FUEGO = 0.07
UMBRAL_ARMAS_WORLD_BLANCA = 0.02
UMBRAL_ARMAS_WORLD_GENERICA = 0.07
UMBRAL_MOVIMIENTO_SOSPECHOSO = 0.75
FRAMES_CONFIRMACION_EVENTO = 3
FRAMES_CONFIRMACION_MOVIMIENTO = 3

# Conservador exige más confianza y persistencia sin elevar el umbral crítico de armas.
NIVELES_CONFIANZA = {
    1: {
        "nombre": "Conservador", "n_confirmar": 12,
        "factor": 1.25,
        "factor_arma": 1.0,
        "frames_evento": 5,
        "frames_movimiento": 5,
    },
    2: {
        "nombre": "Balanceado", "n_confirmar": 8,
        "factor": 1.0,
        "factor_arma": 1.0,
        "frames_evento": FRAMES_CONFIRMACION_EVENTO,
        "frames_movimiento": FRAMES_CONFIRMACION_MOVIMIENTO,
    },
    3: {
        "nombre": "Cobertura alta / Auditoría", "n_confirmar": 4,
        "factor": 0.6,
        "factor_arma": 1.0,
        "frames_evento": 1,
        "frames_movimiento": 1,
    },
}
NIVEL_CONFIANZA_DEFAULT = 2

UMBRAL_LUMINANCIA_NOCTURNA_AUTO = 65.0
HISTERESIS_LUMINANCIA_NOCTURNA_AUTO = 5.0
INTERVALO_FRAMES_LUMINANCIA_AUTO = 10

# Alias exactos normalizados para los nombres de clase de data.yaml/model.names.
# model.names es la fuente autoritativa en ejecución; no se asumen IDs fijos.
ALIAS_CLASES_MODELO = {
    "auto": ("car", "auto", "automovil"),
    "persona": ("person", "persona", "pedestrian", "human"),
    "policia": ("police", "policia", "police officer", "policeman", "policewoman"),
    "moto": ("motorcycle", "motorbike", "moto"),
    "arma": (
        "weapon",
        "arma",
    ),
    "arma_fuego": (
        "firearm", "arma_fuego",
        "gun",
        "pistol",
        "handgun",
        "revolver",
        "rifle",
        "shotgun",
        "pistola",
        "arma de fuego",
    ),
    "arma_blanca": (
        "knife",
        "machete",
        "blade",
        "sword",
        "cuchillo",
        "arma blanca",
    ),
    "movimiento_sospechoso": (
        "suspicious movement",
        "suspicious motion",
        "movimiento sospechoso",
        "movimiento_sospechoso",
        "suspicious_movement",
        "mov sospechoso",
    ),
    "casco": (
        "helmet",
        "motorcycle helmet",
        "casco",
        "with helmet",
        "con casco",
    ),
    "sin_casco": (
        "no helmet", "nohelmet",
        "no-helmet",
        "without helmet",
        "person without helmet",
        "sin casco",
        "sin-helmet",
    ),
    "cabeza": ("head",),
    "placa": ("licenseplate", "licence plate", "numberplate", "number plate", "license plate", "placa", "matricula"),
}

YOLO_WORLD_CLASES_CASCO = (
    "helmet",
    "motorcycle helmet",
    "person without helmet",
    "head",
)
YOLO_WORLD_CLASES_ARMAS_FUEGO = (
    "gun",
    "pistol",
    "handgun",
    "revolver",
    "rifle",
)
YOLO_WORLD_CLASES_ARMAS_BLANCAS = (
    "knife",
    "machete",
)
YOLO_WORLD_CLASES_ARMA_GENERICAS = ("weapon",)
YOLO_WORLD_IMGSZ = 832

COOLDOWN_MOVIMIENTO_SOSPECHOSO_SEGUNDOS = 20.0
COOLDOWN_ARMA_SEGUNDOS = 10.0
PRIORIDAD_ARMA = 100
PRIORIDAD_PELEA = 90
PRIORIDAD_MOVIMIENTO_SOSPECHOSO = 70
PRIORIDAD_TRANSITO = 50
PRIORIDAD_PERSONA = 40

# IDs de clases COCO (yolo11s.pt)
COCO_PERSON = 0
COCO_MOTORCYCLE = 3

# IDs de clases verificadas en tu best.pt
CLASS_HELMET = 0
CLASS_NO_HELMET = 1
CLASS_NUMBERPLATE = 2

# Reglas de fiscalización vial
MAX_PASAJEROS_MOTO = 2  # Piloto + 1 acompañante permitido
# --- CONFIGURACIÓN DE NODO EN CALLE / PILOTO ---
NODO_ID = "SEM-LIMA-001"
NODO_UBICACION = "Intersección Piloto - Lima, Perú"
NODO_COORDENADAS = "-12.046374, -77.042793"

# Fuente de video inicial:
# 0 = Webcam local | "video_prueba.mp4" = Video grabado | "rtsp://usuario:clave@IP:554/stream" = Cámara IP
FUENTE_VIDEO_DEFAULT = 0

# Límites de colas, timeouts de red y recuperación de streams.
AI_QUEUE_MAXSIZE = 64
TELEGRAM_QUEUE_MAXSIZE = 64
GEMINI_TIMEOUT_MS = 20000
TELEGRAM_CONNECT_TIMEOUT_SECONDS = 3.0
TELEGRAM_READ_TIMEOUT_SECONDS = 10.0
RTSP_OPEN_TIMEOUT_MS = 10000
RTSP_READ_TIMEOUT_MS = 5000
RECONNECT_INITIAL_SECONDS = 1.0
RECONNECT_MAX_SECONDS = 30.0

from pathlib import Path
from contextvars import ContextVar
BASE = Path(__file__).resolve().parents[2]
for key, value in list(globals().items()):
    if key.startswith("MODELO_") and key.endswith("_PATH") and value and not Path(value).is_absolute():
        globals()[key] = str(BASE / "models" / value)
# Pin local weights before Ultralytics can deserialize them. No automatic download.
def checkpoint_info(name, path):
    import hashlib
    try:
        root = BASE / 'models' / 'experimental'
        file = Path(path)
        key = name.upper()
        origin = os.getenv('LAB_ORIGEN_' + key, '').strip()
        license_id = os.getenv('LAB_LICENCIA_' + key, '').strip()
        if (not origin or not license_id or file.is_symlink() or not file.is_file()
                or file.resolve() != root / (name + '.pt')):
            return None
        with file.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != os.getenv('LAB_SHA256_' + key, '').strip().lower():
            return None
        return dict(modelo=file.name, sha256=digest, origen=origin, licencia=license_id)
    except (OSError, RuntimeError, ValueError):
        return None


def demo_weight(name, path):
    import json
    try:
        info = checkpoint_info(name, path)
        if not info or name not in ("casco", "placas"):
            return False
        rows = json.loads((BASE/"models/experimental/manifest.json").read_text(encoding="utf8"))
        row, = [r for r in rows if r["archivo"] == info["modelo"]]
        return (row["estado"] == "EXPERIMENTAL / SOLO DEMO / NO_PROMOVER"
                and row["sha256_publicado"] == row["sha256_local"] == info["sha256"]
                and row["url"] == info["origen"] and row["licencia"] == info["licencia"])
    except (OSError, ValueError, TypeError, KeyError):
        return False


MODELO_ARMAS_PATH = ""  # Class 0 quarantined. Never substitute COCO knife.
for key, name in [('MODELO_CASCO_PATH','casco'), ('MODELO_ESPECIAL_PATH','placas')]:
    if not demo_weight(name, globals()[key]):
        globals()[key] = ''
        print(f'[S1] {name}: No disponible (archivo, SHA-256 o procedencia sin verificar)')
zones = ContextVar("zones", default=ROI_ZONES)

import tempfile
import threading
import re

credential_lock = threading.RLock()
credential_fields = ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID','GEMINI_API_KEY')

def credentials():
    with credential_lock:
        return {k:globals()[k] for k in credential_fields}

def masked_credentials():
    return {k: {'configured':bool(v),'masked':'••••'+v[-4:] if len(v)>8 else ('••••' if v else '')}
            for k,v in credentials().items()}

def save_credentials(changes):
    patterns={'TELEGRAM_BOT_TOKEN':r'[0-9]{5,20}:[A-Za-z0-9_-]{20,128}',
              'TELEGRAM_CHAT_ID':r'-?[0-9]{1,20}|@[a-zA-Z0-9_]{5,32}',
              'GEMINI_API_KEY':r'[A-Za-z0-9_.-]{20,256}'}
    if not isinstance(changes,dict) or not changes:
        raise ValueError()
    for k,v in changes.items():
        if k not in patterns or not isinstance(v,str) or not re.fullmatch(patterns[k],v):
            raise ValueError()
    with credential_lock:
        old=env_file.read_text(encoding='utf-8-sig').splitlines() if env_file.exists() else []
        lines=[line for line in old if line.partition('=')[0].strip() not in changes]
        lines.extend(f'{k}={v}' for k,v in changes.items())
        fd,tmp=tempfile.mkstemp(dir=env_file.parent,prefix='.env.')
        try:
            with os.fdopen(fd,'w',encoding='utf8') as out:
                out.write('\n'.join(lines)+'\n')
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp,env_file)
        finally:
            Path(tmp).unlink(missing_ok=True)
        for k,v in changes.items():
            globals()[k]=v
            os.environ[k]=v
        return masked_credentials()


def perfil_operativo(nivel):
    p = NIVELES_CONFIANZA[nivel]
    return dict(p, general=round(UMBRAL_GENERAL*p["factor"],3),
                movimiento=round(UMBRAL_MOVIMIENTO_SOSPECHOSO*p["factor"],3),
                arma=UMBRAL_ARMAS, espera_arma=COOLDOWN_ARMA_SEGUNDOS,
                espera_movimiento=COOLDOWN_MOVIMIENTO_SOSPECHOSO_SEGUNDOS,
                espera_pelea=PELEA_COOLDOWN_SEG)

