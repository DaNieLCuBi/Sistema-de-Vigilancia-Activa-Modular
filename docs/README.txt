VIGÍA · SEM-LIMA-001 | Piloto municipal

Este archivo es el README general del proyecto. La guía vigente de operación,
análisis, diseño, evaluación y privacidad es PMV.md (docs/PMV.md).

ARRANQUE
1. Desde la raíz del proyecto ejecutar: .\iniciar_pmv.bat demo
2. Abrir VIGÍA y actualizar con Ctrl + F5.
3. La demostración de USB 2 no debe interpretarse como aislamiento automático
   de otras cámaras configuradas.

INTERFAZ Y SISTEMAS
- S1: monitoreo y tránsito.
- S2: pose y comportamiento.
- S3: analítica y laboratorio Java.
- En el aplicativo, S3 como ADMIN permite desplegar la especificación técnica
  y arquitectónica.

CAMBIOS RECIENTES CONSOLIDADOS

A. Cobertura experimental multicámara
- La evaluación experimental de especialistas (casco y placas) puede aplicarse
  a las cámaras reales configuradas elegibles en S1.
- Al cambiar a Sistema 2 se desactiva la ejecución de especialistas.
- Se mantienen RBAC y permisos por cámara.

B. Oclusión / múltiples ocupantes (#29)
- Existe una revisión experimental acotada para indicios de varios ocupantes
  o recorte parcial.
- Puede proponer recortes de cabeza/casco y reportar OCLUIDO o PARCIAL.
- No convierte propuestas en conteos confirmados ni declara resuelto #29.

C. armas.pt en cuarentena
- El candidato reemplazado en laboratorio es YOLOv8m con clases reales gun y
  knife.
- armas.pt permanece en CUARENTENA / NO_PROMOVER.
- MODELO_ARMAS_PATH continúa vacío en la configuración operativa.
- No debe activarse en el flujo vivo de Sistema 1, Sistema 2 o Arma + muñeca
  sin aprobación explícita posterior.
- La licencia, origen, tamaño y hashes se registran en
  backend/models/experimental/SOURCES.md y manifest.json.
- El checkpoint anterior con clase 0 se conserva como respaldo auditado
  armas_clase0_cuarentena.pt.

D. Evaluación manual bajo demanda
- Reanálisis forense experimental incluye, solo para ADMIN, la opción:
  "Armas · Experimental (cuarentena · 0.65)".
- Se ejecuta únicamente bajo solicitud sobre la captura adjunta/revisada.
- Umbral conservador predeterminado: 0.65.
- El selector muestra confianza y umbral utilizado.
- Es subordinada a la declaración humana del operador de presencia y gesto
  de arma.
- armas.pt no confirma automáticamente un estado, no genera una alerta crítica
  confirmada y no modifica clasificación ni conteo CSV.
- Puede presentar posibles falsos positivos en celulares, buses, reflejos y
  otros objetos cotidianos.
- El endpoint se encuentra separado de los bucles automáticos de S1/S2.

E. Auditoría de casco y otras trazas
- casco.pt marcó CON CASCO sobre pasamontañas/capucha en P-44 con 71 % y
  P-97 con 62 %, según el registro experimental disponible.
- Esto reforzó su estado Experimental y no operativo.
- Para Arma blanca en YOLO11n:
  knife es la clase COCO 43 y se mapea a arma_blanca.
  El rastreo usa UMBRAL_GENERAL 0.45 y el filtro final de armas usa
  UMBRAL_ARMAS 0.65; una detección 0.51 puede quedar fuera del filtro final.
  "0 detecciones" no demuestra ausencia de objeto: puede ser escena no
  representada, ausencia de detección o detección por debajo de los umbrales.

F. Documentación de gobernanza
- El criterio de promoción documentado requiere:
  clases explícitas verificadas, métricas positivas/negativas difíciles,
  F1 y tasa de falsos positivos aceptables, auditoría reproducible,
  custodia/licencia y aprobación ADMIN explícita.
- Se conservaron las advertencias de privacidad y Ley N.° 29733.
- La matriz histórica y otros PDFs pueden requerir regeneración manual si
  cambia el Markdown/PMV.

PROTECCIONES NO NEGOCIABLES
- NO modificar backend/models/best.pt.
- SHA-256 esperado de best.pt:
  D48A256280A5600E15810A76D82E0248A51168DCFF00437AE9780F14577A6C27
- NO escribir ni sobrescribir backend/evidencias/.
- NO contaminar real_validated.
- NO alterar CSV/modelos Java CART / Weka J48.
- NO dar prioridad visual o lógica a armas.pt sobre presencia_arma_operador
  o gesto_arma_operador.

ESTADO DE LOS DATOS
- Los datos protegidos no deben tener escrituras asociadas a estas funciones.
- La cantidad de archivos de evidencias puede variar en el repositorio local;
  no se sustituye un conteo o hash agregado sin baseline verificable.

PRUEBAS USADAS
- backend/scripts/test_specialists.py
- backend/scripts/test_api.py
- py_compile de módulos Python modificados
- node --check sobre archivos JavaScript

DOCUMENTACIÓN RELACIONADA
- PMV.md
- Documentacion_Tecnica_Vigilancia_IA.md
- Cambios_PMV.md
- backend/models/experimental/SOURCES.md
