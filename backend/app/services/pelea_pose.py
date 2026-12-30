"""Detección temporal y dibujo de posibles peleas a partir de YOLO Pose.

Entrada esperada por ``DetectorPeleaPose.actualizar``:
    {
        track_id: {
            "box": [x1, y1, x2, y2],
            "keypoints": array/lista (17, 2) o (17, 3),
            "conf": array/lista opcional (17,),
        }
    }

Las coordenadas de cajas y keypoints deben estar en píxeles del mismo frame.
"""

from collections import defaultdict, deque
import math
import time

import numpy as np


class DetectorPeleaPose:
  """Detecta actividad brusca repetitiva entre personas próximas y rastreadas."""

  PUNTOS_BRAZOS = (5, 6, 7, 8, 9, 10)
  PUNTOS_MOVIMIENTO = (5, 6, 7, 8, 9, 10)
  PUNTOS_TORSO = (5, 6, 11, 12)
  CONEXIONES = (
      (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
      (5, 11), (6, 12), (11, 12), (11, 13), (13, 15),
      (12, 14), (14, 16),
  )

  def __init__(
      self,
      distancia_max_rel=0.35,
      velocidad_min=0.12,
      min_frames_consecutivos=3,
      cooldown_seg=20.0,
      window_frames=12,
      action_min_hits=4,
      keypoint_confidence=0.35,
      violence_confidence_min=0.35,
      min_box_width=28,
      min_box_height=48,
      edge_margin=2,
  ):
    self.distancia_max_rel = max(0.0, float(distancia_max_rel))
    self.velocidad_min = max(0.0, float(velocidad_min))
    self.min_frames_consecutivos = max(1, int(min_frames_consecutivos))
    self.cooldown_seg = max(0.0, float(cooldown_seg))
    self.window_frames = max(2, int(window_frames))
    self.action_min_hits = max(1, int(action_min_hits))
    self.keypoint_confidence = float(keypoint_confidence)
    self.violence_confidence_min = min(
        1.0, max(0.0, float(violence_confidence_min))
    )
    self.min_box_width = max(1.0, float(min_box_width))
    self.min_box_height = max(1.0, float(min_box_height))
    self.edge_margin = max(0.0, float(edge_margin))
    self._historial = defaultdict(lambda: deque(maxlen=self.window_frames))
    self._anterior = {}
    self._persistencia = defaultdict(int)
    self._cooldowns = {}
    self._secuencia_alertas = 0

  def obtener_estado_ids(self):
    estados = {}
    for par, persistencia in self._persistencia.items():
      if persistencia <= 0:
        continue
      estado = (
          "confirmada"
          if persistencia >= self.min_frames_consecutivos
          else "indicio"
      )
      for track_id in par:
        estado_actual = estados.get(track_id)
        if estado == "confirmada" or estado_actual is None:
          estados[track_id] = estado
    return estados

  @staticmethod
  def distancia_normalizada(caja_a, caja_b):
    """Distancia entre los bordes de dos cajas, normalizada por altura media."""
    ax1, ay1, ax2, ay2 = map(float, caja_a)
    bx1, by1, bx2, by2 = map(float, caja_b)
    altura_media = ((ay2 - ay1) + (by2 - by1)) / 2.0
    if altura_media <= 0:
      return float("inf")
    dx = max(0.0, max(ax1, bx1) - min(ax2, bx2))
    dy = max(0.0, max(ay1, by1) - min(ay2, by2))
    return math.hypot(dx, dy) / altura_media

  def _normalizar_persona(self, track_id, observacion, frame_shape):
    try:
      track_id = int(track_id)
      caja = np.asarray(observacion["box"], dtype=np.float32).reshape(-1)
      puntos = np.asarray(observacion["keypoints"], dtype=np.float32)
    except (KeyError, TypeError, ValueError, OverflowError):
      return None
    if track_id < 0 or caja.size != 4 or puntos.ndim != 2 or puntos.shape[1] < 2:
      return None
    if not np.isfinite(caja).all() or not np.isfinite(puntos[:, :2]).all():
      return None
    if len(puntos) <= max(self.PUNTOS_TORSO):
      return None

    conf = observacion.get("conf")
    if conf is None and puntos.shape[1] >= 3:
      confianzas = puntos[:, 2]
    elif conf is not None:
      try:
        confianzas = np.asarray(conf, dtype=np.float32).reshape(-1)
      except (TypeError, ValueError):
        return None
    else:
      confianzas = np.ones(len(puntos), dtype=np.float32)
    if len(confianzas) != len(puntos) or not np.isfinite(confianzas).all():
      return None

    alto_frame, ancho_frame = frame_shape[:2]
    x1, y1, x2, y2 = map(float, caja)
    ancho, alto = x2 - x1, y2 - y1
    if (
        ancho < max(self.min_box_width, ancho_frame * 0.035)
        or alto < max(self.min_box_height, alto_frame * 0.08)
        or x1 <= self.edge_margin or y1 <= self.edge_margin
        or x2 >= ancho_frame - self.edge_margin
        or y2 >= alto_frame - self.edge_margin
    ):
      return None

    validos = confianzas >= self.keypoint_confidence
    if (
        not validos[5] or not validos[6]
        or sum(bool(validos[i]) for i in self.PUNTOS_BRAZOS) < 4
    ):
      return None

    centro_x = (x1 + x2) / 2.0
    puntos_relativos = {
        indice: (
            float((puntos[indice, 0] - centro_x) / alto),
            float((puntos[indice, 1] - y1) / alto),
        )
        for indice in self.PUNTOS_MOVIMIENTO
        if validos[indice]
    }
    guardia = any(
        hombro in puntos_relativos
        and codo in puntos_relativos
        and muneca in puntos_relativos
        and puntos_relativos[muneca][1] <= puntos_relativos[hombro][1] + 0.08
        and puntos_relativos[codo][1] <= puntos_relativos[hombro][1] + 0.22
        for hombro, codo, muneca in ((5, 7, 9), (6, 8, 10))
    )
    angulo_torso = None
    if all(validos[i] for i in self.PUNTOS_TORSO):
      hombros = (puntos[5, :2] + puntos[6, :2]) / 2.0
      caderas = (puntos[11, :2] + puntos[12, :2]) / 2.0
      vector = caderas - hombros
      angulo_torso = math.degrees(math.atan2(float(vector[0]), float(vector[1])))

    return {
        "box": [x1, y1, x2, y2],
        "keypoints": puntos[:, :2].copy(),
        "conf": confianzas.copy(),
        "points": puntos_relativos,
        "angle": angulo_torso,
        "guardia": guardia,
        "caida": angulo_torso is not None and abs(angulo_torso) >= 55.0,
    }

  def _registrar_movimiento(self, track_id, actual):
    anterior = self._anterior.get(track_id)
    movimiento = False
    inversion = False
    cambio_postura = False
    caida_brusca = False
    if anterior is not None:
      for indice, punto in actual["points"].items():
        previo = anterior["points"].get(indice)
        if previo is None:
          continue
        dx, dy = punto[0] - previo[0], punto[1] - previo[1]
        velocidad = math.hypot(dx, dy)
        if velocidad < self.velocidad_min:
          continue
        movimiento = True
        velocidad_previa = anterior["velocities"].get(indice)
        if velocidad_previa is not None:
          magnitud_previa = math.hypot(*velocidad_previa)
          producto = dx * velocidad_previa[0] + dy * velocidad_previa[1]
          if (
              magnitud_previa >= self.velocidad_min * 0.5
              and producto < -0.25 * velocidad * magnitud_previa
          ):
            inversion = True
      if actual["angle"] is not None and anterior["angle"] is not None:
        diferencia = abs(
            (actual["angle"] - anterior["angle"] + 180.0) % 360.0 - 180.0
        )
        cambio_postura = diferencia >= 30.0
      caida_brusca = actual["caida"] and not anterior["caida"]

    velocidades = {}
    if anterior is not None:
      for indice, punto in actual["points"].items():
        previo = anterior["points"].get(indice)
        if previo is not None:
          velocidades[indice] = (punto[0] - previo[0], punto[1] - previo[1])
    self._anterior[track_id] = {
        "points": actual["points"],
        "angle": actual["angle"],
        "velocities": velocidades,
    }
    self._historial[track_id].append({
        "movimiento": movimiento,
        "inversion": inversion,
        "postura": cambio_postura,
        "guardia": actual["guardia"],
        "caida_brusca": caida_brusca,
    })

  def actualizar(
      self, personas, frame_shape, ahora=None, confianza_violencia=0.0
  ):
    """Actualiza el estado temporal y devuelve eventos PELEA recién confirmados.

    ``personas`` acepta un mapping ``track_id -> observacion`` o una secuencia
    de diccionarios con las claves ``track_id``, ``box``, ``keypoints`` y
    opcionalmente ``conf``.
    """
    ahora = time.monotonic() if ahora is None else float(ahora)
    confianza_violencia = min(1.0, max(0.0, float(confianza_violencia)))
    for par, ultima in list(self._cooldowns.items()):
      if ahora - ultima >= self.cooldown_seg:
        self._cooldowns.pop(par, None)
    if hasattr(personas, "items"):
      entradas = personas.items()
    else:
      entradas = (
          (persona.get("track_id", -1), persona)
          for persona in personas
          if isinstance(persona, dict)
      )

    validas = {}
    for track_id, observacion in entradas:
      if isinstance(observacion, dict):
        persona = self._normalizar_persona(track_id, observacion, frame_shape)
        if persona is not None:
          validas[int(track_id)] = persona

    activos = set(validas)
    for track_id in list(self._historial):
      if track_id not in activos:
        self._historial.pop(track_id, None)
        self._anterior.pop(track_id, None)
    for track_id, persona in validas.items():
      self._registrar_movimiento(track_id, persona)

    candidatos = set()
    ids = sorted(validas)
    for indice, id_a in enumerate(ids):
      for id_b in ids[indice + 1:]:
        if self.distancia_normalizada(
            validas[id_a]["box"], validas[id_b]["box"]
        ) <= self.distancia_max_rel:
          candidatos.add((id_a, id_b))

    eventos = []
    for par in set(self._persistencia) | candidatos:
      if par not in candidatos:
        self._persistencia.pop(par, None)
        continue
      muestras = [self._historial[track_id] for track_id in par]
      hits_movimiento = sum(
          sum(muestra["movimiento"] for muestra in ventana)
          for ventana in muestras
      )
      hits_inversion = sum(
          sum(muestra["inversion"] for muestra in ventana)
          for ventana in muestras
      )
      hits_postura = sum(
          sum(muestra["postura"] for muestra in ventana)
          for ventana in muestras
      )
      hits_guardia = sum(
          sum(muestra["guardia"] for muestra in ventana)
          for ventana in muestras
      )
      hits_caida = sum(
          sum(muestra["caida_brusca"] for muestra in ventana)
          for ventana in muestras
      )
      accion_cinematica = (
          hits_movimiento >= self.action_min_hits and hits_inversion >= 1
      ) or hits_postura >= max(2, self.action_min_hits) or (
          hits_guardia >= 2 and hits_movimiento >= 1
      ) or (hits_caida >= 1 and hits_movimiento >= 1)
      accion_apoyada_por_modelo = (
          confianza_violencia >= self.violence_confidence_min
          and (
              hits_movimiento >= 1
              or hits_guardia >= 1
              or hits_postura >= 1
              or hits_caida >= 1
          )
      )
      # Count distinct moving frames, never two people as two time samples.
      # Keypoints are relative to each person's bounding box.
      recientes = list(zip(*muestras))
      actividad = [a["movimiento"] or b["movimiento"] for a, b in recientes]
      sostenida = actividad[-1] and sum(actividad) >= max(2, self.action_min_hits)
      if not sostenida or not (accion_cinematica or accion_apoyada_por_modelo):
        self._persistencia[par] = 0
        continue

      self._persistencia[par] += 1
      if self._persistencia[par] < self.min_frames_consecutivos:
        continue
      if ahora - self._cooldowns.get(par, float("-inf")) < self.cooldown_seg:
        continue

      self._cooldowns[par] = ahora
      self._secuencia_alertas += 1
      cajas = [validas[track_id]["box"] for track_id in par]
      coordenadas = [
          min(caja[0] for caja in cajas),
          min(caja[1] for caja in cajas),
          max(caja[2] for caja in cajas),
          max(caja[3] for caja in cajas),
      ]
      persistencia = self._persistencia[par]
      confianza = min(
          0.99,
          max(
              0.60
              + 0.10 * min(
                  1.0, hits_movimiento / (2 * self.action_min_hits)
              )
              + 0.10 * min(1.0, hits_inversion / 2.0)
              + 0.10 * min(
                  1.0, persistencia / (2 * self.min_frames_consecutivos)
              ),
              0.50 + 0.45 * confianza_violencia,
          ),
      )
      eventos.append({
          "id": (
              "PELEA-"
              + "-".join(f"P-{track_id}" for track_id in par)
              + f"-{self._secuencia_alertas}"
          ),
          "tipo_evento": "PELEA",
          "ids_involucrados": [f"P-{track_id}" for track_id in par],
          "confianza": confianza,
          "persistencia_frames": persistencia,
          "persistencia_requerida": self.min_frames_consecutivos,
          "pose_action_hits": (
              hits_movimiento + hits_postura + hits_guardia + hits_caida
          ),
          "motion_reversals": hits_inversion,
          "violence_confidence": confianza_violencia,
          "violence_model_confirmed": accion_apoyada_por_modelo,
          "distancia_normalizada": self.distancia_normalizada(*cajas),
          "coordenadas": [round(float(valor), 2) for valor in coordenadas],
      })
    return eventos


class PoseDisplay:
  """Per-camera display filter. Never feed smoothed values to event logic."""
  def __init__(self):
    self.history = {}

  def update(self, now, people, observations, states):
    boxes, points, labels = [], {}, {}
    self.history = {k:v for k,v in self.history.items() if 0 <= now-v[0] < .45}
    for person in people:
      tid = person["track_id"]
      box = np.array(person["box"], dtype=float)
      obs = dict(observations.get(tid, {}))
      xy = np.array(obs.get("keypoints", []), dtype=float)
      state = states.get(tid, "normal")
      until = now + .32
      old = self.history.get(tid)
      if old and np.max(np.abs(old[1]-box)) < max(30, (box[3]-box[1])*.55):
        alpha = min(.9, max(.45, 1-np.exp(-(now-old[0])/.07)))
        box = alpha*box + (1-alpha)*old[1]
        if xy.ndim == 2 and old[2].shape == xy.shape:
          good = (xy[:,:2]>0).all(1) & (old[2][:,:2]>0).all(1)
          xy[good,:2] = alpha*xy[good,:2] + (1-alpha)*old[2][good,:2]
        if now < old[4] and (state == "normal" or
                              (old[3] == "confirmada" and state == "indicio")):
          state, until = old[3], old[4]
      if tid >= 0:
        self.history[tid] = (now, box, xy, state, until)
        labels[tid] = state
      boxes.append(dict(person, box=box.tolist()))
      if obs:
        points[tid] = dict(obs, box=box.tolist(), keypoints=xy)
    return boxes, points, labels


def dibujar_esqueleto_y_pelea(
    frame,
    observaciones,
    eventos_pelea=(),
    etiquetas_ocupadas=None,
    color_esqueleto=(255, 200, 0),
    color_pelea=(0, 80, 255),
    keypoint_confidence=0.35,
    personas=(),
    estados_ids=None,
    color_persona=(255, 255, 0),
    color_indicio=(0, 165, 255),
    min_box_width=28,
    min_box_height=48,
    edge_margin=2,
):
  """Dibuja personas rastreadas, pose y estado de pelea sin solapar etiquetas.

  ``etiquetas_ocupadas`` es una lista opcional de rectángulos ``(x1,y1,x2,y2)``
  que se actualiza con las etiquetas dibujadas.
  """
  import cv2

  if etiquetas_ocupadas is None:
    etiquetas_ocupadas = []
  if estados_ids is None:
    estados_ids = {}
  alto, ancho = frame.shape[:2]
  ancho_minimo = max(float(min_box_width), ancho * 0.035)
  alto_minimo = max(float(min_box_height), alto * 0.08)

  def caja_visible(caja):
    try:
      x1, y1, x2, y2 = map(float, caja)
    except (TypeError, ValueError):
      return None
    if not np.isfinite((x1, y1, x2, y2)).all():
      return None
    if (
        x2 - x1 < ancho_minimo
        or y2 - y1 < alto_minimo
        or x1 <= edge_margin
        or y1 <= edge_margin
        or x2 >= ancho - edge_margin
        or y2 >= alto - edge_margin
    ):
      return None
    return (
        max(0, min(ancho - 1, int(x1))),
        max(0, min(alto - 1, int(y1))),
        max(0, min(ancho - 1, int(x2))),
        max(0, min(alto - 1, int(y2))),
    )

  personas_render = {}
  for indice_persona, persona in enumerate(personas):
    if not isinstance(persona, dict):
      continue
    try:
      track_id = int(persona.get("track_id", -1))
      caja = np.asarray(persona["box"], dtype=np.float32).reshape(-1)
      confianza = float(persona.get("confianza", 0.0))
    except (KeyError, TypeError, ValueError, OverflowError):
      continue
    if caja.size != 4 or not np.isfinite(caja).all():
      continue
    if caja_visible(caja) is None:
      continue
    render_id = track_id if track_id >= 0 else -(indice_persona + 1)
    personas_render[render_id] = (caja.tolist(), confianza)

  for track_id, observacion in observaciones.items():
    if not isinstance(observacion, dict) or track_id in personas_render:
      continue
    try:
      caja = np.asarray(observacion["box"], dtype=np.float32).reshape(-1)
    except (KeyError, TypeError, ValueError):
      continue
    if (
        caja.size == 4
        and np.isfinite(caja).all()
        and caja_visible(caja) is not None
    ):
      personas_render[int(track_id)] = (caja.tolist(), 0.0)

  estados = {}
  for track_id, estado in estados_ids.items():
    try:
      estados[int(track_id)] = str(estado)
    except (TypeError, ValueError):
      continue
  for evento in eventos_pelea:
    for persona_id in evento.get("ids_involucrados", []):
      try:
        track_id = int(str(persona_id).rsplit("-", 1)[1])
      except (IndexError, ValueError):
        continue
      estados[track_id] = "confirmada"

  cajas_personas = {}
  for track_id, (caja, _) in personas_render.items():
    caja_recortada = caja_visible(caja)
    if caja_recortada is not None:
      cajas_personas[track_id] = caja_recortada

  for track_id, observacion in observaciones.items():
    if not isinstance(observacion, dict) or int(track_id) not in personas_render:
      continue
    try:
      puntos = np.asarray(observacion["keypoints"], dtype=np.float32)
      conf = observacion.get("conf")
      if conf is None and puntos.ndim == 2 and puntos.shape[1] >= 3:
        confianzas = puntos[:, 2]
      elif conf is None:
        confianzas = np.ones(len(puntos), dtype=np.float32)
      else:
        confianzas = np.asarray(conf, dtype=np.float32).reshape(-1)
    except (KeyError, TypeError, ValueError):
      continue
    if puntos.ndim != 2 or puntos.shape[1] < 2 or len(confianzas) != len(puntos):
      continue

    estado = estados.get(int(track_id))
    color = (
        color_pelea if estado == "confirmada"
        else color_indicio if estado in ("indicio","caida")
        else color_esqueleto
    )
    for inicio, fin in DetectorPeleaPose.CONEXIONES:
      if (
          fin >= len(puntos)
          or confianzas[inicio] < keypoint_confidence
          or confianzas[fin] < keypoint_confidence
      ):
        continue
      if not (
          np.isfinite(puntos[inicio, :2]).all()
          and np.isfinite(puntos[fin, :2]).all()
      ):
        continue
      p1 = tuple(int(valor) for valor in puntos[inicio, :2])
      p2 = tuple(int(valor) for valor in puntos[fin, :2])
      if (
          0 <= p1[0] < ancho and 0 <= p1[1] < alto
          and 0 <= p2[0] < ancho and 0 <= p2[1] < alto
      ):
        cv2.line(frame, p1, p2, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.line(frame, p1, p2, color, 3, cv2.LINE_AA)
    for indice, punto in enumerate(puntos):
      if (
          indice >= len(confianzas)
          or confianzas[indice] < keypoint_confidence
          or not np.isfinite(punto[:2]).all()
      ):
        continue
      x, y = int(punto[0]), int(punto[1])
      if 0 <= x < ancho and 0 <= y < alto:
        cv2.circle(frame, (x, y), 6, (0, 0, 0), -1, cv2.LINE_AA)
        cv2.circle(frame, (x, y), 4, color, -1, cv2.LINE_AA)
        cv2.circle(frame, (x, y), 1, (255, 255, 255), -1, cv2.LINE_AA)

  def se_solapa(rect_a, rect_b):
    return (
        rect_a[0] < rect_b[2] and rect_a[2] > rect_b[0]
        and rect_a[1] < rect_b[3] and rect_a[3] > rect_b[1]
    )

  def preparar_texto(opciones, escala_base, grosor):
    for texto in opciones:
      escala = escala_base
      while escala >= 0.14:
        (texto_w, texto_h), base = cv2.getTextSize(
            texto, cv2.FONT_HERSHEY_SIMPLEX, escala, grosor
        )
        if (
            texto_w + 8 <= ancho - 4
            and texto_h + base + 6 <= alto - 2
        ):
          return texto, escala, texto_w, texto_h, base
        escala = round(escala - 0.04, 2)
    texto = opciones[-1][:1] or "!"
    escala = 0.14
    (texto_w, texto_h), base = cv2.getTextSize(
        texto, cv2.FONT_HERSHEY_SIMPLEX, escala, grosor
    )
    return texto, escala, texto_w, texto_h, base

  for track_id, (caja, _) in personas_render.items():
    if track_id not in cajas_personas:
      continue
    x1, y1, x2, y2 = cajas_personas[track_id]
    estado = estados.get(track_id)
    color = (
        color_pelea if estado == "confirmada"
        else color_indicio if estado in ("indicio","caida")
        else color_persona
    )
    grosor = 3 if estado == "confirmada" else 2
    cv2.rectangle(
        frame, (x1, y1), (x2, y2), (0, 0, 0), grosor + 2, cv2.LINE_AA
    )
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, grosor, cv2.LINE_AA)

  def prioridad_etiqueta(item):
    estado = estados.get(item[0])
    return 0 if estado == "confirmada" else 1 if estado == "indicio" else 2

  personas_ordenadas = sorted(personas_render.items(), key=prioridad_etiqueta)
  for track_id, _ in personas_ordenadas:
    if track_id not in cajas_personas:
      continue
    x1, y1, x2, y2 = cajas_personas[track_id]
    estado = estados.get(track_id)
    id_texto = f"ID:P-{track_id}" if track_id >= 0 else "ID:--"
    label = {"confirmada":"Requiere revision", "indicio":"Indicio cinematico",
             "caida":"Caida"}.get(estado, "Normal")
    opciones_texto = (f"{id_texto} | {label}", id_texto, "P")
    etiqueta, escala, texto_w, texto_h, base = preparar_texto(
        opciones_texto, 0.42, 1
    )
    posiciones = (
        (x1, y1 - base - 5),
        (x2 + 5, y1 + texto_h + 4),
        (x1 - texto_w - 8, y1 + texto_h + 4),
        (x1, y2 + texto_h + base + 5),
    )
    etiqueta_rect = None
    posicion_texto = None
    for x, y in posiciones:
      max_x = max(2, ancho - texto_w - 10)
      max_y = max(texto_h + 5, alto - base - 3)
      x = max(2, min(max_x, x))
      y = max(texto_h + 5, min(max_y, y))
      rect = (x, y - texto_h - 4, x + texto_w + 8, y + base + 2)
      if rect[0] < 0 or rect[1] < 0 or rect[2] > ancho or rect[3] > alto:
        continue
      if any(se_solapa(rect, caja) for caja in cajas_personas.values()):
        continue
      if any(se_solapa(rect, ocupado) for ocupado in etiquetas_ocupadas):
        continue
      etiqueta_rect = rect
      posicion_texto = (x + 4, y - 2)
      break

    if etiqueta_rect is None:
      x = max(2, min(max(2, ancho - texto_w - 10), x1 + 3))
      y = max(
          texto_h + 5,
          min(alto - base - 3, y1 + texto_h + 7),
      )
      rect = (x, y - texto_h - 4, x + texto_w + 8, y + base + 2)
      rect = (
          max(0, rect[0]),
          max(0, rect[1]),
          min(ancho, rect[2]),
          min(alto, rect[3]),
      )
      if any(se_solapa(rect, ocupado) for ocupado in etiquetas_ocupadas):
        continue
      if any(
          otro_id != track_id and se_solapa(rect, otra_caja)
          for otro_id, otra_caja in cajas_personas.items()
      ):
        continue
      etiqueta_rect = rect
      posicion_texto = (x + 4, y - 2)

    color = (
        color_pelea if estado == "confirmada"
        else color_indicio if estado in ("indicio","caida")
        else color_persona
    )
    cv2.rectangle(
        frame,
        (etiqueta_rect[0], etiqueta_rect[1]),
        (etiqueta_rect[2] - 1, etiqueta_rect[3] - 1),
        color,
        -1,
    )
    cv2.putText(
        frame, etiqueta, posicion_texto, cv2.FONT_HERSHEY_SIMPLEX,
        escala, (255, 255, 255), 1, cv2.LINE_AA,
    )
    etiquetas_ocupadas.append(etiqueta_rect)

  if any(v in ("confirmada","caida","indicio") for v in estados.values()):
    text = "Pose | Revision humana"
    for x in (8, ancho-184):
      rect = (x, alto-32, x+176, alto-7)
      if x >= 0 and alto >= 32 and not any(se_solapa(rect, r) for r in
              [*cajas_personas.values(), *etiquetas_ocupadas]):
        cv2.rectangle(frame, rect[:2], rect[2:], (42,23,15), -1)
        cv2.putText(frame,text,(x+7,alto-15),cv2.FONT_HERSHEY_SIMPLEX,
                    .43,(235,240,245),1,cv2.LINE_AA)
        break
  return frame
