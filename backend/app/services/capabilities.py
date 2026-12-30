"""Live telemetry only. Never contributes to training, alerting or historical counts."""
import time
from ..core import config

UNAVAILABLE = "No disponible"
UNKNOWN = "Desconocido"
EXPERIMENT = "Experimental"
ZERO = "0 detecciones"
KEYS = ("personas", "motos", "casco", "placa", "arma_fuego", "cuchillo", "pose", "pelea", "cruce")


def wrist_candidate(result, box):
    """Unique tracked wrist inside a box, not evidence of possession."""
    if result.keypoints is None or result.boxes.id is None:
        return None
    x1, y1, x2, y2 = box
    matches = set()
    for tid, points in zip(result.boxes.id.tolist(), result.keypoints.data.tolist()):
        for point in points[9:11]:
            if (tid >= 0 and len(point) == 3 and point[2] >= .6
                    and x1 <= point[0] <= x2 and y1 <= point[1] <= y2):
                matches.add(int(tid))
    return f"P-{matches.pop()}" if len(matches) == 1 else None


def measure(detector, pose, scene, fusion_enabled):
    """Missing key means unsupported. None means supported but not measurable."""
    result = {}
    general = set(detector.clases_general.values())
    if getattr(detector, "model_armas", None) is not None and config.PERMITIR_ARMAS_CLASE_ANONIMA:
        result["arma_fuego"] = 0
    if "persona" in general:
        result["personas"] = scene.get("personas_detectadas")
    if pose:
        tracked = detector.tracked_pose
        if tracked is None:
            return result
        points = tracked.keypoints
        count = len(points) if points is not None else None
        result["pose"] = count
        if detector._detector_pelea_pose is not None:
            result["pelea"] = scene.get("peleas_activas") if count == 0 or detector._pose_observations else None
        if fusion_enabled and detector.model_armas is not None and detector.armas_validadas:
            result["cruce"] = len(detector.cruces_muneca) if count is not None else None
        return result
    if "moto" in general:
        result["motos"] = scene.get("motos_detectadas")
    helmets = set(detector.clases_casco.values()) if detector.model_casco is not None else set()
    if getattr(detector, "model_especial", None) is not None and isinstance(detector.clases_especial, dict) and "placa" in detector.clases_especial.values():
        result["placa"] = getattr(detector, "placas_roi", None)
    if helmets.intersection({"casco","sin_casco"}):
        result["casco"] = scene.get("con_casco") if not result.get("personas") or (
            scene.get("con_casco") or scene.get("sin_casco")) else None
    weapons = set(detector.clases_armas.values()) if detector.model_armas is not None else set()
    if "arma_blanca" in (general | weapons):
        result["cuchillo"] = sum(item["tipo"] == "arma_blanca" for item in detector.traza_armas)
    return result


def status(cam, pose):
    snapshot = getattr(cam, "capability_snapshot", None)
    if not snapshot or snapshot[1] != pose:
        states=dict.fromkeys(KEYS, UNAVAILABLE)
        if cam is not None and not cam.test:
            for key in (('personas','pose','pelea') if pose else ('personas','motos','cuchillo')):
                states[key]=UNKNOWN
        return states
    stamp, _, counts = snapshot
    fresh = (cam.status == "En vivo" and cam.ai_status == "Activa"
             and time.monotonic() - stamp <= 5)
    states = {}
    for key in KEYS:
        value = counts.get(key)
        if key not in counts:
            states[key] = UNAVAILABLE
        elif fresh and (getattr(cam,"specialists_enabled",False) or cam.experimental) and key in ("casco","placa","arma_fuego"):
            states[key] = ("Experimental · Clase 0 (sin etiqueta verificada)"
                           if key=="arma_fuego" and config.PERMITIR_ARMAS_CLASE_ANONIMA
                           else EXPERIMENT)
        elif not fresh or value is None:
            states[key] = UNKNOWN
        elif cam.experimental or key == "cruce":
            states[key] = EXPERIMENT
        else:
            states[key] = ZERO if not value else f"{value} " + ("detección" if value == 1 else "detecciones")
    return states


class DemoSession:
    """In-memory per-camera observations. Never write to events, labels or datasets."""
    def __init__(self):
        from collections import deque, Counter
        self.history = deque(maxlen=200)
        self.total = Counter()
        self.last = {}
        self.limits = {}
        self.versions = {}
        self.scene = {}
        self.stamp = 0

    def update(self, detector, captured, now):
        self.stamp = now
        self.limits = detector.experimental_limits.copy()
        self.versions = {k:v["modelo"]+" @ "+v["sha256"][:12] for k,v in detector.especialistas.items()}
        self.scene = {}
        if "casco" in self.versions:
            self.scene.update({"CON CASCO":0, "SIN CASCO":0})
        if "placas" in self.versions:
            self.scene["PLACA DETECTADA"] = 0
        self.last = {k:v for k,v in self.last.items() if now-v < 10}
        best = {}
        for model,label,track,confidence in detector.experiment_hits:
            if model in self.versions and label in self.scene:
                key = (model,label,track)
                best[key] = max(best.get(key,0),confidence)
        for key,score in best.items():
            model,label,track = key
            self.scene[label] += 1
            if key not in self.last:
                self.total[label] += 1
                self.history.appendleft(dict(origen="experimental",modelo=self.versions[model],
                    fecha=captured,etiqueta=label,id=track,confianza=score,perfil=self.limits))
            self.last[key] = now

    def view(self, cam):
        fresh = (time.monotonic()-self.stamp < 5 and cam.ai_status=="Activa"
                 and cam.status=="En vivo" and not cam.options["pose"])
        return dict(id=cam.id,name=cam.name,origen="experimental",
                    versiones=self.versions if fresh else {},scene=self.scene if fresh else {},
                    total=dict(self.total),limites=self.limits if fresh else {})
