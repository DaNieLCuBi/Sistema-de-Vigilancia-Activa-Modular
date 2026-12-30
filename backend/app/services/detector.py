# detector.py
from collections import defaultdict, deque
import os
import queue
import re
import threading
import time
import unicodedata
import cv2
import numpy as np
import torch
from ultralytics import YOLO, YOLOWorld
from ..core.config import BASE
from ..core.config import (
    MODELO_GENERAL_PATH,
    MODELO_ESPECIAL_PATH,
    MODELO_CASCO_PATH,
    MODELO_ARMAS_PATH,
    PERMITIR_ARMAS_EN_POSE,
    PERMITIR_ARMAS_CLASE_ANONIMA,
    USAR_YOLO_WORLD_RESPALDO,
    MODELO_YOLO_WORLD_PATH,
    MODELO_POSE_PATH,
    MODELO_VIOLENCIA_PATH,
    MODO_POSE_ACTIVO,
    DETECTAR_PELEA,
    INFERENCE_DEVICE,
    POSE_FRAME_INTERVAL,
    POSE_WINDOW_FRAMES,
    POSE_ACTION_MIN_HITS,
    POSE_KEYPOINT_CONFIDENCE,
    PELEA_DISTANCIA_MAX_REL,
    PELEA_VELOCIDAD_MIN,
    PELEA_MIN_FRAMES_CONSECUTIVOS,
    PELEA_COOLDOWN_SEG,
    PELEA_VIOLENCIA_CONF_MIN,
    PELEA_CAMBIO_POSTURA_MIN_GRADOS,
    POSE_ARM_RAISED_MARGIN,
    POSE_FALL_BOX_ASPECT,
    POSE_FALL_MIN_HITS,
    N_CONFIRMAR,
    DIFUMINAR_CABEZA,
    PRIVACIDAD_PIXEL_BLOCKS,
    UMBRAL_SIN_CASCO,
    UMBRAL_CASCO_FIABLE,
    UMBRAL_CASCO_WORLD,
    COLOR_CASCO_BGR,
    COLOR_SIN_CASCO_BGR,
    COLOR_CASCO_PENDIENTE_BGR,
    COLOR_MOTO_BGR,
    COLOR_ARMAS_BGR,
    COLOR_POSE_BGR,
    COLOR_PELEA_BGR,
    COLOR_PERSONA_POSE_BGR,
    COLOR_PELEA_INDICIO_BGR,
    zones,
    MOTO_ASSOC_DISTANCE_NORMALIZED,
    UMBRAL_GENERAL,
    UMBRAL_ESPECIAL,
    UMBRAL_ARMAS,
    UMBRAL_ARMAS_WORLD_INFERENCIA,
    UMBRAL_ARMAS_WORLD_FUEGO,
    UMBRAL_ARMAS_WORLD_BLANCA,
    UMBRAL_ARMAS_WORLD_GENERICA,
    UMBRAL_MOVIMIENTO_SOSPECHOSO,
    NIVELES_CONFIANZA,
    NIVEL_CONFIANZA_DEFAULT,
    ALIAS_CLASES_MODELO,
    COOLDOWN_MOVIMIENTO_SOSPECHOSO_SEGUNDOS,
    COOLDOWN_ARMA_SEGUNDOS,
    PRIORIDAD_ARMA,
    PRIORIDAD_PELEA,
    PRIORIDAD_MOVIMIENTO_SOSPECHOSO,
    PRIORIDAD_TRANSITO,
    PRIORIDAD_PERSONA,
    MAX_PASAJEROS_MOTO,
    YOLO_WORLD_CLASES_CASCO,
    YOLO_WORLD_CLASES_ARMAS_FUEGO,
    YOLO_WORLD_CLASES_ARMAS_BLANCAS,
    YOLO_WORLD_CLASES_ARMA_GENERICAS,
    YOLO_WORLD_IMGSZ,
    YOLO_WORLD_VIOLENCIA_TERMINOS,
)
from .pelea_pose import DetectorPeleaPose, dibujar_esqueleto_y_pelea


class EvaluadorPelea:
  """Evalúa proximidad y movimiento de pose sin depender de las reglas viales."""

  PUNTOS_BRAZOS = (5, 6, 7, 8, 9, 10)
  PUNTOS_MOVIMIENTO = (7, 8, 9, 10)
  PUNTOS_HOMBROS_CADERAS = (5, 6, 11, 12)

  def __init__(
      self,
      distancia_max_rel=PELEA_DISTANCIA_MAX_REL,
      velocidad_min=PELEA_VELOCIDAD_MIN,
      min_frames=PELEA_MIN_FRAMES_CONSECUTIVOS,
      cooldown_seg=PELEA_COOLDOWN_SEG,
      window_frames=POSE_WINDOW_FRAMES,
      action_min_hits=POSE_ACTION_MIN_HITS,
      keypoint_confidence=POSE_KEYPOINT_CONFIDENCE,
      cambio_postura_min_grados=PELEA_CAMBIO_POSTURA_MIN_GRADOS,
  ):
    self.distancia_max_rel = max(0.0, float(distancia_max_rel))
    self.velocidad_min = max(0.0, float(velocidad_min))
    self.min_frames = max(1, int(min_frames))
    self.cooldown_seg = max(0.0, float(cooldown_seg))
    self.window_frames = max(1, int(window_frames))
    self.action_min_hits = max(1, int(action_min_hits))
    self.keypoint_confidence = float(keypoint_confidence)
    self.cambio_postura_min_grados = float(cambio_postura_min_grados)
    self._historial = defaultdict(
        lambda: deque(maxlen=self.window_frames)
    )
    self._anterior = {}
    self._velocidades = defaultdict(dict)
    self._persistencia = defaultdict(int)
    self._cooldowns = {}

  @staticmethod
  def distancia_normalizada(caja_a, caja_b):
    """Distancia entre centros dividida por la altura media de ambas cajas."""
    ax1, ay1, ax2, ay2 = map(float, caja_a)
    bx1, by1, bx2, by2 = map(float, caja_b)
    altura_media = ((ay2 - ay1) + (by2 - by1)) / 2.0
    if altura_media <= 0:
      return float("inf")
    centro_a = ((ax1 + ax2) / 2.0, (ay1 + ay2) / 2.0)
    centro_b = ((bx1 + bx2) / 2.0, (by1 + by2) / 2.0)
    return float(np.hypot(
        centro_a[0] - centro_b[0], centro_a[1] - centro_b[1]
    ) / altura_media)

  def personas_cercanas(self, caja_a, caja_b):
    distancia = self.distancia_normalizada(caja_a, caja_b)
    return (
        distancia <= self.distancia_max_rel
        or DetectorVial._iou(caja_a, caja_b) >= 0.1
    )

  def _normalizar_observacion(self, track_id, observacion, frame_shape):
    if track_id == -1:
      return None
    caja = observacion.get("box")
    puntos = np.asarray(observacion.get("keypoints", ()), dtype=np.float32)
    confianzas = np.asarray(observacion.get("conf", ()), dtype=np.float32)
    if puntos.ndim != 2 or puntos.shape[1] < 2:
      return None
    if confianzas.ndim != 1 or len(confianzas) != len(puntos):
      return None
    if any(indice >= len(puntos) for indice in self.PUNTOS_HOMBROS_CADERAS):
      return None
    if caja is None or len(caja) != 4:
      return None

    alto_frame, ancho_frame = frame_shape[:2]
    x1, y1, x2, y2 = map(float, caja)
    ancho, alto = x2 - x1, y2 - y1
    if (
        x1 <= 1
        or y1 <= 1
        or x2 >= ancho_frame - 1
        or y2 >= alto_frame - 1
        or ancho < max(28.0, ancho_frame * 0.035)
        or alto < max(48.0, alto_frame * 0.08)
    ):
      return None

    confianza_valida = confianzas >= self.keypoint_confidence
    if (
        not confianza_valida[5]
        or not confianza_valida[6]
        or sum(bool(confianza_valida[i]) for i in self.PUNTOS_BRAZOS) < 4
    ):
      return None

    centro_x = (x1 + x2) / 2.0
    puntos_normalizados = {}
    for indice in self.PUNTOS_MOVIMIENTO:
      if confianza_valida[indice]:
        puntos_normalizados[indice] = (
            float((puntos[indice][0] - centro_x) / alto),
            float((puntos[indice][1] - y1) / alto),
        )

    angulo_torso = None
    if all(confianza_valida[i] for i in self.PUNTOS_HOMBROS_CADERAS):
      hombros = (puntos[5, :2] + puntos[6, :2]) / 2.0
      caderas = (puntos[11, :2] + puntos[12, :2]) / 2.0
      vector = caderas - hombros
      angulo_torso = float(np.degrees(np.arctan2(vector[0], vector[1])))

    return {
        "box": [x1, y1, x2, y2],
        "points": puntos_normalizados,
        "angle": angulo_torso,
    }

  def _registrar_movimiento(self, track_id, observacion):
    anterior = self._anterior.get(track_id)
    movimiento = False
    inversion = False
    cambio_postura = False
    velocidades_actuales = {}
    if anterior is not None:
      for indice, punto in observacion["points"].items():
        punto_anterior = anterior["points"].get(indice)
        if punto_anterior is None:
          continue
        velocidad = (
            punto[0] - punto_anterior[0],
            punto[1] - punto_anterior[1],
        )
        magnitud = float(np.hypot(*velocidad))
        velocidades_actuales[indice] = velocidad
        if magnitud >= self.velocidad_min:
          movimiento = True
          velocidad_anterior = self._velocidades[track_id].get(indice)
          if velocidad_anterior is not None:
            magnitud_anterior = float(np.hypot(*velocidad_anterior))
            producto = (
                velocidad[0] * velocidad_anterior[0]
                + velocidad[1] * velocidad_anterior[1]
            )
            if (
                magnitud_anterior >= self.velocidad_min * 0.5
                and producto < -0.25 * magnitud * magnitud_anterior
            ):
              inversion = True
      if (
          observacion["angle"] is not None
          and anterior["angle"] is not None
      ):
        diferencia = abs(
            (observacion["angle"] - anterior["angle"] + 180.0) % 360.0
            - 180.0
        )
        cambio_postura = diferencia >= self.cambio_postura_min_grados

    self._velocidades[track_id] = velocidades_actuales
    self._anterior[track_id] = observacion
    self._historial[track_id].append({
        "movimiento": movimiento,
        "inversion": inversion,
        "postura": cambio_postura,
    })

  def evaluar(self, observaciones, frame_shape, ahora=None):
    ahora = time.monotonic() if ahora is None else float(ahora)
    validas = {}
    for track_id, observacion in observaciones.items():
      normalizada = self._normalizar_observacion(
          int(track_id), observacion, frame_shape
      )
      if normalizada is not None:
        validas[int(track_id)] = normalizada

    activos = set(validas)
    for track_id in list(self._historial):
      if track_id not in activos:
        self._historial.pop(track_id, None)
        self._anterior.pop(track_id, None)
        self._velocidades.pop(track_id, None)
    for track_id, observacion in validas.items():
      self._registrar_movimiento(track_id, observacion)
    for par, ultima in list(self._cooldowns.items()):
      if ahora - ultima >= self.cooldown_seg:
        self._cooldowns.pop(par, None)

    candidatos = set()
    ids = sorted(validas)
    for indice, id_a in enumerate(ids):
      for id_b in ids[indice + 1:]:
        caja_a = validas[id_a]["box"]
        caja_b = validas[id_b]["box"]
        if not self.personas_cercanas(caja_a, caja_b):
          continue
        candidatos.add((id_a, id_b))

    eventos = []
    for par in set(self._persistencia) | candidatos:
      if par not in candidatos:
        self._persistencia.pop(par, None)
        continue
      hits_movimiento = sum(
          sum(1 for muestra in self._historial[track_id] if muestra["movimiento"])
          for track_id in par
      )
      hits_inversion = sum(
          sum(1 for muestra in self._historial[track_id] if muestra["inversion"])
          for track_id in par
      )
      hits_postura = sum(
          sum(1 for muestra in self._historial[track_id] if muestra["postura"])
          for track_id in par
      )
      conducta_repetitiva = (
          hits_movimiento >= self.action_min_hits and hits_inversion >= 1
      ) or hits_postura >= self.action_min_hits
      if not conducta_repetitiva:
        self._persistencia[par] = 0
        continue

      self._persistencia[par] += 1
      if self._persistencia[par] < self.min_frames:
        continue
      if ahora - self._cooldowns.get(par, float("-inf")) < self.cooldown_seg:
        continue

      self._cooldowns[par] = ahora
      cajas = [validas[track_id]["box"] for track_id in par]
      coordenadas = [
          min(caja[0] for caja in cajas),
          min(caja[1] for caja in cajas),
          max(caja[2] for caja in cajas),
          max(caja[3] for caja in cajas),
      ]
      eventos.append({
          "ids_involucrados": [f"P-{track_id}" for track_id in par],
          "persistencia_frames": self._persistencia[par],
          "persistencia_requerida": self.min_frames,
          "pose_action_hits": hits_movimiento + hits_postura,
          "motion_reversals": hits_inversion,
          "distancia_normalizada": self.distancia_normalizada(*cajas),
          "confianza": min(
              0.99,
              0.65
              + 0.1 * min(1.0, hits_movimiento / (2 * self.action_min_hits))
              + 0.1 * min(1.0, hits_inversion / 2.0)
              + 0.1 * min(
                  1.0, self._persistencia[par] / (2 * self.min_frames)
              ),
          ),
          "coordenadas": [round(float(valor), 2) for valor in coordenadas],
      })
    return eventos


