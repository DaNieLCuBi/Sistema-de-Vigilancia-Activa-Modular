# VIGÍA · Registro de implementación y pruebas

SEM-LIMA-001 · Rangos de referencia sobre la versión entregada. Rutas relativas a la raíz. Sin cambios en las filas validadas ni reescritura de imágenes del historial.

## RF-06 · Perfil de Filtrado Operativo

| Archivo | Líneas de referencia |
|---|---|
| `backend/app/core/config.py` | 111–135, 315–320 |
| `backend/app/services/detector.py` | 513, 594–606, 738–753, 1039–1085, 1674–1690, 1750–1780, 1850–1870, 2460–2490 |
| `backend/app/api/monitoring.py` | 89–98 |
| `frontend/js/admin.js` | 8–25 |

test_vision_helpers, test_api y test_forensics. Tres perfiles, arma en 0,65 y control ADMIN. El valor de N_CONFIRMAR no habilita cascos.

## Disponibilidad, hora y barra

| Archivo | Líneas de referencia |
|---|---|
| `backend/app/services/capabilities.py` | 25–78 |
| `backend/app/api/cameras.py` | 60 |
| `backend/app/services/camera_manager.py` | 10–11, 154, 197–210, 282, 413 |
| `backend/app/core/clock.py` | 1–12 |
| `backend/app/api/risk.py` | 14 |
| `backend/app/api/citizen.py` | 2–4, 71 |
| `backend/app/api/dispatch.py` | 3–5, 61 |
| `backend/app/services/alert_card.py` | 1–2, 14–18 |
| `frontend/alert-card.js` | 5, 25 |
| `frontend/js/capabilities.js` | 1–21 |
| `frontend/js/monitoring.js` | 2, 76–78, 89 |
| `frontend/js/behavior.js` | 3–6 |
| `frontend/css/styles.css` | 42–61 |

test_camera_sources, test_risk, test_portal y test_forensics. Cuatro anchos de cabecera comprobados en navegador integrado con la plantilla de test_layout.

## Reanálisis y custodia

| Archivo | Líneas de referencia |
|---|---|
| `backend/app/api/forensics.py` | 1–92 |
| `backend/app/services/forensics.py` | 1–121 |
| `backend/app/database/models.py` | 3, 11 |
| `backend/app/main.py` | 7, 13–16, 27–51 |
| `backend/app/services/reportero.py` | 2, 277, 376–397 |
| `backend/app/services/camera_manager.py` | 34–44 |
| `frontend/js/analytics.js` | 1–2, 9 |
| `frontend/js/forensics.js` | 1–51 |

test_forensics con DB temporal. Dos versiones OpenCV con hash propio y mismo original. Modelos base y pose ejecutados localmente sobre la captura. No se enviaron imágenes externas.

## Cruce de muñecas

| Archivo | Líneas de referencia |
|---|---|
| `backend/.env` | 12 |
| `backend/.env.example` | 15 |
| `backend/app/core/config.py` | 32 |
| `backend/app/services/detector.py` | 21, 533–556, 2096–2125 |
| `backend/app/services/capabilities.py` | 11–23 |

test_forensics con puntos sintéticos. Se rechaza la coincidencia ambigua. Sin validación de pesos especializados.

## Laboratorio aislado

| Archivo | Líneas de referencia |
|---|---|
| `backend/scripts/diagnosticar_escena.py` | 22–33, 62–66 |
| `backend/scripts/lab_metrics.py` | 1–68 |
| `backend/models/experimental/.gitkeep` | vacío |
| `backend/videos/diagnostico/.gitkeep` | vacío |
| `.gitignore` | final |
| `backend/.gitignore` | reglas videos/ |

F1 probado con conteos conocidos y ausencia de etiquetas. No se midió rendimiento con pesos especializados ausentes.

## Adopción y seguridad

| Archivo | Líneas de referencia |
|---|---|
| `backend/app/core/security.py` | 64–67 |
| `backend/app/main.py` | 27–51 |
| `backend/app/services/forensics.py` | 117–121 |
| `docs/PMV.md` | 55–113 |

test_api, test_forensics y test_delivery. Casos 401, 403 y 202, permisos, auditoría y Telegram simulado. Sin purga ni instalación de servicio.

## Cierre documental y vista técnica

| Archivo | Líneas de referencia |
|---|---|
| `docs/README.txt` | 1–6 |
| `docs/PMV.md` | 1–114, 332–fin y ajustes del manual anterior |
| `frontend/js/spec.js` | 1–25 |
| `backend/app/api/forensics.py` | 27–30 |
| `frontend/js/analytics.js` | 1–2, 9 |

test_forensics verifica el acceso y el contenido. node --check se ejecutó en 16 JS. El PDF de referencia se conserva intacto.

## Pruebas añadidas o ampliadas

| Archivo | Líneas de referencia |
|---|---|
| `backend/scripts/test_forensics.py` | 1–79 |
| `backend/scripts/test_camera_sources.py` | 39, 53–55, 72–74 |
| `backend/scripts/test_layout.py` | 1–35 |

Se ejecutaron además test_demo, test_dataset, test_event_fields y test_java_lab. Las 34 pruebas unitarias corresponden a test_demo y test_vision_helpers.
