import os
os.environ.update(PMV_ISOLATED_TEST='1',TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',GEMINI_API_KEY='')
import hashlib
import json
import os
import tempfile
import unittest
from collections import defaultdict, deque
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from app.core import config
from app.services import detector
import diagnosticar_modelo_casco
from app.services import notificador
from app.services.detector import DetectorVial, EvaluadorPelea
from entrenar_modelo_casco import resolver_indices_casco, resolver_pesos_base
from app.services.reportero import ReporteroIA


class DetectorHelperTests(unittest.TestCase):
  def test_solo_base_o_pose_sin_pesos_opcionales(self):
    with (
        patch.object(detector, "MODELO_ESPECIAL_PATH", ""),
        patch.object(detector, "MODELO_CASCO_PATH", ""),
        patch.object(detector, "MODELO_ARMAS_PATH", ""),
        patch.object(detector, "MODELO_VIOLENCIA_PATH", ""),
        patch.object(detector, "USAR_YOLO_WORLD_RESPALDO", False),
        patch.object(detector, "YOLOWorld") as world,
        patch.object(detector, "YOLO", return_value=SimpleNamespace(names={0: "person"})) as load,
        patch("builtins.print"),
    ):
      for pose, expected in [(False, detector.MODELO_GENERAL_PATH), (True, detector.MODELO_POSE_PATH)]:
        load.reset_mock()
        motor = DetectorVial(pose=pose)
        self.assertIsNone(motor.model_especial)
        self.assertIsNone(motor.model_casco)
        self.assertIsNone(motor.model_armas)
        self.assertIsNone(motor._cargar_modelo_violencia())
        load.assert_called_once_with(expected)
      world.assert_not_called()

  def test_contador_casco_no_se_dibuja_en_video(self):
      for pose in (False, True):
          for total in (0, 7):
              with self.subTest(pose=pose, total=total):
                  motor = SimpleNamespace(
                      get_modo_pose=Mock(return_value=pose),
                      personas_sin_casco_unicas=total,
                      _dibujar_etiqueta_lineas=Mock(),
                      _lock_casco=threading.Lock(),
                      _ultimas_cajas_personas=[],
                  )
                  frame = np.zeros((360, 640, 3), dtype=np.uint8)
                  detector.DetectorVial.anotar_estado_casco(motor, frame)
                  motor._dibujar_etiqueta_lineas.assert_not_called()
                  self.assertFalse(frame.any())
                  self.assertEqual(motor.personas_sin_casco_unicas, total)


  def setUp(self):
    self.detector = DetectorVial.__new__(DetectorVial)
    self.detector._lock_modo_pose = threading.Lock()
    self.detector._modo_pose_activo = False
    self.detector._pose_generacion = 0
    self.detector._detector_pelea_pose = Mock()
    self.detector._pose_reset_pendiente = False
    self.detector._ventana_postura = defaultdict(
        lambda: deque(maxlen=detector.POSE_WINDOW_FRAMES)
    )
    self.detector._lock_casco = threading.RLock()
    self.detector._sesion_casco = 0
    self.detector._ids_sin_casco_contados = set()
    self.detector._votos_sin_casco_persona = defaultdict(
        lambda: deque(maxlen=detector.N_CONFIRMAR)
    )
    self.detector._votos_sin_casco_moto = defaultdict(
        lambda: deque(maxlen=detector.N_CONFIRMAR)
    )
    self.detector._ultimas_cajas_personas = []

  def test_motorcycle_association_uses_box_relative_distance(self):
    moto = [100, 100, 200, 200]
    close_helmet = [130, 80, 150, 100]
    distant_person = [280, 80, 300, 100]

    self.assertTrue(self.detector._esta_asociado_a_moto(close_helmet, moto))
    self.assertFalse(self.detector._esta_asociado_a_moto(distant_person, moto))

  def test_roi_filters_centers_and_empty_roi_accepts_all(self):
    box_inside = [40, 40, 60, 60]
    box_outside = [80, 80, 95, 95]
    with patch.object(
        detector,
        "zones", Mock(get=lambda:
        [{"name": "central", "points": [(0.1, 0.1), (0.7, 0.1), (0.7, 0.7), (0.1, 0.7)]}]),
    ):
      self.assertTrue(self.detector._centro_en_roi(box_inside, 100, 100))
      self.assertFalse(self.detector._centro_en_roi(box_outside, 100, 100))

    with patch.object(detector, "zones", Mock(get=lambda: [])):
      self.assertTrue(self.detector._centro_en_roi(box_outside, 100, 100))

  def test_unhelmeted_track_is_counted_once_after_consecutive_confirmation(self):
    for _ in range(detector.N_CONFIRMAR - 1):
      status, confirmed = self.detector._actualizar_estado_casco_persona(
          31, True, False
      )
      self.assertEqual(status, "sin_casco_pendiente")
      self.assertFalse(confirmed)
      self.assertEqual(self.detector.personas_sin_casco_unicas, 0)

    status, confirmed = self.detector._actualizar_estado_casco_persona(
        31, True, False
    )
    self.assertEqual(status, "sin_casco_confirmado")
    self.assertTrue(confirmed)

    self.detector._actualizar_estado_casco_persona(31, True, False)
    self.assertEqual(self.detector.personas_sin_casco_unicas, 1)

  def test_clear_helmet_observation_resets_consecutive_confirmation(self):
    track_id = 32
    for _ in range(detector.N_CONFIRMAR - 1):
      self.detector._actualizar_estado_casco_persona(track_id, True, False)

    self.detector._actualizar_estado_casco_persona(track_id, False, True)
    for _ in range(detector.N_CONFIRMAR - 1):
      _, confirmed = self.detector._actualizar_estado_casco_persona(
          track_id, True, False
      )
      self.assertFalse(confirmed)
    self.assertEqual(self.detector.personas_sin_casco_unicas, 0)

    _, confirmed = self.detector._actualizar_estado_casco_persona(
        track_id, True, False
    )
    self.assertTrue(confirmed)

  def test_head_association_and_training_yaml_class_aliases(self):
    person = [100, 100, 200, 400]
    head_detection = [130, 110, 170, 160]
    distant_detection = [250, 110, 280, 160]
    self.assertTrue(DetectorVial._esta_asociado_a_cabeza(head_detection, person))
    self.assertFalse(DetectorVial._esta_asociado_a_cabeza(distant_detection, person))
    self.assertEqual(
        resolver_indices_casco(["no_helmet", "helmet"]),
        {"helmet": 1, "no_helmet": 0},
    )

  def test_world_unhelmeted_box_requires_person_association(self):
    person = (7, [100, 100, 200, 400], 0.9, "persona", [])

    self.assertIsNone(
        self.detector._normalizar_caja_sin_casco_world(
            [400, 40, 450, 90], [person]
        )
    )
    normalized = self.detector._normalizar_caja_sin_casco_world(
        [130, 110, 170, 150], [person]
    )
    self.assertEqual(normalized, [112.0, 100, 188.0, 202.0])

  def test_helmet_overlay_is_associated_and_uses_class_confidence_id_order(self):
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    personas = [(7, [100, 20, 200, 220], 0.91, "persona", [])]

    with patch.object(self.detector, "_dibujar_etiqueta_lineas") as draw_label:
      self.detector._dibujar_estados_casco_personas(
          frame, personas, {7: "casco"}, {7: 0.94}
      )

    draw_label.assert_called_once()
    self.assertEqual(
        draw_label.call_args.args[1],
        ["CON CASCO (94%) | ID:P-7"],
    )
    self.assertNotIn("WORLD", draw_label.call_args.args[1][0])

  def test_training_uses_yolo11n_when_yolo26n_weight_is_missing(self):
    with tempfile.TemporaryDirectory() as temporary_directory:
      root = Path(temporary_directory)
      (root / "yolo11n.pt").touch()
      with patch("entrenar_modelo_casco.ROOT", root):
        self.assertEqual(resolver_pesos_base(), str(root / "yolo11n.pt"))

  def test_model_diagnostic_counts_detections_using_model_names(self):
    resultado = Mock()
    resultado.boxes.cls.tolist.return_value = [0.0, 1.0, 1.0]
    resultado.boxes.conf.tolist.return_value = [0.91, 0.72, 0.68]

    conteos, confianzas = diagnosticar_modelo_casco.resumir_detecciones(
        resultado,
        {0: "helmet", 1: "no-helmet", 2: "numberplate"},
    )

    self.assertEqual(conteos, {"helmet": 1, "no-helmet": 2})
    self.assertEqual(confianzas, {"helmet": 0.91, "no-helmet": 0.72})

  def test_detector_uses_separate_helmet_checkpoint_and_keeps_special_model(self):
    modelos = [Mock(), Mock(), Mock(), Mock()]
    for model in modelos: model.task = "detect"
    modelos[0].names = {0: "person", 3: "motorcycle"}
    modelos[1].names = {0: "numberplate"}
    modelos[2].names = {0: "helmet", 1: "no-helmet"}
    modelos[3].names = {0: "gun", 1: "knife"}
    with (
        patch("app.core.config.checkpoint_info", return_value={"sha256":"a"*64}),
        patch.object(detector, "MODELO_GENERAL_PATH", "general.pt"),
        patch.object(detector, "MODELO_ESPECIAL_PATH", "legacy-special.pt"),
        patch.object(detector, "MODELO_CASCO_PATH", "helmet-only.pt"),
        patch.object(detector, "MODELO_ARMAS_PATH", "arms-only.pt"),
        patch.object(
            detector.os.path,
            "isfile",
            side_effect=lambda path: path in {
                "legacy-special.pt",
                "helmet-only.pt",
                "arms-only.pt",
            },
        ),
        patch.object(detector, "MODO_POSE_ACTIVO", False),
        patch.object(detector, "YOLO", side_effect=modelos) as yolo,
        patch.object(detector, "USAR_YOLO_WORLD_RESPALDO", True),
        patch.object(detector, "YOLOWorld") as world,
        patch("builtins.print"),
    ):
      instance = DetectorVial(experimental=True)

    self.assertIs(instance.model_especial, modelos[1])
    self.assertIs(instance.model_casco, modelos[2])
    self.assertIs(instance.model_armas, modelos[3])
    self.assertIsNone(instance.model_world)
    world.assert_not_called()
    self.assertEqual(
        [llamada.args[0] for llamada in yolo.call_args_list],
        [
            "general.pt",
            "legacy-special.pt",
            "helmet-only.pt",
            "arms-only.pt",
        ],
    )

  def test_world_fallback_loads_requested_helmet_and_weapon_classes(self):
    general = Mock()
    general.names = {0: "person", 1: "motorcycle"}
    world_model = Mock()
    world_model.names = {
        0: "helmet",
        1: "person without helmet",
        2: "gun",
        3: "knife",
        4: "weapon",
    }
    with (
        patch.object(detector, "MODELO_GENERAL_PATH", "general.pt"),
        patch.object(detector, "MODELO_ESPECIAL_PATH", ""),
        patch.object(detector, "MODELO_CASCO_PATH", ""),
        patch.object(detector, "MODELO_ARMAS_PATH", ""),
        patch.object(detector, "MODO_POSE_ACTIVO", False),
        patch.object(detector, "YOLO", return_value=general),
        patch.object(detector, "YOLOWorld", return_value=world_model) as world,
        patch.object(detector, "USAR_YOLO_WORLD_RESPALDO", True),
        patch("builtins.print"),
    ):
      instance = DetectorVial()

    self.assertIs(instance.model_world, world_model)
    self.assertEqual(
        world.call_args.args,
        (detector.MODELO_YOLO_WORLD_PATH,),
    )
    classes = list(config.YOLO_WORLD_CLASES_CASCO)
    classes.extend(config.YOLO_WORLD_CLASES_ARMAS_FUEGO)
    classes.extend(config.YOLO_WORLD_CLASES_ARMAS_BLANCAS)
    classes.extend(config.YOLO_WORLD_CLASES_ARMA_GENERICAS)
    world_model.set_classes.assert_called_once_with(list(dict.fromkeys(classes)))
    self.assertEqual(
        instance.clases_world,
        {
            0: "casco",
            1: "sin_casco",
            2: "arma_fuego",
            3: "arma_blanca",
            4: "arma",
        },
    )

  def test_weapon_threshold_is_independent_of_confidence_preset(self):
    detector_instance = self.detector
    detector_instance._lock_nivel_confianza = threading.Lock()
    detector_instance.nivel_confianza = 3

    with patch.object(detector, "UMBRAL_ARMAS", 0.71):
      settings = detector_instance.obtener_configuracion_confianza()

    self.assertEqual(settings["umbrales"]["arma"], 0.71)

  def test_world_weapon_thresholds_accept_knife_but_reject_uncertain_firearms(self):
    self.assertTrue(DetectorVial._aceptar_arma_world("arma_blanca", 0.026))
    self.assertFalse(DetectorVial._aceptar_arma_world("arma_blanca", 0.019))
    self.assertFalse(DetectorVial._aceptar_arma_world("arma_fuego", 0.013))
    self.assertFalse(DetectorVial._aceptar_arma_world("arma_fuego", 0.055))
    self.assertTrue(DetectorVial._aceptar_arma_world("arma_fuego", 0.07))

  def test_arma_candidato_unico_no_implica_gesto(self):
    candidato = detector.DetectorVial._candidato_arma
    persona = (898, [0,0,100,200], .55, "persona", [])
    self.assertEqual(candidato([20,30,40,45], [persona]), "P-898")
    self.assertIsNone(candidato([20,30,40,45], [persona, (2,*persona[1:])]))
    self.assertIsNone(candidato([20,30,40,45], [(-1,*persona[1:])]))
    self.assertIsNone(candidato([120,30,140,45], [persona]))

  def test_weapon_detection_emits_immediate_critical_priority_event(self):
    general_boxes = Mock()
    general_boxes.xyxy.cpu.return_value.numpy.return_value = np.empty((0, 4))
    general_boxes.cls.cpu.return_value.numpy.return_value = np.empty((0,))
    general_boxes.conf.cpu.return_value.numpy.return_value = np.empty((0,))
    general_boxes.id = None
    weapon_boxes = Mock()
    weapon_boxes.xyxy.cpu.return_value.numpy.return_value = np.array(
        [[10, 12, 30, 45]], dtype=float
    )
    weapon_boxes.cls.cpu.return_value.numpy.return_value = np.array([0])
    weapon_boxes.conf.cpu.return_value.numpy.return_value = np.array([0.91])

    detector_instance = self.detector
    detector_instance.model_general = Mock()
    detector_instance.model_general.track.return_value = [
        SimpleNamespace(boxes=general_boxes)
    ]
    detector_instance.model_armas = Mock()
    detector_instance.model_armas.predict.return_value = [
        SimpleNamespace(boxes=weapon_boxes)
    ]
    detector_instance.model_casco = None
    detector_instance.model_especial = None
    detector_instance.model_world = None
    detector_instance.model_pose = None
    detector_instance.clases_general = {0: "persona"}
    detector_instance.clases_armas = {0: "arma_blanca"}
    detector_instance.clases_casco = {}
    detector_instance.clases_especial = {}
    detector_instance.clases_world = {}
    detector_instance.clases_world_activas = set()
    detector_instance.device = "cpu"
    detector_instance._lock_casco = threading.RLock()
    detector_instance._votos_sin_casco_persona = defaultdict(
        lambda: deque(maxlen=detector.N_CONFIRMAR)
    )
    detector_instance._ultimas_cajas_personas = []
    detector_instance.ultima_alerta_arma = {}
    detector_instance.votos_infraccion = defaultdict(int)
    detector_instance.votos_movimiento = defaultdict(int)
    detector_instance.ultima_alerta_movimiento = {}
    detector_instance._pose_observations = {}
    detector_instance._pose_frame_counter = 0
    detector_instance.nivel_confianza = 2
    detector_instance._lock_nivel_confianza = threading.Lock()

    configuracion = {
        "umbrales": {
            "general": 0.45,
            "especial": 0.35,
            "arma": 0.65,
            "movimiento_sospechoso": 0.75,
        },
        "confirmacion": {"evento": 3, "movimiento": 3},
        "nivel": 2,
    }
    with (
        patch.object(
            detector_instance,
            "obtener_configuracion_confianza",
            return_value=configuracion,
        ),
        patch.object(detector_instance, "_dibujar_rois"),
        patch.object(detector_instance, "_centro_en_roi", return_value=True),
        patch.object(
            detector_instance, "_dibujar_deteccion_arma"
        ) as dibujar_arma,
        patch.object(detector_instance, "_actualizar_conteos_escena"),
        patch.object(detector_instance, "anotar_estado_casco"),
        patch.object(detector_instance, "_dibujar_estados_casco_personas"),
    ):
      _, events = detector_instance.analizar_fotograma(
          np.zeros((64, 64, 3), dtype=np.uint8)
      )

    detector_instance.model_armas.predict.assert_called_once()
    dibujar_arma.assert_called_once()
    self.assertEqual(dibujar_arma.call_args.args[1][3], "arma_blanca")
    self.assertEqual(len(events), 1)
    self.assertTrue(events[0]["inmediato"])
    self.assertEqual(events[0]["tipo_evento"], "ARMA_EN_ESCENA")
    self.assertIsNone(events[0]["gesto_arma"])
    self.assertEqual(events[0]["origen_arma"], "modelo_propio")
    self.assertEqual(events[0]["tipo_arma"], "arma_blanca")
    self.assertEqual(events[0]["prioridad"], detector.PRIORIDAD_ARMA)
    self.assertEqual(events[0]["coordenadas"], [10.0, 12.0, 30.0, 45.0])
    self.assertEqual(
        detector_instance.model_armas.predict.call_args.kwargs["conf"],
        0.65,
    )

  def test_priority_weapon_report_is_critical_and_keeps_four_sections(self):
    previous_directory = os.getcwd()
    with tempfile.TemporaryDirectory() as temporary_directory:
      try:
        os.chdir(temporary_directory)
        self.enterContext(patch('app.services.reportero.ARCHIVO_HISTORIAL', str(Path.cwd() / 'registro_alertas.txt')))
        reportero = ReporteroIA()
        evidence, verdict = reportero.procesar_alerta_con_retorno(
            np.zeros((24, 32, 3), dtype=np.uint8),
            "A-test-1",
            0.91,
            detalles={
                "categoria": "SEGURIDAD",
                "tipo_evento": "ARMA",
                "tipo_arma": "arma_blanca",
                "clase": "ARMA BLANCA",
                "motivo": "ARMA BLANCA detectada",
                "coordenadas": [1, 2, 20, 22],
            },
            es_prioritaria=True,
        )

        self.assertEqual(verdict["severidad"], "CRITICA")
        self.assertIn("Arma: Detectada (arma blanca)", verdict["resumen"])
        self.assertIn("1. ENCABEZADO DEL EVENTO", verdict["resumen"])
        self.assertIn("2. HALLAZGOS DETECTADOS", verdict["resumen"])
        self.assertIn("3. ANÁLISIS DE SITUACIÓN", verdict["resumen"])
        self.assertIn("4. ACCIÓN RECOMENDADA", verdict["resumen"])
        self.assertTrue(os.path.isfile(evidence))
        self.assertEqual(
            verdict["sha256"],
            hashlib.sha256(Path(evidence).read_bytes()).hexdigest(),
        )
      finally:
        os.chdir(previous_directory)

  def test_fight_report_keeps_ids_persistence_hash_and_telegram_caption(self):
    previous_directory = os.getcwd()
    detalles = {
        "categoria": "SEGURIDAD",
        "tipo_evento": "PELEA",
        "clase": "PELEA",
        "ids_involucrados": ["P-7", "P-9"],
        "persistencia_frames": 3,
        "persistencia_requerida": 3,
        "pose_action_hits": 5,
        "motion_reversals": 2,
        "motivo": "Posible pelea entre P-7, P-9",
        "coordenadas": [10, 20, 200, 300],
    }

    with tempfile.TemporaryDirectory() as temporary_directory:
      try:
        os.chdir(temporary_directory)
        self.enterContext(patch('app.services.reportero.ARCHIVO_HISTORIAL', str(Path.cwd() / 'registro_alertas.txt')))
        reportero = ReporteroIA()
        evidence, verdict = reportero.procesar_alerta_con_retorno(
            np.zeros((24, 32, 3), dtype=np.uint8),
            "PELEA-P-7-P-9",
            0.88,
            detalles=detalles,
            es_prioritaria=True,
        )

        self.assertTrue(os.path.isfile(evidence))
        self.assertEqual(verdict["severidad"], "CRITICA")
        self.assertTrue(verdict["verificacion_fallback"])
        self.assertEqual(
            verdict["sha256"],
            hashlib.sha256(Path(evidence).read_bytes()).hexdigest(),
        )
        for seccion in (
            "1. ENCABEZADO DEL EVENTO",
            "2. HALLAZGOS DETECTADOS",
            "3. ANÁLISIS DE SITUACIÓN",
            "4. ACCIÓN RECOMENDADA",
        ):
          self.assertIn(seccion, verdict["resumen"])
        self.assertIn("P-7, P-9", verdict["resumen"])
        self.assertIn("3/3 frames consecutivos", verdict["resumen"])
        self.assertEqual(
            verdict["metadatos"]["involved_tracking_ids"], ["P-7", "P-9"]
        )
        with open("registro_alertas.txt", encoding="utf-8") as historial:
          texto_historial = historial.read()
        self.assertIn("PELEA", texto_historial)
        self.assertIn(verdict["sha256"], texto_historial)

        mensaje = notificador.formatear_mensaje_alerta(
            "PELEA-P-7-P-9",
            0.88,
            dict(detalles, inmediato=True),
            verdict["severidad"],
            verdict["resumen"],
            verdict["sha256"],
        )
        self.assertIn("IDs involucrados: P-7, P-9", mensaje)
        self.assertIn("Persistencia: 3/3 frames consecutivos", mensaje)
        self.assertIn("Confianza: 88%", mensaje)
      finally:
        os.chdir(previous_directory)

  def test_fall_alert_requires_persistence_in_temporal_window(self):
    track_id = 17
    fallen_box = [10, 10, 110, 50]

    self.assertEqual(self.detector._actualizar_postura(track_id, fallen_box, False), [])
    self.assertEqual(self.detector._actualizar_postura(track_id, fallen_box, False), [])
    self.assertIn(
        "Posible caída persistente",
        self.detector._actualizar_postura(track_id, fallen_box, False),
    )

  def test_geometric_fall_ignores_truncated_and_small_partial_boxes(self):
    frame_shape = (452, 678, 3)
    cajas_parciales = (
        [0, 160, 520, 320],
        [280, 180, 340, 200],
        [120, 160, 386, 322],
    )
    for track_id, person_box in enumerate(cajas_parciales, start=80):
      alertas = []
      for _ in range(detector.POSE_FALL_MIN_HITS + 1):
        alertas = self.detector._actualizar_postura(
            track_id,
            person_box,
            False,
            frame_shape=frame_shape,
        )
      self.assertNotIn("Posible caída persistente", alertas)

  def test_pose_fall_observation_persists_even_with_tall_bounding_box(self):
    track_id = 18
    upright_box = [10, 10, 50, 150]

    self.assertEqual(
        self.detector._actualizar_postura(track_id, upright_box, False, True),
        [],
    )
    self.assertEqual(
        self.detector._actualizar_postura(track_id, upright_box, False, True),
        [],
    )
    self.assertIn(
        "Posible caída persistente",
        self.detector._actualizar_postura(track_id, upright_box, False, True),
    )

  @staticmethod
  def _observacion_pose(box, desplazamiento=0.0):
    x1, y1, x2, y2 = box
    centro_x = (x1 + x2) / 2.0
    alto = y2 - y1
    puntos = np.tile(
        np.array([[centro_x, y1 + alto * 0.5]], dtype=np.float32),
        (17, 1),
    )
    puntos[5] = [centro_x - 12, y1 + alto * 0.25]
    puntos[6] = [centro_x + 12, y1 + alto * 0.25]
    puntos[7] = [centro_x - 22, y1 + alto * 0.4]
    puntos[8] = [centro_x + 22, y1 + alto * 0.4]
    puntos[9] = [centro_x - 30 + desplazamiento, y1 + alto * 0.5]
    puntos[10] = [centro_x + 30, y1 + alto * 0.5]
    puntos[11] = [centro_x - 12, y1 + alto * 0.7]
    puntos[12] = [centro_x + 12, y1 + alto * 0.7]
    return {
        "box": box,
        "keypoints": puntos,
        "conf": np.ones(17, dtype=np.float32),
    }

  @staticmethod
  def _crear_evaluador_pelea():
    return EvaluadorPelea(
        distancia_max_rel=0.35,
        velocidad_min=0.12,
        min_frames=3,
        cooldown_seg=10.0,
        window_frames=12,
        action_min_hits=4,
        keypoint_confidence=0.35,
    )

  def test_pose_guardia_estatica_y_golpe_aislado(self):
    motor = detector.DetectorPeleaPose(velocidad_min=0.08, action_min_hits=3)
    for i in range(18):
      a = self._observacion_pose([100, 50, 180, 250])
      a["keypoints"][9] = [150 if i < 10 else 190, 95]
      b = self._observacion_pose([160, 50, 240, 250])
      self.assertFalse(motor.actualizar({1:a, 2:b}, (400,400,3), i*.1, 0.99))
    eventos = []
    for i in range(10):
      a["keypoints"][9,0] = 150 if i%2 else 190
      eventos.extend(motor.actualizar({1:a, 2:b}, (400,400,3), 2+i*.1))
    self.assertEqual([e["tipo_evento"] for e in eventos], ["PELEA"])

  def test_fight_normalized_distance_and_box_proximity(self):
    evaluador = self._crear_evaluador_pelea()
    caja_a = [100, 50, 180, 250]
    caja_cercana = [160, 50, 240, 250]
    caja_lejana = [300, 50, 380, 250]

    self.assertAlmostEqual(
        evaluador.distancia_normalizada(caja_a, caja_cercana), 0.3
    )
    self.assertTrue(evaluador.personas_cercanas(caja_a, caja_cercana))
    self.assertFalse(evaluador.personas_cercanas(caja_a, caja_lejana))

  def test_fight_requires_repetitive_fast_keypoint_motion(self):
    evaluador = self._crear_evaluador_pelea()
    caja_a = [100, 50, 180, 250]
    caja_b = [160, 50, 240, 250]

    for indice in range(10):
      resultado = evaluador.evaluar(
          {
              1: self._observacion_pose(caja_a),
              2: self._observacion_pose(caja_b),
          },
          (400, 400, 3),
          ahora=indice,
      )
      self.assertEqual(resultado, [])

    self.assertEqual(
        evaluador.evaluar(
            {
                1: self._observacion_pose(caja_a, 35),
                2: self._observacion_pose(caja_b),
            },
            (400, 400, 3),
            ahora=11,
        ),
        [],
    )

  def test_fight_confirmation_requires_consecutive_persistent_pose_samples(self):
    evaluador = self._crear_evaluador_pelea()
    caja_a = [100, 50, 180, 250]
    caja_b = [160, 50, 240, 250]
    desplazamientos = (0, 35, 0, 35, 0, 35, 0)
    eventos = []

    for indice, desplazamiento in enumerate(desplazamientos):
      eventos = evaluador.evaluar(
          {
              1: self._observacion_pose(caja_a, desplazamiento),
              2: self._observacion_pose(caja_b),
          },
          (400, 400, 3),
          ahora=indice * 0.1,
      )
      if indice < len(desplazamientos) - 1:
        self.assertEqual(eventos, [])

    self.assertEqual(len(eventos), 1)
    self.assertEqual(eventos[0]["ids_involucrados"], ["P-1", "P-2"])
    self.assertEqual(eventos[0]["persistencia_frames"], 3)
    self.assertGreaterEqual(eventos[0]["pose_action_hits"], 4)

  def test_fight_cooldown_is_scoped_to_the_pair(self):
    evaluador = self._crear_evaluador_pelea()
    caja_a = [100, 50, 180, 250]
    caja_b = [160, 50, 240, 250]
    desplazamientos = (0, 35, 0, 35, 0, 35, 0)
    for indice, desplazamiento in enumerate(desplazamientos):
      eventos = evaluador.evaluar(
          {
              1: self._observacion_pose(caja_a, desplazamiento),
              2: self._observacion_pose(caja_b),
          },
          (400, 400, 3),
          ahora=indice * 0.1,
      )
    self.assertEqual(len(eventos), 1)

    for indice in range(7, 15):
      eventos = evaluador.evaluar(
          {
              1: self._observacion_pose(caja_a, 35 if indice % 2 else 0),
              2: self._observacion_pose(caja_b),
          },
          (400, 400, 3),
          ahora=indice * 0.1,
      )
      self.assertEqual(eventos, [])

    evento_despues_del_cooldown = evaluador.evaluar(
        {
            1: self._observacion_pose(caja_a, 0),
            2: self._observacion_pose(caja_b),
        },
        (400, 400, 3),
        ahora=11.0,
    )
    self.assertEqual(len(evento_despues_del_cooldown), 1)

  def test_fight_ignores_truncated_small_and_low_confidence_people(self):
    evaluador = self._crear_evaluador_pelea()
    caja_valida = [100, 50, 180, 250]
    observacion_truncada = self._observacion_pose([0, 50, 80, 250])
    observacion_pequena = self._observacion_pose([200, 50, 220, 80])
    observacion_baja_confianza = self._observacion_pose([160, 50, 240, 250])
    observacion_baja_confianza["conf"][:] = 0.1

    eventos = evaluador.evaluar(
        {
            1: observacion_truncada,
            2: observacion_pequena,
            3: observacion_baja_confianza,
            4: self._observacion_pose(caja_valida),
        },
        (400, 400, 3),
    )

    self.assertEqual(eventos, [])

  def test_reporter_persists_unique_hashed_evidence_and_safe_source_metadata(self):
    previous_directory = os.getcwd()
    with tempfile.TemporaryDirectory() as temporary_directory:
      try:
        os.chdir(temporary_directory)
        self.enterContext(patch('app.services.reportero.ARCHIVO_HISTORIAL', str(Path.cwd() / 'registro_alertas.txt')))
        reportero = ReporteroIA()
        image_path, verdict = reportero.procesar_alerta_con_retorno(
            np.zeros((24, 32, 3), dtype=np.uint8),
            "P-21",
            0.91,
            detalles={
                "fuente_video": "rtsp://user:password@camera.local/live",
                "coordenadas": [1, 2, 30, 22],
            },
            forzar_fallback=True,
        )

        with open(image_path, "rb") as evidence:
          actual_hash = hashlib.sha256(evidence.read()).hexdigest()
        with open("registro_alertas.txt", "r", encoding="utf-8") as history:
          registro = history.read()
        metadata = verdict["metadatos"]

        self.assertEqual(metadata["sha256"], actual_hash)
        self.assertEqual(metadata["coordinates_xyxy"], [1.0, 2.0, 30.0, 22.0])
        self.assertEqual(metadata["source"], "rtsp://camera.local")
        self.assertNotIn("password", registro)
        self.assertIn("METADATOS_JSON:", registro)
        self.assertEqual(json.loads(registro.split("METADATOS_JSON: ", 1)[1].splitlines()[0]), metadata)
        self.assertIn(metadata["event_id"][:8], os.path.basename(image_path))
      finally:
        os.chdir(previous_directory)

  def test_motorcycle_report_lists_classes_and_pending_helmet_observation(self):
    reportero = ReporteroIA()
    hallazgos = reportero._formatear_hallazgos_detector(
        {
            "categoria": "TRANSITO",
            "tipo_evento": "INFRACCION_MOTO",
            "pasajeros": 2,
            "con_casco": 1,
            "sin_casco": 0,
            "sin_casco_detectados": 1,
            "estado_casco_por_persona": [
                {
                    "tracking_id": "P-7",
                    "estado": "CON CASCO",
                    "confianza": 0.94,
                },
                {
                    "tracking_id": "P-8",
                    "estado": "SIN CASCO PENDIENTE",
                    "confianza": 0.72,
                },
            ],
        },
        0.87,
    )

    self.assertIn("Clases presentes: MOTO, PERSONA, CASCO, SIN CASCO", hallazgos)
    self.assertIn("1 sin casco pendiente de confirmación", hallazgos)
    self.assertIn("P-7: CON CASCO (94%)", hallazgos)
    self.assertIn("P-8: SIN CASCO PENDIENTE (72%)", hallazgos)
    self.assertNotIn("Estado de casco: Sin clasificación suficiente", hallazgos)

  def test_report_evidence_and_telegram_photo_delivery_with_mocked_http(self):
    previous_directory = os.getcwd()
    with tempfile.TemporaryDirectory() as temporary_directory:
      try:
        os.chdir(temporary_directory)
        self.enterContext(patch('app.services.reportero.ARCHIVO_HISTORIAL', str(Path.cwd() / 'registro_alertas.txt')))
        reportero = ReporteroIA()
        ruta, veredicto = reportero.procesar_alerta_con_retorno(
            np.zeros((32, 48, 3), dtype=np.uint8),
            "M-88",
            0.88,
            detalles={
                "categoria": "TRANSITO",
                "tipo_evento": "INFRACCION_MOTO",
                "pasajeros": 2,
                "con_casco": 1,
                "sin_casco": 1,
                "sin_casco_detectados": 1,
                "clases_detectadas": ["MOTO", "PERSONA", "CASCO", "SIN CASCO"],
                "estado_casco_por_persona": [
                    {"tracking_id": "P-3", "estado": "CON CASCO", "confianza": 0.94},
                    {
                        "tracking_id": "P-4",
                        "estado": "SIN CASCO CONFIRMADO",
                        "confianza": 0.88,
                    },
                ],
            },
            forzar_fallback=True,
        )
        with open(ruta, "rb") as evidencia:
          hash_archivo = hashlib.sha256(evidencia.read()).hexdigest()

        respuesta = Mock(status_code=200)
        respuesta.json.return_value = {"ok": True, "result": {"message_id": 1}}
        with (
            patch.object(notificador, "TELEGRAM_BOT_TOKEN", "test-token"),
            patch.object(notificador, "TELEGRAM_CHAT_ID", "test-chat"),
            patch.object(
                notificador.requests, "post", return_value=respuesta
            ) as post,
        ):
          enviado = notificador.enviar_alerta_telegram(
              f"Prueba {veredicto['sha256'][:16]}", ruta
          )

        self.assertTrue(enviado)
        self.assertEqual(veredicto["sha256"], hash_archivo)
        self.assertIn("1. ENCABEZADO DEL EVENTO", veredicto["resumen"])
        self.assertIn("4. ACCIÓN RECOMENDADA", veredicto["resumen"])
        post.assert_called_once()
        self.assertEqual(
            post.call_args.args[0],
            "https://api.telegram.org/bottest-token/sendPhoto",
        )
        self.assertEqual(post.call_args.kwargs["data"]["chat_id"], "test-chat")
      finally:
        os.chdir(previous_directory)

  def test_telegram_failure_reports_api_reason_without_disclosing_token(self):
    respuesta = Mock(status_code=401)
    respuesta.json.return_value = {
        "ok": False,
        "error_code": 401,
        "description": "Unauthorized",
    }
    with (
        patch.object(notificador, "TELEGRAM_BOT_TOKEN", "secret-test-token"),
        patch.object(notificador, "TELEGRAM_CHAT_ID", "test-chat"),
        patch.object(
            notificador.requests, "post", return_value=respuesta
        ),
        patch("builtins.print") as print_mock,
    ):
      enviado = notificador.enviar_alerta_telegram("diagnóstico", __file__)

    self.assertFalse(enviado)
    registro = " ".join(
        " ".join(str(argumento) for argumento in llamada.args)
        for llamada in print_mock.call_args_list
    )
    self.assertIn("HTTP 401", registro)
    self.assertIn("Unauthorized", registro)
    self.assertNotIn("secret-test-token", registro)

  def test_telegram_missing_environment_skips_http_request(self):
    with (
        patch.object(notificador, "TELEGRAM_BOT_TOKEN", ""),
        patch.object(notificador, "TELEGRAM_CHAT_ID", ""),
        patch.object(notificador.requests, "post") as post,
    ):
      self.assertFalse(notificador.enviar_alerta_telegram("diagnóstico", __file__))
    post.assert_not_called()


if __name__ == "__main__":
  unittest.main()