class DetectorVial:

  def set_modo_pose(self, activo: bool):
    if not isinstance(activo, bool):
      raise TypeError("'activo' debe ser bool.")
    with self._lock_modo_pose:
      if self._modo_pose_activo != activo:
        self._modo_pose_activo = activo
        self._pose_generacion += 1
        self._pose_reset_pendiente = True
    return activo

  def get_modo_pose(self):
    with self._lock_modo_pose:
      return self._modo_pose_activo

  def _estado_modo_pose(self):
    with self._lock_modo_pose:
      return self._modo_pose_activo, self._pose_generacion

  def obtener_estado_modelo_violencia(self):
    if not self.get_modo_pose():
      return "Inactivo"
    if not DETECTAR_PELEA:
      return "Desactivado en config.py"
    with self._lock_violencia_estado:
      return self._violencia_estado

  def _establecer_estado_modelo_violencia(self, estado):
    with self._lock_violencia_estado:
      self._violencia_estado = str(estado)

  @staticmethod
  def _es_nombre_clase_violenta(nombre):
    normalizado = str(nombre).lower().replace("_", " ").replace("-", " ")
    if any(
        negacion in normalizado
        for negacion in (
            "non violence", "nonviolent", "nonviolence",
            "non violent", "no violence", "no fight", "no fighting",
            "not violent", "not fighting",
        )
    ):
      return False
    return any(
        termino in normalizado
        for termino in (
            "violence", "violent", "fight", "punch", "kick",
            "attack", "wrestl", "altercation",
        )
    )

  def obtener_peleas_confirmadas(self):
    with self._lock_conteos_violencia:
      return self._peleas_confirmadas_acumuladas

  def reiniciar_peleas_confirmadas(self):
    with self._lock_conteos_violencia:
      self._peleas_confirmadas_acumuladas = 0

  def _cargar_modelo_pose(self):
    modelos = [MODELO_POSE_PATH]
    if MODELO_POSE_PATH == "yolo11n-pose.pt":
      modelos.append("yolov8n-pose.pt")
    for ruta_modelo in modelos:
      try:
        print(f"[POSE] Cargando modelo '{ruta_modelo}' en segundo plano.")
        return YOLO(ruta_modelo)
      except Exception as error:
        print(
            f"[POSE] No se pudo cargar '{ruta_modelo}' "
            f"({type(error).__name__}): {error}"
        )
    print("[POSE] No hay un modelo de pose disponible; el modo queda sin inferencia.")
    return None

  def _cargar_modelo_violencia(self):
    if MODELO_VIOLENCIA_PATH:
      try:
        modelo = YOLO(MODELO_VIOLENCIA_PATH)
        nombres = modelo.names
        etiquetas = nombres.values() if isinstance(nombres, dict) else nombres
        if not any(self._es_nombre_clase_violenta(nombre) for nombre in etiquetas):
          raise ValueError(
              "El checkpoint no declara clases violence/fight/punch/kick."
          )
        self._modelo_violencia_es_world = False
        self._establecer_estado_modelo_violencia(
            f"Checkpoint Ultralytics: {MODELO_VIOLENCIA_PATH}"
        )
        print(f"[VIOLENCIA] Checkpoint cargado: {MODELO_VIOLENCIA_PATH}")
        return modelo
      except Exception as error:
        print(
            f"[VIOLENCIA] No se pudo cargar '{MODELO_VIOLENCIA_PATH}' "
            f"({type(error).__name__}): {error}."
        )

    if not USAR_YOLO_WORLD_RESPALDO:
      self._establecer_estado_modelo_violencia("Sin respaldo World. Solo movimiento de pose.")
      return None
    try:
      modelo = YOLOWorld(MODELO_YOLO_WORLD_PATH)
      modelo.set_classes(list(YOLO_WORLD_VIOLENCIA_TERMINOS))
      self._modelo_violencia_es_world = True
      self._establecer_estado_modelo_violencia(
          f"YOLO-World: {MODELO_YOLO_WORLD_PATH}"
      )
      print(
          f"[VIOLENCIA] Respaldo YOLO-World: {MODELO_YOLO_WORLD_PATH} | "
          f"clases: {', '.join(YOLO_WORLD_VIOLENCIA_TERMINOS)}"
      )
      return modelo
    except Exception as error:
      self._establecer_estado_modelo_violencia(
          "Solo respaldo cinemático (sin modelo de violencia disponible)"
      )
      print(
          f"[VIOLENCIA] YOLO-World no disponible "
          f"({type(error).__name__}): {error}; se usará análisis cinemático."
      )
      return None

  def _inferir_confianza_violencia(self, frame):
    resultado = self.model_violencia.predict(
        frame,
        conf=PELEA_VIOLENCIA_CONF_MIN,
        imgsz=640,
        device=self.device, quantize=16 if self.device != "cpu" else 32,
        verbose=False,
    )[0]
    nombres = self.model_violencia.names

    def es_clase_violenta(class_id):
      if isinstance(nombres, dict):
        nombre = nombres.get(int(class_id), "")
      else:
        nombre = nombres[int(class_id)] if int(class_id) < len(nombres) else ""
      return self._es_nombre_clase_violenta(nombre)

    puntuacion = 0.0
    if resultado.boxes is not None:
      ids_clase = resultado.boxes.cls.cpu().numpy()
      confianzas = resultado.boxes.conf.cpu().numpy()
      for class_id, confianza in zip(ids_clase, confianzas):
        if es_clase_violenta(class_id):
          puntuacion = max(puntuacion, float(confianza))
    if resultado.probs is not None:
      probabilidades = resultado.probs.data.cpu().numpy()
      for class_id, confianza in enumerate(probabilidades):
        if es_clase_violenta(class_id):
          puntuacion = max(puntuacion, float(confianza))
    return min(1.0, puntuacion)

  def __init__(self, device=None, pose=None, experimental=False):
    requested_device = str(device or INFERENCE_DEVICE).replace("cuda:0","0").strip().lower()
    if requested_device == "auto":
      self.device = 0 if torch.cuda.is_available() else "cpu"
    elif requested_device == "cpu":
      self.device = "cpu"
    elif requested_device.isdigit() and torch.cuda.is_available():
      self.device = int(requested_device)
    else:
      print(
          f"[AVISO MOTOR IA] Dispositivo '{INFERENCE_DEVICE}' no disponible; "
          "se usará CPU."
      )
      self.device = "cpu"
    print(f"[MOTOR IA] Dispositivo: {self.device} | CUDA activo: {torch.cuda.is_available()}")

    self._lock_nivel_confianza = threading.Lock()
    self.nivel_confianza = NIVEL_CONFIANZA_DEFAULT
    self.n_confirmar = N_CONFIRMAR
    from .shared_model import SharedModel
    load = YOLO if device is None else lambda path: SharedModel(path,self.device)
    self.pose_only = pose is True
    principal = MODELO_POSE_PATH if self.pose_only else MODELO_GENERAL_PATH
    self.model_general = load(principal)
    self.modelo_inferencia = os.path.basename(principal)
    print(f"[VIGIA] modo={'pose' if self.pose_only else 'transito'} | activo={principal} | "
          f"World habilitado={USAR_YOLO_WORLD_RESPALDO}")
    from .pelea_pose import PoseDisplay
    self.pose_display = PoseDisplay()
    self.especialistas = {}
    self.armas_validadas = False
    def optional(name, path, required):
      anonymous_arm = name == "armas" and PERMITIR_ARMAS_CLASE_ANONIMA
      if (pose and not anonymous_arm) or not experimental or not path or not os.path.isfile(path):
        return None
      from ..core.config import checkpoint_info
      info = checkpoint_info(name, path)
      if name == "armas" and PERMITIR_ARMAS_CLASE_ANONIMA:
        try:
          import json
          from ..core.config import BASE
          rows = json.loads((BASE/"models/experimental/manifest.json").read_text(encoding="utf8"))
          row, = [r for r in rows if r["archivo"] == "armas.pt"]
          import hashlib
          digest = hashlib.sha256(open(path,"rb").read()).hexdigest()
          if digest != row["sha256_local"] or digest != row["sha256_publicado"]:
            info = None
          else:
            info = {"modelo":"armas.pt","sha256":digest}
        except Exception:
          info = None
      if not info:
        return None
      try:
        candidate = YOLO(path) if device is None else SharedModel(path,self.device,info["sha256"])
        mapping = self._mapear_clases(candidate.names)
        print(f"[S1] {name} names={candidate.names} mapeo={mapping}")
        if name == "armas" and PERMITIR_ARMAS_CLASE_ANONIMA:
          if set(candidate.names.values()) != {"0"}:
            raise ValueError("Clase anónima armas no verificable")
        elif not required.intersection(mapping.values()):
          raise ValueError("Clases incompatibles")
        model = candidate if device is None else candidate.shared.model
        if model.task != 'detect':
          raise ValueError("Tarea incompatible")
        candidate.predict(np.zeros((320,320,3),np.uint8), device=self.device,
                          quantize=16 if self.device != "cpu" else 32, verbose=False)
        self.especialistas[name] = info
        print(f"[S1] Experimental {name} SHA256={info['sha256']}")
        return candidate
      except Exception as exc:
        print(f"[S1] {name}: No disponible ({type(exc).__name__})")
        return None

    self.model_especial = optional("placas", MODELO_ESPECIAL_PATH, {"placa"})
    self.model_casco = optional("casco", MODELO_CASCO_PATH, {"casco","sin_casco"})
    self.model_armas = optional("armas", MODELO_ARMAS_PATH, {"arma_fuego"})
    if experimental and not pose and MODELO_CASCO_PATH and self.model_casco is None:
      print(
          f"[AVISO MODELO CASCO] No existe '{MODELO_CASCO_PATH}'; "
          "se usará YOLO-World si el respaldo está habilitado."
      )
    if (not pose or PERMITIR_ARMAS_EN_POSE) and MODELO_ARMAS_PATH and self.model_armas is None:
      print(
          f"[AVISO MODELO ARMAS] No se pudo activar '{MODELO_ARMAS_PATH}'; "
          "se usará YOLO-World si el respaldo está habilitado."
      )
    if experimental and not pose and MODELO_ESPECIAL_PATH and self.model_especial is None:
      print(
          f"[AVISO MODELO ESPECIAL] No existe '{MODELO_ESPECIAL_PATH}'; "
          "no se detectarán placas con ese checkpoint."
      )
    self.model_world = None
    self.model_pose = None
    self.model_violencia = None
    self._lock_modo_pose = threading.Lock()
    self._modo_pose_activo = bool(MODO_POSE_ACTIVO) if pose is None else pose
    self._pose_generacion = 0
    self._pose_reset_pendiente = False
    self._pose_model_attempted = False
    self._violencia_model_attempted = False
    self._modelo_violencia_es_world = False
    self._lock_violencia_estado = threading.Lock()
    self._violencia_estado = "Pendiente; se carga al activar Pose / Pelea"
    self._pose_frame_counter = 0
    self._pose_observations = {}
    self._pose_violence_confidence = 0.0
    self._pose_observations_actualizadas = False
    self._pose_queue = queue.Queue(maxsize=1)
    self._pose_result_lock = threading.Lock()
    self._pose_resultado = None
    self._pose_result_version = 0
    self._pose_version_consumida = 0
    self._detector_pelea_pose = DetectorPeleaPose(
        distancia_max_rel=PELEA_DISTANCIA_MAX_REL,
        velocidad_min=PELEA_VELOCIDAD_MIN,
        min_frames_consecutivos=PELEA_MIN_FRAMES_CONSECUTIVOS,
        cooldown_seg=PELEA_COOLDOWN_SEG,
        window_frames=POSE_WINDOW_FRAMES,
        action_min_hits=POSE_ACTION_MIN_HITS,
        keypoint_confidence=POSE_KEYPOINT_CONFIDENCE,
        violence_confidence_min=PELEA_VIOLENCIA_CONF_MIN,
    )
    self._lock_casco = threading.RLock()
    self._ventana_postura = defaultdict(
        lambda: deque(maxlen=max(1, POSE_WINDOW_FRAMES))
    )
    self._sesion_casco = 0
    self._votos_sin_casco_persona = defaultdict(
        lambda: deque(maxlen=max(1, getattr(self,"n_confirmar",N_CONFIRMAR)))
    )
    self._ids_sin_casco_contados = set()
    self._ultimas_cajas_personas = []

    self.clases_general = self._mapear_clases(self.model_general.names)
    self.clases_especial = (
        self._mapear_clases(self.model_especial.names)
        if self.model_especial is not None
        else {}
    )
    self.clases_casco = (
        self._mapear_clases(self.model_casco.names)
        if self.model_casco is not None
        else {}
    )
    self.clases_armas = (
        self._mapear_clases(self.model_armas.names)
        if self.model_armas is not None
        else {}
    )
    self.clases_world = {}
    self.clases_world_activas = set()

    clases_casco_world = {"casco", "sin_casco"} - set(
        self.clases_casco.values()
    )
    clases_armas_world = set()
    if "arma" not in self.clases_armas.values():
      clases_armas_world = {"arma_fuego", "arma_blanca"} - set(
          self.clases_armas.values()
      )
    self.clases_world_activas = clases_casco_world | clases_armas_world

    if not pose and self.clases_world_activas and USAR_YOLO_WORLD_RESPALDO:
      from ultralytics.nn import text_model
      text_model.WEIGHTS_DIR = BASE / "models" / "weights"
      clases_world = []
      if "casco" in clases_casco_world:
        clases_world.extend(YOLO_WORLD_CLASES_CASCO[:2])
      if "sin_casco" in clases_casco_world:
        clases_world.extend(YOLO_WORLD_CLASES_CASCO[2:])
      if "arma_fuego" in clases_armas_world:
        clases_world.extend(YOLO_WORLD_CLASES_ARMAS_FUEGO)
      if "arma_blanca" in clases_armas_world:
        clases_world.extend(YOLO_WORLD_CLASES_ARMAS_BLANCAS)
      if clases_armas_world:
        clases_world.extend(YOLO_WORLD_CLASES_ARMA_GENERICAS)
      clases_world = list(dict.fromkeys(clases_world))
      try:
        self.model_world = YOLOWorld(MODELO_YOLO_WORLD_PATH)
        self.model_world.set_classes(clases_world)
        self.clases_world = self._mapear_clases(self.model_world.names)
        print(
            f"[YOLO-WORLD] Checkpoint: {MODELO_YOLO_WORLD_PATH} | "
            f"model.names: {self.model_world.names}"
        )
        print(f"[YOLO-WORLD] Clases abiertas activas: {clases_world}")
      except OSError as exc:
        self.model_world = None
        self.clases_world_activas.clear()
        print(f'[AVISO] YOLO-World no disponible ({type(exc).__name__}). Se continúa con los modelos locales.')
    elif self.clases_world_activas:
      print(
          "[AVISO MODELO] Faltan clases entrenadas y YOLO-World está "
          "desactivado; esas clases no se inferirán."
      )

    print(
        f"[MODELO CASCO] Checkpoint: {MODELO_CASCO_PATH if self.model_casco is not None else 'inactivo'} | "
        f"model.names: {self.model_casco.names if self.model_casco else 'N/A'}"
    )
    print(f"[MODELO CASCO] Clases reconocidas: {self.clases_casco} | "
          f"umbral casco={UMBRAL_CASCO_FIABLE:.2f}, sin casco={UMBRAL_SIN_CASCO:.2f}, votos sin casco={N_CONFIRMAR}")
    print(
        f"[MODELO ARMAS] Checkpoint: {MODELO_ARMAS_PATH if self.model_armas is not None else 'sin checkpoint propio'} | "
        f"World activo: {self.model_world is not None} | umbral local: {UMBRAL_ARMAS:.2f} | "
        f"model.names: {self.model_armas.names if self.model_armas else 'N/A'}"
    )
    print(f"[MODELO ARMAS] Clases reconocidas: {self.clases_armas}")
    if not pose and "arma_fuego" not in self.clases_armas.values():
      print("[MODELO ARMAS] Sin clase especifica de arma de fuego en checkpoint propio.")
    print(
        f"[MODELO ESPECIAL] Checkpoint placas/respaldo: "
        f"{MODELO_ESPECIAL_PATH if self.model_especial is not None else 'inactivo'} | "
        f"model.names: {self.model_especial.names if self.model_especial else 'N/A'}"
    )

    self.trayectorias = defaultdict(lambda: deque(maxlen=25))
    self.votos_infraccion = defaultdict(int)
    self.votos_movimiento = defaultdict(int)
    self.ultima_alerta_movimiento = {}
    self.ultima_alerta_arma = {}
    self.conteos_escena = {
        "personas_detectadas": 0,
        "motos_detectadas": 0,
        "con_casco": 0,
        "sin_casco": 0,
        "peleas_activas": 0,
        "comportamiento_malo": 0,
        "comportamiento_bueno": 0,
    }
    self._lock_conteos_violencia = threading.Lock()
    self._peleas_confirmadas_acumuladas = 0
    self.pose_thread = None
    if pose is not False:
      self.pose_thread = threading.Thread(target=self._bucle_inferencia_pose, daemon=True)
      self.pose_thread.start()
    print(f"[MOTOR IA] Clases general mapeadas: {self.clases_general}")
    print(f"[MOTOR IA] Clases especial mapeadas: {self.clases_especial}")
    requeridas = {"persona", "policia", "moto", "arma", "movimiento_sospechoso"}
    faltantes = requeridas - set(self.clases_general.values())
    if faltantes:
      print(
          "[AVISO MODELO] Clases no disponibles en MODELO_GENERAL_PATH: "
          f"{', '.join(sorted(faltantes))}. Actualiza la ruta del checkpoint."
      )

  @property
  def personas_sin_casco_unicas(self):
    with self._lock_casco:
      return len(self._ids_sin_casco_contados)

  def iniciar_nueva_sesion_casco(self):
    with self._lock_casco:
      self._sesion_casco += 1
      self._votos_sin_casco_persona.clear()
      self._ultimas_cajas_personas = []

  def reiniciar_conteo_sin_casco(self):
    with self._lock_casco:
      self._ids_sin_casco_contados.clear()
      self.iniciar_nueva_sesion_casco()
    return self.personas_sin_casco_unicas

  def _actualizar_estado_casco_persona(
      self, track_id, tiene_sin_casco, tiene_casco
  ):
    if track_id == -1:
      return "sin_dato", False

    with self._lock_casco:
      votos = self._votos_sin_casco_persona[track_id]
      if tiene_casco:
        votos.clear()
        return "casco", False
      votos.append(bool(tiene_sin_casco))
      confirmado = len(votos) == max(1, getattr(self,"n_confirmar",N_CONFIRMAR)) and all(votos)
      if confirmado:
        self._ids_sin_casco_contados.add((self._sesion_casco, track_id))
        return "sin_casco_confirmado", True
      if tiene_sin_casco:
        return "sin_casco_pendiente", False
      return "sin_dato", False

  @staticmethod
  def _puntuar_asociacion_cabeza(objeto_box, persona_box):
    ox1, oy1, ox2, oy2 = objeto_box
    px1, py1, px2, py2 = persona_box
    ancho = float(px2 - px1)
    alto = float(py2 - py1)
    if ancho <= 0 or alto <= 0:
      return None
    centro_x = (ox1 + ox2) / 2.0
    centro_y = (oy1 + oy2) / 2.0
    relativo_x = (centro_x - px1) / ancho
    relativo_y = (centro_y - py1) / alto
    if not 0.16 <= relativo_x <= 0.84 or not -0.08 <= relativo_y <= 0.40:
      return None
    dx = (relativo_x - 0.5) / 0.34
    dy = (relativo_y - 0.12) / 0.28
    return float(np.hypot(dx, dy))

  @staticmethod
  def _esta_asociado_a_cabeza(objeto_box, persona_box):
    return DetectorVial._puntuar_asociacion_cabeza(
        objeto_box, persona_box
    ) is not None

  def _asignar_detecciones_casco_a_personas(
      self, personas, cascos, sin_cascos
  ):
    asignaciones = {
        indice: {"casco": [], "sin_casco": []}
        for indice, (_, _, _, rol, _) in enumerate(personas)
        if rol == "persona"
    }
    for clase, detecciones in (
        ("casco", cascos),
        ("sin_casco", sin_cascos),
    ):
      for box, confianza in detecciones:
        candidatos = []
        for indice, (_, person_box, _, rol, _) in enumerate(personas):
          if rol != "persona":
            continue
          puntuacion = self._puntuar_asociacion_cabeza(box, person_box)
          if puntuacion is not None:
            candidatos.append((puntuacion, indice))
        candidatos.sort()
        if not candidatos:
          continue
        if (
            len(candidatos) > 1
            and candidatos[1][0] - candidatos[0][0] < 0.12
        ):
          continue
        asignaciones[candidatos[0][1]][clase].append(confianza)
    return asignaciones

  def _dibujar_estados_casco_personas(
      self, frame, personas, estados_casco, confianzas_casco=None
  ):
    confianzas_casco = confianzas_casco or {}
    colores = {
        "casco": COLOR_CASCO_BGR,
        "sin_casco_pendiente": COLOR_CASCO_PENDIENTE_BGR,
        "sin_casco_confirmado": COLOR_SIN_CASCO_BGR,
    }
    etiquetas = {
        "casco": "CON CASCO",
        "sin_casco_pendiente": "SIN CASCO · PENDIENTE",
        "sin_casco_confirmado": "SIN CASCO · CONFIRMADO",
    }
    for track_id, person_box, _, rol, _ in personas:
      if rol != "persona" or track_id not in estados_casco:
        continue
      estado_casco = estados_casco[track_id]
      if estado_casco not in colores:
        continue
      x1, y1, x2, y2 = map(int, person_box)
      ancho, alto = max(1, x2 - x1), max(1, y2 - y1)
      cabeza = (
          max(0, int(x1 + ancho * 0.12)),
          max(0, y1),
          min(frame.shape[1] - 1, int(x2 - ancho * 0.12)),
          min(frame.shape[0] - 1, int(y1 + alto * 0.34)),
      )
      if cabeza[2] <= cabeza[0] or cabeza[3] <= cabeza[1]:
        continue
      cv2.rectangle(frame, cabeza[:2], cabeza[2:], colores[estado_casco], 2)
      confianza = confianzas_casco.get(track_id)
      confianza_texto = (
          f" ({confianza:.0%})" if confianza is not None else ""
      )
      self._dibujar_etiqueta_lineas(
          frame,
          [f"{etiquetas[estado_casco]}{confianza_texto} | ID:P-{track_id}"],
          cabeza[0],
          cabeza[3] + 18,
          colores[estado_casco],
          0.4,
          max_desplazamiento=32,
      )

  def _reservar_posicion_etiqueta(
      self, frame, x, y, ancho, alto, max_desplazamiento=None
  ):
    alto_frame, ancho_frame = frame.shape[:2]
    max_x = max(0, ancho_frame - ancho)
    max_y = max(0, alto_frame - alto)
    x_base = max(0, min(int(x), max_x))
    y_base = max(0, min(int(y), max_y))
    paso_x = max(4, min(ancho // 2, 64))
    paso_y = max(4, alto + 4)
    if max_desplazamiento is None:
      posiciones_x = set(range(0, max_x + 1, paso_x))
      posiciones_x.update((x_base, max_x))
      posiciones_y = {y_base, 0, max_y}
      for desplazamiento in range(paso_y, alto_frame + paso_y, paso_y):
        posiciones_y.add(max(0, min(y_base - desplazamiento, max_y)))
        posiciones_y.add(max(0, min(y_base + desplazamiento, max_y)))
    else:
      radio = max(0, int(max_desplazamiento))
      posiciones_x = {x_base}
      posiciones_y = {y_base}
      for desplazamiento in range(paso_x, radio + 1, paso_x):
        posiciones_x.add(max(0, min(x_base - desplazamiento, max_x)))
        posiciones_x.add(max(0, min(x_base + desplazamiento, max_x)))
      for desplazamiento in range(paso_y, radio + 1, paso_y):
        posiciones_y.add(max(0, min(y_base - desplazamiento, max_y)))
        posiciones_y.add(max(0, min(y_base + desplazamiento, max_y)))
    posiciones_x = sorted(
        posiciones_x, key=lambda candidato: abs(candidato - x_base)
    )
    posiciones_y = sorted(
        posiciones_y, key=lambda candidato: abs(candidato - y_base)
    )

    ocupadas = getattr(self, "_etiquetas_ocupadas", [])
    for y_candidato in posiciones_y:
      for x_candidato in posiciones_x:
        rectangulo = (
            x_candidato,
            y_candidato,
            x_candidato + ancho - 1,
            y_candidato + alto - 1,
        )
        se_solapa = any(
            not (
                rectangulo[2] < ocupado[0]
                or rectangulo[0] > ocupado[2]
                or rectangulo[3] < ocupado[1]
                or rectangulo[1] > ocupado[3]
            )
            for ocupado in ocupadas
        )
        if not se_solapa:
          ocupadas.append(rectangulo)
          self._etiquetas_ocupadas = ocupadas
          return x_candidato, y_candidato

    return None

  def _dibujar_etiqueta_lineas(
      self, frame, lineas, x, y, color, escala=0.5,
      color_texto=(255, 255, 255),
      max_desplazamiento=None,
  ):
    alto_frame, ancho_frame = frame.shape[:2]
    if alto_frame <= 0 or ancho_frame <= 0:
      return
    texto_lineas = [str(linea) for linea in lineas if str(linea)]
    if not texto_lineas:
      return

    def medir(texto, tamano):
      return cv2.getTextSize(
          texto, cv2.FONT_HERSHEY_SIMPLEX, tamano, 1
      )[0][0]

    ancho_disponible = max(1, ancho_frame - 8)
    while escala > 0.24 and max(
        medir(linea, escala) for linea in texto_lineas
    ) > ancho_disponible - 8:
      escala = round(escala - 0.02, 2)
    if max(medir(linea, escala) for linea in texto_lineas) > ancho_disponible - 8:
      for indice, linea in enumerate(texto_lineas):
        while len(linea) > 1 and medir(linea, escala) > ancho_disponible - 8:
          linea = linea[:-1]
        texto_lineas[indice] = linea

    alto_texto = cv2.getTextSize(
        "Ag", cv2.FONT_HERSHEY_SIMPLEX, escala, 1
    )[0][1]
    base = cv2.getTextSize(
        "Ag", cv2.FONT_HERSHEY_SIMPLEX, escala, 1
    )[1]
    espacio_linea = max(2, int(alto_texto * 0.2))
    padding = 4
    ancho_caja = min(
        ancho_disponible,
        max(medir(linea, escala) for linea in texto_lineas) + padding * 2,
    )
    alto_caja = (
        padding * 2
        + len(texto_lineas) * (alto_texto + base)
        + max(0, len(texto_lineas) - 1) * espacio_linea
    )
    if alto_caja > alto_frame:
      return
    top_preferido = int(y - alto_caja - 2)
    posicion = self._reservar_posicion_etiqueta(
        frame,
        x,
        top_preferido,
        ancho_caja,
        alto_caja,
        max_desplazamiento,
    )
    if posicion is None:
      return
    x, top = posicion
    cv2.rectangle(
        frame,
        (x, top),
        (x + ancho_caja - 1, top + alto_caja - 1),
        color,
        -1,
    )
    for indice, texto in enumerate(texto_lineas):
      baseline = top + padding + alto_texto + indice * (
          alto_texto + base + espacio_linea
      )
      cv2.putText(
          frame,
          texto,
          (x + padding, baseline),
          cv2.FONT_HERSHEY_SIMPLEX,
          escala,
          color_texto,
          1,
          cv2.LINE_AA,
      )

  def _dibujar_etiqueta_moto(self, frame, texto, moto_box, color):
    _, my1, _, _ = map(int, moto_box)
    mx1 = int(moto_box[0])
    self._dibujar_etiqueta(
        frame,
        texto,
        mx1,
        my1 - 4,
        color,
        0.42,
        max_desplazamiento=64,
    )

  def anotar_estado_casco(self, frame, reutilizar_posiciones=False):
    if self.get_modo_pose():
      return
    if not reutilizar_posiciones:
      self._etiquetas_ocupadas = []
    if DIFUMINAR_CABEZA:
      bloques = max(2, int(PRIVACIDAD_PIXEL_BLOCKS))
      with self._lock_casco:
        cajas_personas = list(self._ultimas_cajas_personas)
      for x1, y1, x2, y2 in cajas_personas:
        ancho, alto = x2 - x1, y2 - y1
        hx1 = max(0, int(x1 + ancho * 0.12))
        hx2 = min(frame.shape[1], int(x2 - ancho * 0.12))
        hy1 = max(0, int(y1))
        hy2 = min(frame.shape[0], int(y1 + alto * 0.34))
        if hx2 <= hx1 or hy2 <= hy1:
          continue
        cabeza = frame[hy1:hy2, hx1:hx2]
        reducida = cv2.resize(
            cabeza,
            (max(1, (hx2 - hx1) // bloques), max(1, (hy2 - hy1) // bloques)),
            interpolation=cv2.INTER_AREA,
        )
        frame[hy1:hy2, hx1:hx2] = cv2.resize(
            reducida,
            (hx2 - hx1, hy2 - hy1),
            interpolation=cv2.INTER_NEAREST,
        )

    return frame

  def configurar_nivel_confianza(self, nivel):
    if isinstance(nivel, bool) or nivel not in NIVELES_CONFIANZA:
      raise ValueError(f"Nivel de confianza no válido: {nivel!r}")
    with self._lock_nivel_confianza:
      if getattr(self, "_perfil_aplicado", None) != nivel:
        self._perfil_aplicado = nivel
        self.n_confirmar = NIVELES_CONFIANZA[nivel]["n_confirmar"]
        with self._lock_casco:
          self._votos_sin_casco_persona.clear()
        from ..core.config import perfil_operativo
        print("[PERFIL]", perfil_operativo(nivel), "N_CONFIRMAR", self.n_confirmar,
              "casco", UMBRAL_CASCO_FIABLE, "sin casco", UMBRAL_SIN_CASCO,
              "placa", round(UMBRAL_ESPECIAL*NIVELES_CONFIANZA[nivel]["factor"],3))
      self.nivel_confianza = nivel
    return self.obtener_configuracion_confianza()

  def obtener_configuracion_confianza(self):
    with self._lock_nivel_confianza:
      nivel = self.nivel_confianza
      configuracion = NIVELES_CONFIANZA[nivel]
      factor = float(configuracion["factor"])
      factor_arma = float(configuracion["factor_arma"])
      nombre = configuracion["nombre"]

    def aplicar_factor(umbral, multiplicador):
      return round(max(0.01, min(1.0, float(umbral) * multiplicador)), 3)

    return {
        "nivel": nivel,
        "nombre": nombre,
        "factor": factor,
        "factores": {
            "general": factor,
            "especial": factor,
            "arma": factor_arma,
            "movimiento_sospechoso": factor,
        },
        "confirmacion": {
            "evento": int(configuracion["frames_evento"]),
            "movimiento": int(configuracion["frames_movimiento"]),
        },
        "umbrales": {
            "general": aplicar_factor(UMBRAL_GENERAL, factor),
            "especial": aplicar_factor(UMBRAL_ESPECIAL, factor),
            "arma": aplicar_factor(UMBRAL_ARMAS, factor_arma),
            "movimiento_sospechoso": aplicar_factor(UMBRAL_MOVIMIENTO_SOSPECHOSO, factor),
        },
    }

  def _actualizar_conteos_escena(
      self,
      personas,
      motos,
      cascos,
      sin_cascos,
      armas_detectadas,
      movimientos_detectados,
      motos_en_regla,
      motos_con_infraccion,
      personas_asociadas_a_moto,
      peleas_activas=0,
  ):
    personas_normales = sum(
        1 for indice, (_, _, _, rol, alertas) in enumerate(personas)
        if (
            rol == "persona"
            and not alertas
            and indice not in personas_asociadas_a_moto
        )
    )
    personas_en_riesgo = sum(
        1 for _, _, _, rol, alertas in personas
        if rol == "persona" and alertas
    )
    self.conteos_escena = {
        "personas_detectadas": len(personas),
        "motos_detectadas": len(motos),
        "con_casco": len(cascos),
        "sin_casco": len(sin_cascos),
        "peleas_activas": max(0, int(peleas_activas)),
        "comportamiento_malo": (
            personas_en_riesgo
            + len(armas_detectadas)
            + len(movimientos_detectados)
            + motos_con_infraccion
        ),
        "comportamiento_bueno": personas_normales + motos_en_regla,
    }

  @staticmethod
  def _normalizar_nombre_clase(nombre):
    sin_acentos = unicodedata.normalize("NFKD", str(nombre))
    sin_acentos = sin_acentos.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", sin_acentos)).strip()

  @classmethod
  def _mapear_clases(cls, nombres_modelo):
    alias_a_clase = {}
    for nombre_canonico, aliases in ALIAS_CLASES_MODELO.items():
      for alias in aliases:
        alias_normalizado = cls._normalizar_nombre_clase(alias)
        clase_existente = alias_a_clase.get(alias_normalizado)
        if clase_existente and clase_existente != nombre_canonico:
          raise ValueError(f"Alias de clase ambiguo: {alias!r}")
        alias_a_clase[alias_normalizado] = nombre_canonico
    items = nombres_modelo.items() if isinstance(nombres_modelo, dict) else enumerate(nombres_modelo)
    return {
        int(class_id): alias_a_clase[nombre_normalizado]
        for class_id, nombre in items
        if (nombre_normalizado := cls._normalizar_nombre_clase(nombre)) in alias_a_clase
    }

  def aplicar_zoom(self, frame, zoom_factor=1.0):
    if zoom_factor <= 1.0:
      return frame
    h, w = frame.shape[:2]
    new_w, new_h = int(w / zoom_factor), int(h / zoom_factor)
    x1, y1 = (w - new_w) // 2, (h - new_h) // 2
    cropped = frame[y1 : y1 + new_h, x1 : x1 + new_w]
    return cv2.resize(cropped, (w, h), interpolation=cv2.INTER_LINEAR)

  

  def _mejorar_nitidez(self, roi):
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    cl = clahe.apply(l)
    img_clahe = cv2.cvtColor(cv2.merge((cl, a, b)), cv2.COLOR_LAB2BGR)
    suave = cv2.GaussianBlur(img_clahe, (0, 0), 2.0)
    return cv2.addWeighted(img_clahe, 1.45, suave, -0.45, 0)

  def _dibujar_estela_seguimiento(self, frame, clave_id, box, color, es_moto=True):
    x1, y1, x2, y2 = box
    cx = int((x1 + x2) / 2.0)
    cy = int(y2) if es_moto else int((y1 + y2) / 2.0)

    self.trayectorias[clave_id].append((cx, cy))
    puntos = list(self.trayectorias[clave_id])

    for i in range(1, len(puntos)):
      grosor = max(1, int(np.sqrt(i / len(puntos)) * 3))
      cv2.line(frame, puntos[i - 1], puntos[i], color, grosor)

    if puntos:
      cv2.circle(frame, puntos[-1], 3, color, -1)

  def _dibujar_etiqueta(
      self, frame, texto, x, y, color, escala=0.5,
      max_desplazamiento=None,
  ):
    self._dibujar_etiqueta_lineas(
        frame,
        [texto],
        x,
        y,
        color,
        escala,
        max_desplazamiento=max_desplazamiento,
    )

  def _evaluar_riesgo_persona(self, person_box, frame_shape=None):
    px1, py1, px2, py2 = person_box
    ancho = max(1.0, px2 - px1)
    alto = max(1.0, py2 - py1)

    if frame_shape is not None:
      alto_frame, ancho_frame = frame_shape[:2]
      truncada = (
          px1 <= 1
          or py1 <= 1
          or px2 >= ancho_frame - 1
          or py2 >= alto_frame - 1
      )
      if (
          truncada
          or ancho < max(28.0, ancho_frame * 0.06)
          or alto < max(24.0, alto_frame * 0.08)
      ):
        return []

    alertas = []
    if (ancho / alto) > POSE_FALL_BOX_ASPECT:
      alertas.append("Posible caída")
    return alertas

  @staticmethod
  def _iou(box_a, box_b):
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = inter_w * inter_h
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0

  @staticmethod
  def _etiqueta_tipo_arma(tipo):
    return {
        "arma_fuego": "ARMA DE FUEGO",
        "arma_blanca": "ARMA BLANCA",
    }.get(tipo, "ARMA")

  @staticmethod
  def _candidato_arma(box, personas):
    # Spatial candidate only. Neither contact nor gesture follows from overlap.
    x1,y1,x2,y2 = box
    area = (x2-x1)*(y2-y1)
    if x2 <= x1 or y2 <= y1:
      return None
    cerca = []
    for tid,(a,b,c,d),_,rol,_ in personas:
      inter = max(0,min(x2,c)-max(x1,a))*max(0,min(y2,d)-max(y1,b))
      if inter/area >= .2:
        cerca.append((tid,inter/area))
    if len(cerca)==1 and cerca[0][0] >= 0 and cerca[0][1] >= .8:
      return f"P-{int(cerca[0][0])}"
    return None

  def _agregar_deteccion_arma(
      self, detecciones, tracking_id, box, confianza, tipo, origen="respaldo"
  ):
    if tipo not in {"arma", "arma_fuego", "arma_blanca"}:
      return
    caja = [float(valor) for valor in box]
    deteccion = (int(tracking_id), caja, float(confianza), tipo, origen)
    for indice, existente in enumerate(detecciones):
      if self._iou(caja, existente[1]) < 0.62:
        continue
      tipo_existente = existente[3]
      reemplazar = (
          tipo_existente == "arma" and tipo != "arma"
      ) or (
          tipo_existente == tipo and confianza > existente[2]
      ) or (
          tipo_existente != "arma"
          and tipo != "arma"
          and tipo_existente != tipo
          and confianza > existente[2]
      )
      if reemplazar:
        id_final = (
            int(tracking_id)
            if int(tracking_id) != -1
            else existente[0]
        )
        detecciones[indice] = (
            id_final,
            caja,
            float(confianza),
            tipo, origen,
        )
      return
    detecciones.append(deteccion)

  @staticmethod
  def _aceptar_arma_world(clase, confianza):
    umbral = {
        "arma_fuego": UMBRAL_ARMAS_WORLD_FUEGO,
        "arma_blanca": UMBRAL_ARMAS_WORLD_BLANCA,
    }.get(clase, UMBRAL_ARMAS_WORLD_GENERICA)
    return float(confianza) >= umbral

  def _dibujar_deteccion_arma(self, frame, deteccion):
    tracking_id, box, confianza, tipo = deteccion
    alto, ancho = frame.shape[:2]
    x1, y1, x2, y2 = map(int, box)
    x1 = max(0, min(x1, ancho - 1))
    x2 = max(0, min(x2, ancho - 1))
    y1 = max(0, min(y1, alto - 1))
    y2 = max(0, min(y2, alto - 1))
    if tracking_id != -1:
      id_arma = f"A-{tracking_id}"
    else:
      id_arma = (
          f"A-{int((x1 + x2) / 2) // 80}-{int((y1 + y2) / 2) // 80}"
      )
    etiqueta = self._etiqueta_tipo_arma(tipo)
    cv2.rectangle(frame, (x1, y1), (x2, y2), COLOR_ARMAS_BGR, 2)
    self._dibujar_etiqueta(
        frame,
        f"{etiqueta} ({confianza:.0%}) | ID:{id_arma}",
        x1,
        y1 - 5,
        COLOR_ARMAS_BGR,
        max_desplazamiento=64,
    )

  def _normalizar_caja_sin_casco_world(self, box, personas):
    candidatos = []
    for _, person_box, _, rol, _ in personas:
      if rol != "persona":
        continue
      puntuacion_cabeza = self._puntuar_asociacion_cabeza(box, person_box)
      overlap = self._iou(box, person_box)
      if puntuacion_cabeza is not None:
        candidatos.append((0, puntuacion_cabeza, person_box))
      elif overlap >= 0.2:
        candidatos.append((1, 1.0 - overlap, person_box))
    candidatos.sort(key=lambda candidato: (candidato[0], candidato[1]))
    if not candidatos:
      return None
    if (
        len(candidatos) > 1
        and candidatos[0][0] == candidatos[1][0]
        and candidatos[1][1] - candidatos[0][1] < 0.12
    ):
      return None
    mejor_persona = candidatos[0][2]
    x1, y1, x2, y2 = mejor_persona
    ancho = max(1.0, x2 - x1)
    alto = max(1.0, y2 - y1)
    return [
        x1 + ancho * 0.12,
        y1,
        x2 - ancho * 0.12,
        y1 + alto * 0.34,
    ]

  def _bucle_inferencia_pose(self):
    while True:
      item = self._pose_queue.get()
      if item is None:
        return
      frame_pose, personas_pose, indice_frame, generacion, tracked = item
      observaciones = {}
      confianza_violencia = 0.0
      try:
        modo_pose, generacion_actual = self._estado_modo_pose()
        if tracked is None and modo_pose and generacion == generacion_actual:
          if not self._pose_model_attempted:
            self._pose_model_attempted = True
            self.model_pose = self._cargar_modelo_pose()
          if DETECTAR_PELEA and not self._violencia_model_attempted:
            self._violencia_model_attempted = True
            self.model_violencia = self._cargar_modelo_violencia()
        if (
            modo_pose
            and generacion == generacion_actual
            and self.model_pose is not None
        ):
          resultado = self.model_pose.predict(
              frame_pose,
              conf=UMBRAL_GENERAL,
              imgsz=640,
              device=self.device, quantize=16 if self.device != "cpu" else 32,
              verbose=False,
          )[0]
        else:
          resultado = tracked
        if (
            modo_pose
            and DETECTAR_PELEA
            and generacion == generacion_actual
            and self.model_violencia is not None
        ):
          try:
            confianza_violencia = self._inferir_confianza_violencia(frame_pose)
          except Exception as error:
            print(
                f"[VIOLENCIA] Inferencia descartada "
                f"({type(error).__name__}): {error}"
            )
        if (
            resultado is not None
            and resultado.boxes is not None
            and resultado.keypoints is not None
        ):
          cajas_pose = resultado.boxes.xyxy.cpu().numpy()
          puntos_pose = resultado.keypoints.xy.cpu().numpy()
          conf_pose = (
              resultado.keypoints.conf.cpu().numpy()
              if resultado.keypoints.conf is not None
              else np.ones(puntos_pose.shape[:2], dtype=np.float32)
          )
          emparejamientos = []
          for track_id, caja_persona, _, _, _ in personas_pose:
            if track_id == -1:
              continue
            for indice_pose, caja_pose in enumerate(cajas_pose):
              solapamiento = self._iou(caja_persona, caja_pose.tolist())
              if solapamiento >= 0.15:
                emparejamientos.append(
                    (solapamiento, track_id, caja_persona, indice_pose)
                )
          usados_personas = set()
          usados_pose = set()
          for _, track_id, caja_persona, indice_pose in sorted(
              emparejamientos, reverse=True
          ):
            if track_id in usados_personas or indice_pose in usados_pose:
              continue
            usados_personas.add(track_id)
            usados_pose.add(indice_pose)
            puntos = puntos_pose[indice_pose]
            confianzas = conf_pose[indice_pose]
            alto_persona = max(1.0, caja_persona[3] - caja_persona[1])
            brazos_elevados = any(
                hombro < len(puntos)
                and muneca < len(puntos)
                and confianzas[hombro] >= POSE_KEYPOINT_CONFIDENCE
                and confianzas[muneca] >= POSE_KEYPOINT_CONFIDENCE
                and puntos[muneca][1]
                < puntos[hombro][1] - alto_persona * POSE_ARM_RAISED_MARGIN
                for hombro, muneca in ((5, 9), (6, 10))
            )
            torso_horizontal = False
            hombros_caderas = (5, 6, 11, 12)
            if all(
                indice < len(puntos)
                and confianzas[indice] >= POSE_KEYPOINT_CONFIDENCE
                for indice in hombros_caderas
            ):
              centro_hombros = (puntos[5] + puntos[6]) / 2.0
              centro_caderas = (puntos[11] + puntos[12]) / 2.0
              delta_x = abs(float(centro_caderas[0] - centro_hombros[0]))
              delta_y = abs(float(centro_caderas[1] - centro_hombros[1]))
              torso_horizontal = delta_x > delta_y
            observaciones[track_id] = {
                "box": [float(valor) for valor in caja_persona],
                "keypoints": puntos.tolist(),
                "conf": confianzas.tolist(),
                "brazos_elevados": brazos_elevados,
                "torso_horizontal": torso_horizontal,
            }
      except Exception as error:
        print(f"[POSE] Inferencia descartada ({type(error).__name__}): {error}")
      finally:
        modo_pose, generacion_actual = self._estado_modo_pose()
        if modo_pose and generacion == generacion_actual:
          with self._pose_result_lock:
            self._pose_resultado = (
                indice_frame, observaciones, confianza_violencia
            )
            self._pose_result_version += 1
        self._pose_queue.task_done()

  def _inferir_posturas(self, frame, personas):
    self._pose_observations_actualizadas = False
    self._pose_violence_confidence = 0.0
    with self._lock_modo_pose:
      modo_pose = self._modo_pose_activo
      generacion = self._pose_generacion
      reiniciar = self._pose_reset_pendiente
      self._pose_reset_pendiente = False

    if reiniciar:
      self._pose_frame_counter = 0
      self._pose_observations = {}
      with self._pose_result_lock:
        self._pose_resultado = None
        self._pose_version_consumida = self._pose_result_version
      self._detector_pelea_pose.actualizar({}, frame.shape)

    if not modo_pose:
      self._pose_observations = {}
      self._detector_pelea_pose.actualizar({}, frame.shape)
      return {}

    self._pose_frame_counter += 1
    if not personas:
      self._pose_observations = {}
      self._detector_pelea_pose.actualizar({}, frame.shape)
      return {}

    intervalo = max(1, POSE_FRAME_INTERVAL)
    if self._pose_frame_counter % intervalo == 0:
      personas_copia = [
          (int(tid), [float(valor) for valor in caja], float(conf), rol, [])
          for tid, caja, conf, rol, _ in personas
      ]
      tarea = (
          frame,
          personas_copia,
          self._pose_frame_counter,
          generacion,
          getattr(self,"tracked_pose",None),
      )
      try:
        self._pose_queue.put_nowait(tarea)
      except queue.Full:
        try:
          self._pose_queue.get_nowait()
          self._pose_queue.task_done()
        except queue.Empty:
          pass
        try:
          self._pose_queue.put_nowait(tarea)
        except queue.Full:
          pass

    with self._pose_result_lock:
      if self._pose_result_version != self._pose_version_consumida:
        self._pose_version_consumida = self._pose_result_version
        self._pose_observations_actualizadas = True
      resultado_pose = self._pose_resultado
    if resultado_pose is None:
      self._pose_observations = {}
      return self._pose_observations

    indice_pose, observaciones, confianza_violencia = resultado_pose
    if self._pose_frame_counter - indice_pose > intervalo * 3:
      observaciones = {}
      confianza_violencia = 0.0
    self._pose_observations = observaciones
    self._pose_violence_confidence = confianza_violencia
    return observaciones

  @staticmethod
  def _dibujar_esqueleto(frame, observacion):
    puntos = observacion.get("keypoints", ())
    confianzas = observacion.get("conf", ())
    if not puntos or not confianzas:
      return
    alto, ancho = frame.shape[:2]
    conexiones = (
        (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
        (5, 11), (6, 12), (11, 12), (11, 13), (13, 15),
        (12, 14), (14, 16),
    )
    for inicio, fin in conexiones:
      if (
          fin >= len(puntos)
          or confianzas[inicio] < POSE_KEYPOINT_CONFIDENCE
          or confianzas[fin] < POSE_KEYPOINT_CONFIDENCE
      ):
        continue
      p1 = tuple(int(valor) for valor in puntos[inicio][:2])
      p2 = tuple(int(valor) for valor in puntos[fin][:2])
      if not (
          0 <= p1[0] < ancho and 0 <= p1[1] < alto
          and 0 <= p2[0] < ancho and 0 <= p2[1] < alto
      ):
        continue
      cv2.line(frame, p1, p2, COLOR_POSE_BGR, 2, cv2.LINE_AA)
    for indice, punto in enumerate(puntos):
      if (
          indice >= len(confianzas)
          or confianzas[indice] < POSE_KEYPOINT_CONFIDENCE
      ):
        continue
      x, y = int(punto[0]), int(punto[1])
      if 0 <= x < ancho and 0 <= y < alto:
        cv2.circle(frame, (x, y), 3, COLOR_POSE_BGR, -1, cv2.LINE_AA)

  def _actualizar_postura(
      self,
      track_id,
      person_box,
      brazos_elevados,
      caida_postura=None,
      frame_shape=None,
  ):
    if track_id == -1:
      return []
    candidato_caida = (
        bool(self._evaluar_riesgo_persona(person_box, frame_shape))
        if caida_postura is None
        else bool(caida_postura)
    )
    ventana = self._ventana_postura[f"P-{track_id}"]
    ventana.append((bool(brazos_elevados), candidato_caida))
    minimo = max(1, POSE_ACTION_MIN_HITS)
    alertas = []
    if sum(1 for brazos, _ in ventana if brazos) >= minimo:
      alertas.append("Brazos elevados")
    if sum(1 for _, caida in ventana if caida) >= max(1, POSE_FALL_MIN_HITS):
      alertas.append("Posible caída persistente")
    return alertas

  @staticmethod
  def _centro_en_roi(box, frame_w, frame_h):
    if not zones.get():
      return True
    x1, y1, x2, y2 = box
    punto = (int((x1 + x2) / 2), int((y1 + y2) / 2))
    for zona in zones.get():
      puntos = zona.get("points", ()) if isinstance(zona, dict) else zona
      poligono = np.array(
          [
              (int(float(x) * frame_w), int(float(y) * frame_h))
              for x, y in puntos
          ],
          dtype=np.int32,
      )
      if len(poligono) >= 3 and cv2.pointPolygonTest(poligono, punto, False) >= 0:
        return True
    return False

  @staticmethod
  def _dibujar_rois(frame):
    for indice, zona in enumerate(zones.get()):
      puntos = zona.get("points", ()) if isinstance(zona, dict) else zona
      poligono = np.array(
          [
              (int(float(x) * frame.shape[1]), int(float(y) * frame.shape[0]))
              for x, y in puntos
          ],
          dtype=np.int32,
      )
      if len(poligono) >= 3:
        cv2.polylines(frame, [poligono], True, (255, 180, 0), 2)
        nombre = zona.get("name", f"ROI {indice + 1}") if isinstance(zona, dict) else f"ROI {indice + 1}"
        cv2.putText(
            frame, str(nombre), tuple(poligono[0]), cv2.FONT_HERSHEY_SIMPLEX,
            0.55, (255, 180, 0), 2, cv2.LINE_AA,
        )

  def _obtener_zona_expandida_moto(self, moto_box, frame_w, frame_h):
    mx1, my1, mx2, my2 = moto_box
    ancho, alto = mx2 - mx1, my2 - my1
    ex1 = max(0, int(mx1 - ancho * 0.25))
    ey1 = max(0, int(my1 - alto * 0.65))
    ex2 = min(frame_w, int(mx2 + ancho * 0.25))
    ey2 = min(frame_h, int(my2 + alto * 0.15))
    return ex1, ey1, ex2, ey2

  def _esta_asociado_a_moto(self, objeto_box, moto_box):
    ox1, oy1, ox2, oy2 = objeto_box
    mx1, my1, mx2, my2 = moto_box
    ancho_moto, alto_moto = max(1.0, mx2 - mx1), max(1.0, my2 - my1)
    ancho_objeto, alto_objeto = max(1.0, ox2 - ox1), max(1.0, oy2 - oy1)
    dx = ((ox1 + ox2) / 2.0 - (mx1 + mx2) / 2.0) / (
        (ancho_objeto + ancho_moto) / 2.0
    )
    dy = ((oy1 + oy2) / 2.0 - (my1 + my2) / 2.0) / (
        (alto_objeto + alto_moto) / 2.0
    )
    distancia = float(np.hypot(dx, dy))
    return (
        abs(dx) <= 1.5
        and -1.5 <= dy <= 0.9
        and distancia <= MOTO_ASSOC_DISTANCE_NORMALIZED
    )

  def analizar_fotograma(self, frame, zoom_factor=1.0):
    modo_pose = self.get_modo_pose()
    configuracion_confianza = self.obtener_configuracion_confianza()
    umbrales = configuracion_confianza["umbrales"]
    confirmacion = configuracion_confianza["confirmacion"]
    nivel_confianza = configuracion_confianza["nivel"]
    frame_zoom = self.aplicar_zoom(frame, zoom_factor)
    h_frame, w_frame = frame_zoom.shape[:2]
    annotated_frame = frame_zoom.copy()
    self._etiquetas_ocupadas = []
    if not modo_pose:
      self._dibujar_rois(annotated_frame)
    eventos_confirmados = []

    if modo_pose:
      clases_objetivo = sorted(
          clase_id
          for clase_id, categoria in self.clases_general.items()
          if categoria in {"persona", "policia"}
      )
    else:
      clases_objetivo = sorted(self.clases_general)
    res_general = self.model_general.track(
        frame_zoom,
        persist=True,
        tracker="bytetrack.yaml",
        classes=(
            clases_objetivo
            if modo_pose
            else clases_objetivo or None
        ),
        conf=min(
            umbrales["general"],
            umbrales["arma"],
            umbrales["movimiento_sospechoso"],
        ),
        imgsz=640,
        device=self.device, quantize=16 if self.device != "cpu" else 32,
        verbose=False,
    )

    autos_dataset = {}
    motos = []
    personas = []
    armas_detectadas = []
    movimientos_detectados = []
    cascos, sin_cascos, placas = [], [], []

    if res_general[0].boxes is not None:
      boxes = res_general[0].boxes.xyxy.cpu().numpy()
      classes = res_general[0].boxes.cls.cpu().numpy()
      confs = res_general[0].boxes.conf.cpu().numpy()
      ids = (
          res_general[0].boxes.id.cpu().numpy()
          if res_general[0].boxes.id is not None
          else [-1] * len(boxes)
      )

      for box, cls, conf, track_id in zip(boxes, classes, confs, ids):
        cls_id = int(cls)
        tid = int(track_id)
        confianza = float(conf)
        clase = self.clases_general.get(cls_id)
        xyxy = box.tolist()
        if not self._centro_en_roi(xyxy, w_frame, h_frame):
          continue

        if clase == "moto":
          motos.append((tid, xyxy, confianza))
        elif clase == "auto" and tid>=0 and not modo_pose:
          autos_dataset[f"A-{tid}"]=dict(box=xyxy,tipo_objeto="AUTO",confianza=confianza)
        elif clase in ("persona", "policia"):
          personas.append((tid, xyxy, confianza, clase, []))
        elif clase in ("arma", "arma_fuego", "arma_blanca") and confianza >= umbrales["arma"]:
          self._agregar_deteccion_arma(
              armas_detectadas, tid, xyxy, confianza, clase
          )
        elif clase == "movimiento_sospechoso" and confianza >= umbrales["movimiento_sospechoso"]:
          movimientos_detectados.append((tid, xyxy, confianza))
          ax1, ay1, ax2, ay2 = map(int, xyxy)
          cv2.rectangle(annotated_frame, (ax1, ay1), (ax2, ay2), (0, 0, 255), 2)
          self._dibujar_etiqueta(
              annotated_frame,
              f"MOV. SOSPECHOSO ({confianza:.0%}) | ID:S-{tid}",
              ax1,
              ay1 - 5,
              (0, 0, 255),
          )
        elif clase in ("casco", "sin_casco", "placa"):
          x1, y1, x2, y2 = map(int, xyxy)
          if clase == "casco":
            if confianza < UMBRAL_CASCO_FIABLE:
              continue
            cascos.append((xyxy, confianza))
          elif clase == "sin_casco":
            if confianza < UMBRAL_SIN_CASCO:
              continue
            sin_cascos.append((xyxy, confianza))
          else:
            placas.append((xyxy, confianza))
            color, texto = (180, 120, 0), "PLACA"
          if clase == "placa":
            cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
            self._dibujar_etiqueta(
                annotated_frame,
                f"{texto} ({confianza:.0%})",
                x1,
                y1 - 4,
                color,
                0.4,
                max_desplazamiento=48,
            )

    personas_visibles = {
        tid for tid, _, _, rol, _ in personas if tid != -1 and rol == "persona"
    }
    with self._lock_casco:
      for tid, votos_casco in self._votos_sin_casco_persona.items():
        if tid not in personas_visibles:
          votos_casco.append(False)

    self.tracked_pose=res_general[0] if getattr(self,"pose_only",False) else None
    observaciones_pose = self._inferir_posturas(frame_zoom, personas)
    for indice, persona in enumerate(personas):
      tid, person_box, person_conf, rol, _ = persona
      observacion = observaciones_pose.get(tid)
      if modo_pose:
        alertas_postura = []
      else:
        brazos_elevados = (
            observacion.get("brazos_elevados", False)
            if observacion is not None
            else False
        )
        caida_postura = (
            observacion.get("torso_horizontal", False)
            if observacion is not None
            else None if self.model_pose is None else False
        )
        alertas_postura = self._actualizar_postura(
            tid,
            person_box,
            brazos_elevados,
            caida_postura,
            frame_zoom.shape,
        )
      personas[indice] = (tid, person_box, person_conf, rol, alertas_postura)

    conteo_policias = sum(1 for _, _, _, rol, _ in personas if rol == "policia")
    conteo_civiles = sum(1 for _, _, _, rol, _ in personas if rol == "persona")
    contexto_operativo = (
        f"Policia presente: {conteo_policias}"
        if conteo_policias
        else "Sin policia identificada"
    )
    valores_clases_general = set(self.clases_general.values())
    clases_especiales_faltantes = {
        "casco", "sin_casco", "placa"
    } - valores_clases_general

    ahora = time.monotonic()
    caidas = set()
    for tid, p_box, p_conf, rol, alertas_p in personas:
      if rol == "policia":
        color_p = (0, 165, 255)
      else:
        color_p = (255, 255, 0)

      clave_p = f"P-{tid}"
      tiene_riesgo = bool(alertas_p)

      if tiene_riesgo and tid != -1:
        self.votos_infraccion[clave_p] += 1
      elif tid != -1:
        self.votos_infraccion[clave_p] = max(0, self.votos_infraccion[clave_p] - 1)

      persona_caida = any("caída" in alerta.lower() for alerta in alertas_p)
      brazos_elevados = "Brazos elevados" in alertas_p
      if persona_caida:
        caidas.add(int(tid))
        texto_persona = f"PERSONA / CAIDA ({p_conf:.0%}) | ID:{clave_p}"
        color_p = (0, 0, 255)
      elif brazos_elevados:
        texto_persona = f"BRAZOS ELEVADOS ({p_conf:.0%}) | ID:{clave_p}"
        color_p = (0, 165, 255)
      elif rol == "policia":
        texto_persona = f"POLICIA ({p_conf:.0%}) | ID:{clave_p}"
      else:
        texto_persona = f"PERSONA ({p_conf:.0%}) | ID:{clave_p}"

      if not modo_pose:
        if tid != -1:
          self._dibujar_estela_seguimiento(
              annotated_frame, clave_p, p_box, color_p, es_moto=False
          )

        px1, py1, px2, py2 = map(int, p_box)
        cv2.rectangle(annotated_frame, (px1, py1), (px2, py2), color_p, 2)
        self._dibujar_etiqueta(
            annotated_frame,
            texto_persona,
            px1,
            py1 - 5,
            color_p,
            max_desplazamiento=64,
        )

      if tid != -1 and self.votos_infraccion[clave_p] >= confirmacion["evento"]:
        motivo_seg = (
            f"Riesgo Seguridad ({rol}): {' + '.join(alertas_p)}"
            f" | {contexto_operativo}"
        )
        eventos_confirmados.append({
            "id": clave_p,
            "tracking_id": tid,
            "categoria": "SEGURIDAD",
            "tipo_evento": "PERSONA_EN_RIESGO",
            "confianza": p_conf,
            "motivo": motivo_seg,
            "prioridad": PRIORIDAD_PERSONA,
            "inmediato": False,
            "pasajeros": len(personas),
            "policias": conteo_policias,
            "civiles": conteo_civiles,
            "policia_presente": conteo_policias > 0,
            "contexto_operativo": contexto_operativo,
            "con_casco": 0,
            "sin_casco": 0,
            "placa_visible": "N/A",
            "votos": self.votos_infraccion[clave_p],
            "coordenadas": [round(float(valor), 2) for valor in p_box],
        })

    eventos_pelea = []
    if (
        modo_pose
        and DETECTAR_PELEA
        and self._pose_observations_actualizadas
    ):
      pose_actual = {
          tid: observacion
          for tid, observacion in observaciones_pose.items()
          if tid != -1
      }
      eventos_pelea = self._detector_pelea_pose.actualizar(
          pose_actual,
          frame_zoom.shape,
          ahora=ahora,
          confianza_violencia=self._pose_violence_confidence,
      )
      if eventos_pelea:
        with self._lock_conteos_violencia:
          self._peleas_confirmadas_acumuladas += len(eventos_pelea)
      for pelea in eventos_pelea:
        ids_involucrados = pelea["ids_involucrados"]
        ids_numericos = [
            int(track_id.rsplit("-", 1)[1])
            for track_id in ids_involucrados
        ]
        eventos_confirmados.append({
            **pelea,
            "tracking_id": ids_numericos[0],
            "categoria": "SEGURIDAD",
            "clase": "PELEA",
            "clases_detectadas": ["PERSONA", "PELEA"],
            "motivo": (
                f"Posible pelea entre {', '.join(ids_involucrados)} | "
                f"{pelea['persistencia_frames']}/"
                f"{pelea['persistencia_requerida']} frames consecutivos | "
                f"modelo violencia {pelea['violence_confidence']:.0%}"
            ),
            "prioridad": PRIORIDAD_PELEA,
            "inmediato": True,
            "pasajeros": len(personas),
            "policias": conteo_policias,
            "civiles": conteo_civiles,
            "policia_presente": conteo_policias > 0,
            "contexto_operativo": contexto_operativo,
            "con_casco": 0,
            "sin_casco": 0,
            "placa_visible": "N/A",
            "votos": pelea["persistencia_frames"],
        })

    movimientos_vistos = set()
    for tid, box, confianza in movimientos_detectados:
      if tid == -1:
        continue
      clave_movimiento = f"S-{tid}"
      movimientos_vistos.add(clave_movimiento)
      self.votos_movimiento[clave_movimiento] += 1
      if self.votos_movimiento[clave_movimiento] < confirmacion["movimiento"]:
        continue

      ultima_alerta = self.ultima_alerta_movimiento.get(
          clave_movimiento, float("-inf")
      )
      if ahora - ultima_alerta < COOLDOWN_MOVIMIENTO_SOSPECHOSO_SEGUNDOS:
        continue
      self.ultima_alerta_movimiento[clave_movimiento] = ahora
      eventos_confirmados.append({
          "id": f"{clave_movimiento}-{int(ahora * 1000)}",
          "tracking_id": tid,
          "categoria": "SEGURIDAD",
          "tipo_evento": "MOVIMIENTO_SOSPECHOSO",
          "clase": "MOVIMIENTO SOSPECHOSO",
          "confianza": confianza,
          "motivo": f"Movimiento sospechoso confirmado | {contexto_operativo}",
          "prioridad": PRIORIDAD_MOVIMIENTO_SOSPECHOSO,
          "inmediato": False,
          "pasajeros": len(personas),
          "policias": conteo_policias,
          "civiles": conteo_civiles,
          "policia_presente": conteo_policias > 0,
          "contexto_operativo": contexto_operativo,
          "con_casco": 0,
          "sin_casco": 0,
          "placa_visible": "N/A",
          "votos": self.votos_movimiento[clave_movimiento],
          "coordenadas": [round(float(valor), 2) for valor in box],
      })

    for clave_movimiento in list(self.votos_movimiento):
      if clave_movimiento not in movimientos_vistos:
        self.votos_movimiento[clave_movimiento] = max(
            0, self.votos_movimiento[clave_movimiento] - 1
        )

    umbral_esp_efectivo = umbrales["especial"]
    modelos_roi = []
    clases_casco_a_buscar = (
        clases_especiales_faltantes
        & {"casco", "sin_casco"}
        & set(self.clases_casco.values())
    )
    clases_placa_a_buscar = (
        clases_especiales_faltantes
        & {"placa"}
        & set(self.clases_especial.values())
    )
    if self.model_especial is not None and clases_placa_a_buscar:
      modelos_roi.append(
          (self.model_especial, self.clases_especial, clases_placa_a_buscar)
      )

    self.experimental_limits = dict(casco=max(umbral_esp_efectivo, UMBRAL_CASCO_FIABLE),
        sin_casco=max(umbral_esp_efectivo, UMBRAL_SIN_CASCO), placa=umbral_esp_efectivo,
        n_confirmar=getattr(self,"n_confirmar",N_CONFIRMAR))
    self.experiment_hits = []
    self.traza_placas = []
    self.traza_casco = []
    self.placas_roi = None
    if not modo_pose and personas and self.model_casco is not None and clases_casco_a_buscar:
      for _, (x1,y1,x2,y2), *_ in personas:
        dx, dy = max(12, (x2-x1)*.32), max(18, (y2-y1)*.28)
        left, top = max(0,int(x1-dx)), max(0,int(y1-dy))
        right, bottom = min(w_frame,int(x2+dx)), min(h_frame,int(y1+.65*(y2-y1)))
        if right-left < 16 or bottom-top < 20:
          continue
        resultado = self.model_casco.predict(
            frame_zoom[top:bottom,left:right], conf=umbral_esp_efectivo, imgsz=320,
            device=self.device, quantize=16 if self.device != "cpu" else 32, verbose=False)[0]
        if resultado.boxes is None:
          continue
        for fila in resultado.boxes.data.cpu().tolist():
          clase = self.clases_casco.get(int(fila[-1]))
          if clase not in clases_casco_a_buscar:
            continue
          caja = [fila[0]+left,fila[1]+top,fila[2]+left,fila[3]+top]
          if not (x1 <= (caja[0]+caja[2])/2 <= x2):
            continue
          score = fila[-2]
          minimo = UMBRAL_CASCO_FIABLE if clase == "casco" else UMBRAL_SIN_CASCO
          self.traza_casco.append(dict(clase=clase, caja=caja, confianza=score,
                                       supera_umbral=score >= minimo))
          if score >= minimo:
            (cascos if clase == "casco" else sin_cascos).append((caja,score))

    if modelos_roi:
      vehicles = [(f"M-{tid}", box) for tid,box,_ in motos if tid >= 0]
      vehicles.extend((key,item["box"]) for key,item in autos_dataset.items())
      for vehicle_id, moto_box in vehicles:
        ex1, ey1, ex2, ey2 = self._obtener_zona_expandida_moto(
            moto_box, w_frame, h_frame
        )
        if (ex2 - ex1) < 20 or (ey2 - ey1) < 20:
          continue

        roi_mejorado = self._mejorar_nitidez(frame_zoom[ey1:ey2, ex1:ex2])
        for modelo, clases_modelo, clases_a_buscar in modelos_roi:
          res_especial = modelo.predict(
              roi_mejorado,
              conf=umbral_esp_efectivo,
              imgsz=640,
              device=self.device, quantize=16 if self.device != "cpu" else 32,
              verbose=False,
          )
          self.placas_roi = self.placas_roi or 0
          if res_especial[0].boxes is None:
            continue
          esp_boxes = res_especial[0].boxes.xyxy.cpu().numpy()
          esp_classes = res_especial[0].boxes.cls.cpu().numpy()
          esp_confs = res_especial[0].boxes.conf.cpu().numpy()

          for box, cls, conf in zip(esp_boxes, esp_classes, esp_confs):
            clase = clases_modelo.get(int(cls))
            if clase not in clases_a_buscar:
              continue
            rx1, ry1, rx2, ry2 = box.tolist()
            xyxy_global = [rx1 + ex1, ry1 + ey1, rx2 + ex1, ry2 + ey1]
            x1, y1, x2, y2 = map(int, xyxy_global)
            confianza = float(conf)

            if clase == "casco":
              if confianza < UMBRAL_CASCO_FIABLE:
                continue
              cascos.append((xyxy_global, confianza))
            elif clase == "sin_casco":
              if confianza < UMBRAL_SIN_CASCO:
                continue
              sin_cascos.append((xyxy_global, confianza))
            elif clase == "placa":
              self.traza_placas.append(dict(id=vehicle_id, confianza=confianza, caja=xyxy_global))
              self.experiment_hits.append(("placas", "PLACA DETECTADA", vehicle_id, confianza))
              self.placas_roi += 1
              placas.append((xyxy_global, confianza))
              color, texto = (180, 120, 0), "PLACA"
            else:
              continue
            if clase == "placa":
              cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
              self._dibujar_etiqueta(
                  annotated_frame,
                  f"{texto} ({confianza:.0%})",
                  x1,
                  y1 - 4,
                  color,
                  0.4,
                  max_desplazamiento=48,
              )

    # Experimental only. Never join detections with cached skeletons from an earlier frame.
    self.cruces_muneca = []
    fusion = modo_pose and PERMITIR_ARMAS_EN_POSE and self.armas_validadas and self.tracked_pose is not None
    if (not modo_pose or fusion) and self.model_armas is not None:
      resultado_armas = self.model_armas.predict(
          frame_zoom,
          conf=umbrales["arma"],
          imgsz=640,
          device=self.device, quantize=16 if self.device != "cpu" else 32,
          verbose=False,
      )[0]
      if resultado_armas.boxes is not None:
        for box, class_id, confidence in zip(
            resultado_armas.boxes.xyxy.cpu().numpy(),
            resultado_armas.boxes.cls.cpu().numpy(),
            resultado_armas.boxes.conf.cpu().numpy(),
        ):
          if not self._centro_en_roi(box.tolist(), w_frame, h_frame):
            continue
          clase_arma = self.clases_armas.get(int(class_id))
          if clase_arma in {"arma", "arma_fuego", "arma_blanca"}:
            if modo_pose:
              from .capabilities import wrist_candidate
              candidate = wrist_candidate(self.tracked_pose, box)
              if candidate is not None:
                self.cruces_muneca.append(dict(persona=candidate, tipo=clase_arma))
              # This diagnostic must never emit an alert or an automatic gesture label.
              continue
            self._agregar_deteccion_arma(
                armas_detectadas,
                -1,
                box.tolist(),
                float(confidence),
                clase_arma, origen="modelo_propio",
            )

    if not modo_pose and self.model_world is not None:
      resultado_world = self.model_world.predict(
          frame_zoom,
          conf=min(
              UMBRAL_ARMAS_WORLD_INFERENCIA,
              UMBRAL_CASCO_WORLD,
              umbrales["arma"],
          ),
          imgsz=YOLO_WORLD_IMGSZ,
          device=self.device, quantize=16 if self.device != "cpu" else 32,
          verbose=False,
      )[0]
      if resultado_world.boxes is not None:
        for box, class_id, confidence in zip(
            resultado_world.boxes.xyxy.cpu().numpy(),
            resultado_world.boxes.cls.cpu().numpy(),
            resultado_world.boxes.conf.cpu().numpy(),
        ):
          clase_world = self.clases_world.get(int(class_id))
          confianza = float(confidence)
          caja = box.tolist()
          if not self._centro_en_roi(caja, w_frame, h_frame):
            continue
          if clase_world in {"casco", "sin_casco"}:
            if clase_world not in self.clases_world_activas:
              continue
            if confianza < UMBRAL_CASCO_WORLD:
              continue
            if clase_world == "sin_casco":
              caja = self._normalizar_caja_sin_casco_world(caja, personas)
              if caja is None:
                continue
              sin_cascos.append((caja, confianza))
            else:
              cascos.append((caja, confianza))
          elif clase_world in {
              "arma", "arma_fuego", "arma_blanca"
          }:
            if (
                clase_world != "arma"
                and clase_world not in self.clases_world_activas
            ):
              continue
            if (
                clase_world == "arma"
                and not (self.clases_world_activas & {"arma_fuego", "arma_blanca"})
            ):
              continue
            if not (
                self.clases_world_activas
                & {"arma", "arma_fuego", "arma_blanca"}
            ):
              continue
            if not self._aceptar_arma_world(clase_world, confianza):
              continue
            self._agregar_deteccion_arma(
                armas_detectadas,
                -1,
                caja,
                confianza,
                clase_world, origen="yolo_world",
            )

    self.traza_armas = []
    for tid, box, confianza, tipo_arma, origen in armas_detectadas:
      modelo_arma = os.path.basename({"modelo_propio": MODELO_ARMAS_PATH,
                                      "yolo_world": MODELO_YOLO_WORLD_PATH}.get(origen, MODELO_GENERAL_PATH))
      if origen == "yolo_world":
        origen = "respaldo"
      candidato = self._candidato_arma(box, personas)
      self.traza_armas.append(dict(caja=box, confianza=confianza, tipo=tipo_arma,
                                   origen_arma=origen, modelo_arma=modelo_arma, persona_candidata=candidato))
      deteccion_arma = (tid, box, confianza, tipo_arma)
      self._dibujar_deteccion_arma(
          annotated_frame, deteccion_arma
      )
      ax1, ay1, ax2, ay2 = box
      if tid != -1:
        clave_arma = f"A-{tid}"
      else:
        centro_x = int((ax1 + ax2) / 2) // 80
        centro_y = int((ay1 + ay2) / 2) // 80
        clave_arma = f"A-{tipo_arma}-{centro_x}-{centro_y}"
      ultima_alerta = self.ultima_alerta_arma.get(clave_arma, float("-inf"))
      if ahora - ultima_alerta < COOLDOWN_ARMA_SEGUNDOS:
        continue
      self.ultima_alerta_arma[clave_arma] = ahora
      etiqueta_arma = self._etiqueta_tipo_arma(tipo_arma)
      eventos_confirmados.append({
          "id": f"{clave_arma}-{int(ahora * 1000)}",
          "tracking_id": tid,
          "categoria": "SEGURIDAD",
          "tipo_evento": "ARMA_EN_ESCENA",
          "origen_arma": origen,
          "modelo_arma": modelo_arma,
          "persona_candidata": candidato,
          "relacion_arma": "cerca_sin_confirmar" if candidato else None,
          "gesto_arma": None,
          "requiere_revision": True,
          "clase": etiqueta_arma,
          "tipo_arma": tipo_arma,
          "clases_detectadas": ["ARMA", etiqueta_arma],
          "confianza": confianza,
          "motivo": f"Posible {etiqueta_arma} en escena. Revisar evidencia. Porte sin confirmar | {contexto_operativo}",
          "prioridad": PRIORIDAD_ARMA,
          "inmediato": True,
          "pasajeros": len(personas),
          "policias": conteo_policias,
          "civiles": conteo_civiles,
          "policia_presente": conteo_policias > 0,
          "contexto_operativo": contexto_operativo,
          "con_casco": 0,
          "sin_casco": 0,
          "placa_visible": "N/A",
          "votos": 1,
          "coordenadas": [round(float(valor), 2) for valor in box],
      })

    asignaciones_casco = self._asignar_detecciones_casco_a_personas(
        personas, cascos, sin_cascos
    )
    estados_casco = {}
    self.traza_personas = [
        dict(id=f"P-{tid}" if tid >= 0 else None, caja=box, confianza=conf,
             asociacion=asignaciones_casco.get(i), nivel=nivel_confianza)
        for i,(tid,box,conf,rol,_) in enumerate(personas)]
    personas_sin_casco_confirmadas = set()
    personas_sin_casco_detectadas = set()
    personas_con_casco_detectadas = set()
    confianza_sin_casco_persona = {}
    confianza_estado_casco = {}
    for indice, (tid, _, _, rol, _) in enumerate(personas):
      if rol != "persona":
        continue
      observaciones = asignaciones_casco.get(
          indice, {"casco": [], "sin_casco": []}
      )
      detectado_con_casco = bool(observaciones["casco"])
      detectado_sin_casco = (
          bool(observaciones["sin_casco"]) and not detectado_con_casco
      )
      if detectado_con_casco:
        personas_con_casco_detectadas.add(indice)
        confianza_estado_casco[tid] = max(observaciones["casco"])
      elif detectado_sin_casco:
        personas_sin_casco_detectadas.add(indice)
        confianza_sin_casco_persona[indice] = max(
            observaciones["sin_casco"]
        )
        confianza_estado_casco[tid] = confianza_sin_casco_persona[indice]
      if tid == -1:
        continue
      estado_casco, confirmado = self._actualizar_estado_casco_persona(
          tid,
          detectado_sin_casco,
          detectado_con_casco,
      )
      estados_casco[tid] = estado_casco
      if detectado_con_casco or confirmado:
        self.experiment_hits.append(("casco", "CON CASCO" if detectado_con_casco else "SIN CASCO",
                                     f"P-{tid}", float(confianza_estado_casco[tid])))
      if confirmado:
        personas_sin_casco_confirmadas.add(tid)

    with self._lock_casco:
      self._ultimas_cajas_personas = [
          [int(valor) for valor in person_box]
          for _, person_box, _, rol, _ in personas
          if rol == "persona"
      ]

    motos_en_regla = 0
    motos_con_infraccion = 0
    personas_asociadas_a_moto = set()

    self.dataset_tracks = autos_dataset
    for track_id, moto_box, moto_conf in motos:
      indices_ocupantes_moto = {
          indice
          for indice, (_, person_box, _, _, _) in enumerate(personas)
          if self._esta_asociado_a_moto(person_box, moto_box)
      }
      count_pasajeros = len(indices_ocupantes_moto)
      personas_asociadas_a_moto.update(indices_ocupantes_moto)
      indices_personas_moto = {
          indice
          for indice in indices_ocupantes_moto
          if personas[indice][3] == "persona"
      }
      count_cascos = len(
          indices_personas_moto & personas_con_casco_detectadas
      )
      sin_casco_asociados = [
          confianza_sin_casco_persona[indice]
          for indice in indices_personas_moto
          if indice in personas_sin_casco_detectadas
      ]
      count_sin_casco_detectados = len(sin_casco_asociados)
      personas_casco_confirmadas_moto = {
          tid
          for tid in personas_sin_casco_confirmadas
          if any(
              person_tid == tid
              and self._esta_asociado_a_moto(person_box, moto_box)
              for person_tid, person_box, _, rol, _ in personas
              if rol == "persona"
          )
      }
      count_sin_casco_confirmados = len(personas_casco_confirmadas_moto)
      estado_casco_por_persona = []
      for indice in sorted(indices_personas_moto):
        track_id_persona = personas[indice][0]
        observaciones = asignaciones_casco.get(
            indice, {"casco": [], "sin_casco": []}
        )
        if indice in personas_con_casco_detectadas:
          estado = "CON CASCO"
          confianza_casco = max(observaciones["casco"])
        elif indice in personas_sin_casco_detectadas:
          estado = (
              "SIN CASCO CONFIRMADO"
              if track_id_persona in personas_sin_casco_confirmadas
              else "SIN CASCO PENDIENTE"
          )
          confianza_casco = confianza_sin_casco_persona[indice]
        else:
          estado = "SIN CLASIFICAR"
          confianza_casco = None
        estado_casco_por_persona.append({
            "tracking_id": (
                f"P-{track_id_persona}"
                if track_id_persona != -1
                else "P-SIN-ID"
            ),
            "estado": estado,
            "confianza": confianza_casco,
        })
      clases_detectadas = ["MOTO"]
      if count_pasajeros:
        clases_detectadas.append("PERSONA")
      if count_cascos:
        clases_detectadas.append("CASCO")
      if count_sin_casco_detectados:
        clases_detectadas.append("SIN CASCO")
      tiene_placa = any(
          self._esta_asociado_a_moto(pl, moto_box) for pl, _ in placas
      )

      # Revisión de #29: una segunda pasada solo propone recortes; nunca aumenta
      # el conteo base ni convierte una sospecha en ocupantes confirmados.
      mx1_raw, my1_raw, mx2_raw, my2_raw = map(float, moto_box)
      ancho_moto = max(1.0, mx2_raw-mx1_raw)
      alto_moto = max(1.0, my2_raw-my1_raw)
      parcial = (mx1_raw <= 2 or my1_raw <= 2 or mx2_raw >= w_frame-2 or my2_raw >= h_frame-2)
      indicio_multiple = parcial or (ancho_moto/alto_moto >= 1.15 and count_pasajeros < 2)
      recortes_occlusion = []
      estado_occlusion = None
      if indicio_multiple and count_pasajeros < 2:
        cx1, cy1, cx2, cy2 = max(0,int(mx1_raw)), max(0,int(my1_raw)), min(w_frame,int(mx2_raw)), min(h_frame,int(my2_raw))
        roi = frame_zoom[cy1:cy2,cx1:cx2]
        if roi.size:
          try:
            persona_ids = [i for i,c in self.clases_general.items() if c in {"persona","policia"}]
            segunda = self.model_general.predict(roi, conf=max(.15, min(umbrales["general"],.35)),
                                                 classes=persona_ids or None, imgsz=640,
                                                 device=self.device, verbose=False)[0]
            if segunda.boxes is not None:
              for box, cls, conf in zip(segunda.boxes.xyxy.cpu().numpy(),
                                         segunda.boxes.cls.cpu().numpy(),
                                         segunda.boxes.conf.cpu().numpy()):
                px1,py1,px2,py2 = map(float,box)
                if px2-px1 <= 1 or py2-py1 <= 1:
                  continue
                recortes_occlusion.append({
                    "roi": [round(cx1+px1,1),round(cy1+py1,1),round(cx1+px2,1),round(cy1+py2,1)],
                    "cabeza_casco": [round(cx1+px1,1),round(cy1+py1,1),
                                     round(cx1+px2,1),round(cy1+py1+(py2-py1)*.35,1)],
                    "confianza": round(float(conf),3),
                })
          except Exception as exc:
            print(f"[OCLUSIÓN #29] Segunda pasada no disponible: {type(exc).__name__}")
        estado_occlusion = "OCLUIDO" if parcial else "PARCIAL"
        print(f"[OCLUSIÓN #29] M-{track_id}: {estado_occlusion}; "
              f"{count_pasajeros} PAX base; {len(recortes_occlusion)} recorte(s) propuesto(s); no resuelto")

      motivos = []
      if count_sin_casco_confirmados > 0:
        motivos.append(f"Sin casco confirmado ({count_sin_casco_confirmados})")
      if count_pasajeros > MAX_PASAJEROS_MOTO:
        motivos.append(f"Exceso pasajeros ({count_pasajeros}/{MAX_PASAJEROS_MOTO})")

      clave_m = f"M-{track_id}"
      if track_id >= 0:
        sample = dict(box=moto_box, tipo_objeto="MOTO", confianza=float(moto_conf))
        if count_pasajeros:
          sample["ocupantes"] = int(count_pasajeros)
        if tiene_placa:
          sample["placa_detectada"] = "SI"
        sample["cascos_ocupantes"] = [
            item["estado"] if item["estado"] in ("CON CASCO","SIN CASCO CONFIRMADO") else "DESCONOCIDO"
            for item in estado_casco_por_persona
        ]
        self.dataset_tracks[clave_m] = sample
      es_infraccion = len(motivos) > 0
      if es_infraccion:
        motos_con_infraccion += 1
      elif (
          0 < count_pasajeros <= MAX_PASAJEROS_MOTO
          and count_cascos >= count_pasajeros
          and count_sin_casco_detectados == 0
      ):
        motos_en_regla += 1

      if track_id != -1:
        if es_infraccion:
          self.votos_infraccion[clave_m] += 1
        else:
          self.votos_infraccion[clave_m] = max(0, self.votos_infraccion[clave_m] - 1)

      confirmado_votos = self.votos_infraccion[clave_m] >= confirmacion["evento"]

      if track_id != -1:
        self._dibujar_estela_seguimiento(
            annotated_frame, clave_m, moto_box, COLOR_MOTO_BGR, es_moto=True
        )

      mx1, my1, mx2, my2 = map(int, moto_box)
      mx1 = max(0, min(mx1, w_frame - 1))
      mx2 = max(0, min(mx2, w_frame - 1))
      my1 = max(0, min(my1, h_frame - 1))
      my2 = max(0, min(my2, h_frame - 1))
      cv2.rectangle(
          annotated_frame, (mx1, my1), (mx2, my2), COLOR_MOTO_BGR, 2
      )
      self._dibujar_etiqueta_moto(
          annotated_frame,
          f"MOTO ({moto_conf:.0%}) | ID:{clave_m} · {count_pasajeros} PAX"
          + (f" · {estado_occlusion}" if estado_occlusion else ""),
          moto_box,
          COLOR_MOTO_BGR,
      )

      if track_id != -1 and confirmado_votos:
        conf_reporte = max(sin_casco_asociados) if sin_casco_asociados else moto_conf
        motivo_transito = " + ".join(motivos) or "Infraccion persistente"
        eventos_confirmados.append({
            "id": clave_m,
            "tracking_id": track_id,
            "categoria": "TRANSITO",
            "tipo_evento": "INFRACCION_MOTO",
            "clases_detectadas": clases_detectadas,
            "estado_casco_por_persona": estado_casco_por_persona,
            "confianza": conf_reporte,
            "motivo": f"{motivo_transito} | {contexto_operativo}",
            "prioridad": PRIORIDAD_TRANSITO,
            "inmediato": False,
            "pasajeros": count_pasajeros,
            "policias": conteo_policias,
            "civiles": conteo_civiles,
            "policia_presente": conteo_policias > 0,
            "contexto_operativo": contexto_operativo,
            "con_casco": count_cascos,
            "sin_casco": count_sin_casco_confirmados,
            "sin_casco_detectados": count_sin_casco_detectados,
            "placa_visible": "Sí" if tiene_placa else "No",
            "votos": self.votos_infraccion[clave_m],
            "estado_occlusion": estado_occlusion,
            "recortes_occlusion": recortes_occlusion,
            "coordenadas": [round(float(valor), 2) for valor in moto_box],
        })

    peleas_activas = 0
    if modo_pose and observaciones_pose:
      peleas_activas = sum(
          1
          for persistencia in self._detector_pelea_pose._persistencia.values()
          if persistencia >= self._detector_pelea_pose.min_frames_consecutivos
      )

    self._actualizar_conteos_escena(
        personas,
        motos,
        cascos,
        sin_cascos,
        armas_detectadas,
        movimientos_detectados,
        motos_en_regla,
        motos_con_infraccion,
        personas_asociadas_a_moto,
        peleas_activas=peleas_activas,
    )
    eventos_confirmados.sort(
        key=lambda evento: evento.get("prioridad", 0), reverse=True
    )
    if not modo_pose:
      self.anotar_estado_casco(annotated_frame, reutilizar_posiciones=True)
      self._dibujar_estados_casco_personas(
          annotated_frame, personas, estados_casco, confianza_estado_casco
      )
    if modo_pose:
      estados_pelea = (
          self._detector_pelea_pose.obtener_estado_ids()
          if DETECTAR_PELEA
          else {}
      )
      for pelea in eventos_pelea:
        for persona_id in pelea["ids_involucrados"]:
          track_id = int(persona_id.rsplit("-", 1)[1])
          estados_pelea[track_id] = "confirmada"
      personas_para_dibujar = [
          {
              "track_id": int(tid),
              "box": [float(valor) for valor in caja],
              "confianza": float(confianza),
          }
          for tid, caja, confianza, _, _ in personas
      ]
      for tid in caidas:
        estados_pelea.setdefault(tid, "caida")
      personas_para_dibujar, pose_visual, estados_pelea = self.pose_display.update(
          time.monotonic(), personas_para_dibujar, observaciones_pose, estados_pelea)
      dibujar_esqueleto_y_pelea(
          annotated_frame,
          pose_visual,
          eventos_pelea,
          etiquetas_ocupadas=self._etiquetas_ocupadas,
          color_esqueleto=COLOR_POSE_BGR,
          color_pelea=COLOR_PELEA_BGR,
          keypoint_confidence=POSE_KEYPOINT_CONFIDENCE,
          personas=personas_para_dibujar,
          estados_ids=estados_pelea,
          color_persona=COLOR_PERSONA_POSE_BGR,
          color_indicio=COLOR_PELEA_INDICIO_BGR,
          min_box_width=self._detector_pelea_pose.min_box_width,
          min_box_height=self._detector_pelea_pose.min_box_height,
          edge_margin=self._detector_pelea_pose.edge_margin,
      )
    for index,(tid,box,conf,role,_) in enumerate(personas):
      if tid < 0 or index in personas_asociadas_a_moto:
        continue
      sample = dict(box=box,tipo_objeto="PEATON",confianza=float(conf))
      if index in personas_con_casco_detectadas:
        sample["casco_peaton"]="SI"
      elif tid in personas_sin_casco_confirmadas:
        sample["casco_peaton"]="NO"
      self.dataset_tracks[f"P-{tid}"]=sample
    return annotated_frame, eventos_confirmados

