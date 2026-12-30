import argparse
from collections import Counter
from pathlib import Path

import cv2
import torch
from ultralytics import YOLO, YOLOWorld

from app.core.config import (
    INFERENCE_DEVICE,
    MODELO_ARMAS_PATH,
    MODELO_CASCO_PATH,
    MODELO_YOLO_WORLD_PATH,
    USAR_YOLO_WORLD_RESPALDO,
    YOLO_WORLD_CLASES_ARMAS_BLANCAS,
    YOLO_WORLD_CLASES_ARMAS_FUEGO,
    YOLO_WORLD_CLASES_ARMA_GENERICAS,
    YOLO_WORLD_CLASES_CASCO,
)


EXTENSIONES_IMAGEN = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
EXTENSIONES_VIDEO = {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg"}


def seleccionar_dispositivo(valor):
  dispositivo = str(valor).strip().lower()
  if dispositivo == "auto":
    return 0 if torch.cuda.is_available() else "cpu"
  if dispositivo == "cpu":
    return "cpu"
  if dispositivo.isdigit():
    if not torch.cuda.is_available():
      raise RuntimeError(
          f"Se solicitó GPU {dispositivo}, pero CUDA no está disponible."
      )
    return int(dispositivo)
  raise ValueError("device debe ser 'auto', 'cpu' o un índice CUDA, por ejemplo '0'.")


def resumir_detecciones(resultado, nombres):
  conteos = Counter()
  confianza_maxima = {}
  cajas = resultado.boxes
  if cajas is None:
    return conteos, confianza_maxima

  nombres_por_id = (
      {int(class_id): str(nombre) for class_id, nombre in nombres.items()}
      if isinstance(nombres, dict)
      else {class_id: str(nombre) for class_id, nombre in enumerate(nombres)}
  )
  for class_id, confianza in zip(cajas.cls.tolist(), cajas.conf.tolist()):
    nombre = nombres_por_id.get(int(class_id), f"class_{int(class_id)}")
    conteos[nombre] += 1
    confianza_maxima[nombre] = max(
        confianza_maxima.get(nombre, 0.0), float(confianza)
    )
  return conteos, confianza_maxima


def recortar_roi(frame, roi):
  if roi is None:
    return frame
  x1, y1, x2, y2 = roi
  alto, ancho = frame.shape[:2]
  x1 = max(0, min(x1, ancho))
  x2 = max(0, min(x2, ancho))
  y1 = max(0, min(y1, alto))
  y2 = max(0, min(y2, alto))
  if x2 <= x1 or y2 <= y1:
    raise ValueError(f"ROI vacía o fuera del frame: {roi}")
  return frame[y1:y2, x1:x2]


def diagnosticar(
    source, tipo, weights, conf, imgsz, device, max_frames, roi=None
):
  source_path = Path(source).expanduser().resolve()
  if not source_path.is_file():
    raise FileNotFoundError(f"No existe la imagen o video: {source_path}")

  pesos_configurados = weights or (
      MODELO_CASCO_PATH if tipo == "casco" else MODELO_ARMAS_PATH
  )
  if pesos_configurados and Path(pesos_configurados).is_file():
    modelo = YOLO(str(Path(pesos_configurados).expanduser().resolve()))
    origen_modelo = f"checkpoint propio: {pesos_configurados}"
  elif USAR_YOLO_WORLD_RESPALDO:
    if pesos_configurados:
      print(
          f"[AVISO] No existe '{pesos_configurados}'; "
          "se probará YOLO-World."
      )
    modelo = YOLOWorld(MODELO_YOLO_WORLD_PATH)
    if tipo == "casco":
      clases_abiertas = list(YOLO_WORLD_CLASES_CASCO)
    else:
      clases_abiertas = list(dict.fromkeys(
          YOLO_WORLD_CLASES_ARMAS_FUEGO
          + YOLO_WORLD_CLASES_ARMAS_BLANCAS
          + YOLO_WORLD_CLASES_ARMA_GENERICAS
      ))
    modelo.set_classes(clases_abiertas)
    origen_modelo = f"YOLO-World: {MODELO_YOLO_WORLD_PATH}"
  else:
    raise FileNotFoundError(
        f"No hay MODELO_{tipo.upper()}_PATH válido y "
        "USAR_YOLO_WORLD_RESPALDO está desactivado."
    )

  print(f"[MODELO {tipo.upper()}] {origen_modelo}")
  print(f"[MODELO {tipo.upper()}] Task: {modelo.task} | model.names: {modelo.names}")
  print(
      f"[DIAGNOSTICO] Fuente: {source_path} | conf={conf:.3f} "
      f"| imgsz={imgsz} | device={device} | ROI={roi or 'frame completo'}"
  )
  print(
      "[DIAGNOSTICO] Este umbral bajo sirve para inspección; "
      "no cambia los umbrales operativos de la aplicación."
  )

  conteos_totales = Counter()
  confianzas_maximas = {}
  frames_analizados = 0

  def procesar_frame(frame, numero):
    nonlocal confianzas_maximas
    frame = recortar_roi(frame, roi)
    resultado = modelo.predict(
        frame,
        conf=conf,
        imgsz=imgsz,
        device=device,
        verbose=False,
    )[0]
    conteos, confianzas = resumir_detecciones(resultado, modelo.names)
    conteos_totales.update(conteos)
    for nombre, confianza in confianzas.items():
      confianzas_maximas[nombre] = max(
          confianzas_maximas.get(nombre, 0.0), confianza
      )
    if conteos:
      resumen = ", ".join(
          f"{nombre}={cantidad} (max_conf={confianzas[nombre]:.3f})"
          for nombre, cantidad in sorted(conteos.items())
      )
      print(f"[FRAME {numero}] {sum(conteos.values())} detecciones: {resumen}")

  if source_path.suffix.lower() in EXTENSIONES_IMAGEN:
    frame = cv2.imread(str(source_path))
    if frame is None:
      raise ValueError(f"No se pudo decodificar la imagen: {source_path}")
    procesar_frame(frame, 1)
    frames_analizados = 1
  elif source_path.suffix.lower() in EXTENSIONES_VIDEO:
    captura = cv2.VideoCapture(str(source_path))
    if not captura.isOpened():
      raise OSError(f"No se pudo abrir el video: {source_path}")
    try:
      while max_frames <= 0 or frames_analizados < max_frames:
        leido, frame = captura.read()
        if not leido:
          break
        frames_analizados += 1
        procesar_frame(frame, frames_analizados)
    finally:
      captura.release()
  else:
    raise ValueError(
        f"Formato no compatible: {source_path.suffix}. "
        "Usa una imagen o un video local."
    )

  print(f"[RESUMEN] Frames analizados: {frames_analizados}")
  if not conteos_totales:
    print(f"[RESUMEN] Cero detecciones con conf={conf:.3f}.")
  else:
    nombres_clase = (
        {str(value) for value in modelo.names.values()}
        if isinstance(modelo.names, dict)
        else {str(value) for value in modelo.names}
    )
    resumen_clases = []
    for nombre in sorted(nombres_clase):
      cantidad = conteos_totales.get(nombre, 0)
      max_conf = confianzas_maximas.get(nombre)
      confianza_texto = f"{max_conf:.3f}" if max_conf is not None else "N/D"
      resumen_clases.append(
          f"{nombre}={cantidad} (max_conf={confianza_texto})"
      )
    por_clase = ", ".join(resumen_clases)
    print(f"[RESUMEN] Detecciones por clase: {por_clase}")
  return conteos_totales


def main():
  parser = argparse.ArgumentParser(
      description="Diagnostica casco o armas en una imagen/video local."
  )
  parser.add_argument(
      "--tipo",
      choices=("casco", "armas"),
      default="casco",
      help="Categoría de modelo a probar.",
  )
  parser.add_argument("--source", required=True, help="Ruta a imagen o video.")
  parser.add_argument(
      "--weights",
      help="Checkpoint propio opcional; si no se da, usa config o YOLO-World.",
  )
  parser.add_argument(
      "--conf",
      type=float,
      default=0.01,
      help="Umbral de diagnóstico (por defecto 0.01; no es umbral operativo).",
  )
  parser.add_argument("--imgsz", type=int, default=640)
  parser.add_argument("--device", default=INFERENCE_DEVICE)
  parser.add_argument(
      "--max-frames",
      type=int,
      default=300,
      help="Máximo de cuadros de video; 0 analiza hasta el final.",
  )
  parser.add_argument(
      "--roi",
      nargs=4,
      type=int,
      metavar=("X1", "Y1", "X2", "Y2"),
      help="Recorte opcional en píxeles para diagnosticar una zona.",
  )
  args = parser.parse_args()
  device = seleccionar_dispositivo(args.device)
  diagnosticar(
      args.source,
      args.tipo,
      args.weights,
      args.conf,
      args.imgsz,
      device,
      args.max_frames,
      args.roi,
  )


if __name__ == "__main__":
  main()

