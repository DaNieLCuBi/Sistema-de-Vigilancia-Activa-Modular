# VIGÍA · SEM-LIMA-001

Producto mínimo viable del Sistema de Vigilancia Activa Modular.

README general consolidado: [docs/README.txt](docs/README.txt). Este archivo Markdown
es un resumen; el README general vigente para entrega/documentación de la raíz es
el TXT anterior.

## Estado reciente

### Evaluación manual de armas en cuarentena

- Reanálisis forense experimental incluye la opción `Armas · Experimental (cuarentena · 0.65)`, disponible únicamente para ADMIN.
- La opción usa `armas.pt` bajo demanda sobre la captura revisada, con umbral de confianza 0,65.
- El resultado se presenta como pre-evaluación experimental no confirmada y requiere revisión humana.
- El peso permanece en cuarentena; no se conecta al flujo en vivo de Sistema 1, Sistema 2 ni a `Arma + muñeca`.
- `MODELO_ARMAS_PATH` continúa vacío en la configuración operativa.
- La declaración del operador de presencia y gesto de arma se mantiene visible como fuente primaria.
- La detección de `armas.pt` no confirma automáticamente el estado del caso, no genera alertas críticas y no modifica clasificación o conteo CSV.

El selector de forense delega la evaluación manual al endpoint bajo demanda; el procesamiento normal de reanálisis no ejecuta el peso experimental automáticamente.

### Especialistas y cobertura

- La evaluación experimental de especialistas se diseñó para ejecutarse por cámara en configuraciones elegibles de Sistema 1.
- Al cambiar a Sistema 2, los especialistas quedan fuera de esa ejecución.
- El flujo conserva los controles RBAC existentes.

### Oclusión y ocupantes

- Se incorporó una revisión experimental de oclusión/múltiples ocupantes en motocicletas.
- Las segundas pasadas se usan para proponer recortes y marcar `OCLUIDO / PARCIAL`.
- No se inventan conteos ni se declara resuelto el caso #29.

### Gobernanza de armas y casco

- `armas.pt` sustituido en la cuarentena por un candidato YOLOv8m con clases reales `gun` y `knife`.
- La selección no implica aprobación ni validación suficiente para operación.
- Se documentó el falso positivo de `casco.pt` sobre pasamontañas/capucha: P-44 con 71 % y P-97 con 62 %.
- Se mantiene `casco.pt` como Experimental.

## Protección de datos y modelos

No deben modificarse ni reemplazarse:

- `backend/models/best.pt`.
- Contenido de `backend/evidencias/` por el flujo documentado.
- Dataset `real_validated`.
- CSV y modelos Java CART / Weka J48.

SHA-256 esperado de `best.pt`:

`D48A256280A5600E15810A76D82E0248A51168DCFF00437AE9780F14577A6C27`

## Ejecución

Desde la raíz del proyecto:

```bat
.\iniciar_pmv.bat demo
```

Después, actualizar el navegador con `Ctrl + F5`.

## Verificación

Pruebas usadas durante estos cambios:

```bat
cd backend
$env:PYTHONPATH='.'
.\.venv\Scripts\python.exe scripts\test_specialists.py
.\.venv\Scripts\python.exe scripts\test_api.py
```

Compilación Python:

```bat
cd ..
python -m py_compile backend\app\api\monitoring.py backend\app\api\forensics.py backend\app\services\forensics.py backend\app\services\triage.py
```

Comprobación JavaScript:

```bat
cd frontend
Get-ChildItem -Recurse -Filter *.js | ForEach-Object { node --check $_.FullName }
```

El entorno no contiene un repositorio Git operativo en esta ubicación; para revisión de cambios puede usarse control de archivos externo o inicializar/proveer el repositorio correspondiente.

## Documentación relacionada

- [Documentación técnica](docs/Documentacion_Tecnica_Vigilancia_IA.md)
- [Especificación PMV](docs/PMV.md)
- [Cambios PMV](docs/Cambios_PMV.md)
- [Fuentes de modelos experimentales](backend/models/experimental/SOURCES.md)
