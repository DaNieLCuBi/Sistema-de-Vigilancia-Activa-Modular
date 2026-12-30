import argparse
import re
from pathlib import Path

import torch
import yaml
from ultralytics import YOLO


ROOT = Path(__file__).resolve().parents[1] / "models"
ALIASES_CASCO = {
    "helmet": {"helmet", "casco", "with helmet", "con casco"},
    "no_helmet": {
        "no helmet",
        "no-helmet",
        "no_helmet",
        "without helmet",
        "sin casco",
        "sin_casco",
    },
}


def normalizar_nombre(nombre):
  return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(nombre).lower())).strip()


def resolver_indices_casco(names):
  items = names.items() if isinstance(names, dict) else enumerate(names or [])
  normalizados = {
      int(class_id): normalizar_nombre(nombre)
      for class_id, nombre in items
  }
  indices = {}
  for objetivo, aliases in ALIASES_CASCO.items():
    alias_normalizados = {normalizar_nombre(alias) for alias in aliases}
    encontrados = [
        class_id
        for class_id, nombre in normalizados.items()
        if nombre in alias_normalizados
    ]
    if len(encontrados) != 1:
      raise ValueError(
          f"Se esperaba exactamente una clase '{objetivo}' en names; "
          f"encontradas={encontrados}, names={normalizados}"
      )
    indices[objetivo] = encontrados[0]
  return indices


def resolver_pesos_base():
  modelo_yolo26 = ROOT / "yolo26n.pt"
  modelo_yolo11 = ROOT / "yolo11n.pt"
  if modelo_yolo26.is_file():
    return str(modelo_yolo26)
  print(f"[AVISO] No existe {modelo_yolo26.name}; se usará yolo11n.pt.")
  return str(modelo_yolo11) if modelo_yolo11.is_file() else "yolo11n.pt"


def seleccionar_dispositivo(valor):
  if valor != "auto":
    if valor.isdigit() and not torch.cuda.is_available():
      raise RuntimeError(
          f"Se solicitó GPU {valor}, pero torch.cuda.is_available() es False."
      )
    return int(valor) if valor.isdigit() else valor
  if torch.cuda.is_available():
    print(f"[GPU] {torch.cuda.get_device_name(0)}")
    return 0
  print("[AVISO] CUDA no está disponible; el entrenamiento usará CPU.")
  return "cpu"


def main():
  parser = argparse.ArgumentParser(
      description="Entrena o evalúa un detector de casco/no casco con Ultralytics."
  )
  parser.add_argument("--data", default="construction-ppe.yaml")
  parser.add_argument("--epochs", type=int, default=100)
  parser.add_argument("--batch", type=int, default=-1, help="-1 activa batch automático.")
  parser.add_argument("--workers", type=int, default=4)
  parser.add_argument("--device", default="auto", help="auto, cpu o índice CUDA (0, 1, ...).")
  parser.add_argument("--name", default="construction_ppe")
  parser.add_argument(
      "--weights",
      help="Checkpoint inicial para entrenar o checkpoint existente para evaluar.",
  )
  parser.add_argument(
      "--eval-only",
      action="store_true",
      help="Evalúa --weights sin entrenar ni crear un nuevo checkpoint.",
  )
  args = parser.parse_args()

  data_path = Path(args.data).expanduser().resolve()
  if not data_path.is_file():
    raise SystemExit(
        f"No se encontró el dataset YAML: {data_path}. "
        "Ajusta --data o colócalo en la raíz del proyecto."
    )
  with data_path.open("r", encoding="utf-8") as file:
    data_config = yaml.safe_load(file) or {}
  if not isinstance(data_config, dict):
    raise SystemExit(f"El YAML debe contener un objeto de configuración: {data_path}")
  try:
    class_indices = resolver_indices_casco(data_config.get("names"))
  except (TypeError, ValueError) as error:
    raise SystemExit(
        f"Clases de casco inválidas en {data_path}: {error}"
    ) from error

  device = seleccionar_dispositivo(args.device)
  if args.eval_only:
    if not args.weights:
      raise SystemExit("--eval-only requiere indicar un checkpoint con --weights.")
    best_path = Path(args.weights).expanduser().resolve()
    if not best_path.is_file():
      raise SystemExit(f"No se encontró el checkpoint para evaluar: {best_path}")
  else:
    pesos_base = args.weights or resolver_pesos_base()
    print(f"[ENTRENAMIENTO] Pesos iniciales: {pesos_base}")
    model = YOLO(pesos_base)
    model.train(
        data=str(data_path),
        epochs=args.epochs,
        imgsz=640,
        batch=args.batch,
        workers=args.workers,
        device=device,
        project=str(ROOT / "runs" / "detect"),
        name=args.name,
        exist_ok=False,
    )

    run_dir = Path(model.trainer.save_dir)
    best_path = run_dir / "weights" / "best.pt"
    if not best_path.is_file():
      raise FileNotFoundError(
          f"El entrenamiento no produjo el checkpoint esperado: {best_path}"
      )

  split = "test" if data_config.get("test") else "val"
  best_model = YOLO(str(best_path))
  metrics = best_model.val(
      data=str(data_path),
      split=split,
      imgsz=640,
      device=device,
      plots=False,
  )
  metric_box = metrics.box
  ap50_by_class = {
      int(class_id): float(ap50)
      for class_id, ap50 in zip(
          metric_box.ap_class_index,
          metric_box.ap50,
      )
  }

  names = data_config["names"]
  names_by_id = (
      {int(class_id): str(name) for class_id, name in names.items()}
      if isinstance(names, dict)
      else {class_id: str(name) for class_id, name in enumerate(names)}
  )
  print(f"[EVALUACIÓN] split={split} | imgsz=640 | device={device}")
  for class_name, class_id in class_indices.items():
    ap50 = ap50_by_class.get(class_id)
    if ap50 is None:
      print(
          f"AP50 {class_name} (id={class_id}, "
          f"name={names_by_id.get(class_id, 'desconocido')}): N/D"
      )
    else:
      print(
          f"AP50 {class_name} (id={class_id}, "
          f"name={names_by_id[class_id]}): {ap50:.4f}"
      )
  print(f"mAP50: {metric_box.map50:.4f}")
  print(f"[CHECKPOINT] {best_path.resolve()}")
  if args.eval_only:
    print("Evaluación completada; no se modificaron checkpoints.")
  else:
    print("Para probarlo en la aplicación, cambia config.py o la variable de entorno:")
    print(f"MODELO_CASCO_PATH = {str(best_path.resolve())!r}")
    print("El archivo best.pt operativo actual no se sobrescribió.")


if __name__ == "__main__":
  main()


