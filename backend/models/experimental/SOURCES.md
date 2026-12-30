# VIGÍA · Custodia de candidatos públicos

Consulta y descarga el 24 de diciembre de 2026, hora de Lima. Fechas del manifiesto en UTC. Solo laboratorio. Las licencias son las declaradas por quien publicó cada repositorio. Revisar derechos del conjunto de entrenamiento y de Ultralytics antes de cualquier uso municipal.

### casco.pt · Apache-2.0

https://huggingface.co/sharathhhhh/safetyHelmet-detection-yolov8/resolve/main/best.pt

SHA-256  06297f6c2d27bd157297866e526710e8ffc06b5c04da28ab77db949e805c141c

Clases {"0": "With helmet", "1": "  Without helmet"}. Tamaño de archivo en bytes 6246570. Rendimiento aislado 64.12 FPS y 14.0 MiB de VRAM de PyTorch.

### placas.pt · MIT

https://huggingface.co/Koushim/yolov8-license-plate-detection/resolve/main/best.pt

SHA-256  2d95861825bb4184404344c9cf809f40fd31dba785fe54e8ba5b9a3583789822

Clases {"0": "license_plate"}. Tamaño de archivo en bytes 6248291. Rendimiento aislado 157.12 FPS y 14.0 MiB de VRAM de PyTorch.

### armas.pt candidato explícito · MIT

https://huggingface.co/Sai9391/Weapon-detection-yolov8m/resolve/main/model/yolo_v8m_best(65).pt

SHA-256 494d5b023a3b8a88b46ed73530959548758361a3e336e1700f5ded949a3b6f36

Licencia MIT declarada en la tarjeta del repositorio. Clases reales {"0": "gun", "1": "knife"}; YOLOv8m, detección, 25,857,478 parámetros y 52,027,410 bytes. Estado: CUARENTENA / NO_PROMOVER. No conectado a producción, demo ni correlación Arma + muñeca.

El candidato anterior con clase anónima se conserva como `armas_clase0_cuarentena.pt`, SHA-256 2631a282bc9fe4bf10af87f1ea6a89b2c15f756e22a8c35f24a3e2303243caa6.

### Método y límites

Ultralytics 8.4.216 sobre RTX 4060. Los tres pesos tienen estructura compatible con YOLOv8n, C2f, SPPF y Detect, con unos 3 millones de parámetros. El YAML no declaró escala. Resolución de entrenamiento 640. Se confirmó FP16 con quantize=16. Rendimiento aislado sobre bus.jpg con 5 calentamientos y 60 repeticiones. No extrapolar al video multicámara.

Prueba de presencia por imagen a 0,65 con diagnosticar_escena.py. Seis escenas de COCO128 y un automóvil de OpenALPR. El conjunto incluye celulares, gorra, botella, reflejos, un casco integral y una matrícula estadounidense. Los siete fotogramas incluyen el arranque en frío. No se evaluó precisión por caja ni OCR.

| Peso | Resultado | FPS de diagnóstico | VRAM MiB |
|---|---|---|
| casco.pt | 1 acierto de presencia y 6 negativos. Falta evaluar sin casco por persona | 3,74 | 16,55 |
| placas.pt | 1 omisión y 6 negativos. En control adicional se detectó la placa con recorte a 0,35 y 0,65. El cuadro completo falló en ambos umbrales | 3,69 | 16,55 |
| armas.pt | Código 2. La clase numérica 0 carece de semántica verificable. Sin sustitución por cuchillo | Sin medición válida | Sin medición válida |

El resultado de casco por cuadro no garantiza asociación correcta de ocupantes. En una escena adicional con personas fuera de una moto hubo etiquetas sin casco. Para el piloto se requiere validación independiente por persona y vehículo, matrícula peruana, oclusión, iluminación variable y falsos positivos por hora. Para armas se requiere un checkpoint con clases explícitas y ejemplos positivos autorizados.

### Reproducción local

Desde backend ejecutar en PowerShell. El proceso de auditoría verifica el hash, restringe la carga de PyTorch y pasa la huella únicamente al subproceso de diagnóstico. No editar .env durante la auditoría.

    .\.venv\Scripts\python.exe -I -B scripts/audit_pt.py casco
    .\.venv\Scripts\python.exe -I -B scripts/audit_pt.py placas
    .\.venv\Scripts\python.exe -I -B scripts/audit_pt.py armas

Fuentes de la prueba temporal en orden de fotograma. Usar 640 × 640 con proporción conservada, relleno centrado de 114 y FFV1 a 1 FPS. Los CSV frame,presente usan índices desde 1. Solo el cuadro 6 es positivo para casco y el 7 para placa.

https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip

train2017 con IDs 395, 283, 387, 328, 560 y 529.

https://raw.githubusercontent.com/openalpr/benchmarks/master/endtoend/us/0b86cecf-67d1-4fc0-87c9-b36b0ee228bb.jpg

ROI de control de placa en proporción de imagen. X entre 34 y 95 %, Y entre 24 y 84 %.

    foreach ($n in "casco","placas","armas") { .\.venv\Scripts\python.exe -I -B scripts/audit_pt.py $n C:/workspace/vigia_neg/lab.avi --device cuda:0 --frames 7 --etiquetas "C:/workspace/vigia_neg/$n.csv" }

## Estado posterior a la auditoría

Casco y placas autorizados solo para cámaras de demostración en tránsito. El manifiesto conserva los resultados iniciales. Armas permanece en cuarentena. Los eventos experimentales de S2 y S3 se guardan en memoria durante la sesión de captura y no alimentan el CSV.
