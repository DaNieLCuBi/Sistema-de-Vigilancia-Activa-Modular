# VIGÍA · SEM-LIMA-001 · Especificación técnica y arquitectura de software

Fase piloto / PMV. Objetivo municipal propuesto: documentar incidentes de seguridad y orden urbano en zonas autorizadas y facilitar su revisión humana. El nodo no identifica culpables, no emite multas ni autoriza intervenciones automáticas. Los modelos especializados y las condiciones de campo están pendientes de validación.

## 1. Arquitectura y alcance

El navegador usa HTML, CSS y módulos JS del frontend. FastAPI autentica por JWT, comprueba el rol y los permisos por cámara. SQLite es la opción local. PostgreSQL requiere validar la migración y carga antes de un despliegue municipal. Un único proceso administra los dispositivos. La captura mantiene el JPEG más reciente, la inferencia consume una cola de un cuadro y las colas de auditoría y entrega admiten 16 trabajos cada una. Medir FPS de video e inferencia por separado.

S1, S2 y S3 son vistas. Los sistemas de inferencia se eligen por cámara. Sistema 1 usa yolo11n.pt y ByteTrack para persona, auto, moto y cuchillo. La clase cuchillo no demuestra presencia de arma de fuego. Sistema 2 usa yolo11n-pose.pt y una regla temporal sobre movimiento relativo para posibles peleas. Una fotografía no permite probar la secuencia de movimientos.

best.pt permanece desactivado. Armas de fuego, cascos integrales y placas no tienen checkpoint especializado activo. YOLO-World está apagado en vivo. Nunca deducir una infracción por un campo vacío. En S1 y S2 la disponibilidad corresponde al estado actual, no al momento de una alerta histórica.

| Indicador | Interpretación operativa |
|---|---|
| 0 detecciones | Modelo activo y muestra reciente sin candidatos de esa clase. No garantiza ausencia. |
| No disponible | Sin motor aplicable, fuente pausada/sintética o función fuera del modo. |
| Desconocido | Cargando, sin datos suficientes, en reconexión o muestra de más de 5 segundos. |
| Experimental | Fuente de demostración o asociación en evaluación. No validar como hecho. |

## 2. RF-06 · Perfil de Filtrado Operativo

ADMIN cambia un perfil global en Administración. El código conserva los IDs 1, 2 y 3. El perfil 2 es el recomendado. El perfil 3 se reserva por procedimiento para pruebas de laboratorio. No marca personas para revisión por su mera presencia. Los cuadros se cuentan sobre inferencias, no sobre el FPS de la cámara.

| Perfil | General | Movimiento | Armas | Cuadros evento | N_CONFIRMAR sin casco |
|---|---|---|---|---|---|
| Conservador | 0,562 | 0,938 | 0,65 | 5 | 12 |
| Balanceado | 0,450 | 0,750 | 0,65 | 3 | 8 |
| Cobertura alta / Auditoría | 0,270 | 0,450 | 0,65 | 1 | 4 |

Conservador exige más evidencia y puede perder episodios cortos. Cobertura alta admite más candidatos y puede aumentar los falsos positivos. N_CONFIRMAR solo se utiliza para confirmar ausencia de casco con el modelo correspondiente. No activa detectores ausentes. La espera entre alertas repetidas es de 10 s para armas, 20 s para movimiento y 20 s para peleas. El umbral de armas no cambia. El servidor registra el perfil aplicado y la bitácora registra la petición de cambio.

## 3. Matriz de trazabilidad y evaluación

Referencia estructural: Documentacion_Evaluacion_Arquitectura_Vigilancia_IA.pdf. La matriz indica controles comprobables en código y brechas de campo. Las pruebas están en backend/scripts. Una prueba de software no acredita rendimiento municipal ni precisión visual.

| ID y requisito | Módulo principal | Prueba y límite |
|---|---|---|
| RF-01 Autenticación y RBAC | core/security.py, api/auth.py | test_api.py y test_forensics.py, JWT, 401 y 403 |
| RF-02 Cuentas | api/users.py | test_api.py, permisos y revocación |
| RF-03 Ingesta multicámara | services/camera_manager.py, api/cameras.py | test_camera_sources.py, USB simulado, MP4 y alta RTSP pausada |
| RF-04 Tránsito y armas | services/detector.py | test_vision_helpers.py, asociación y umbral. Armas de fuego y casco pendientes |
| RF-05 Pose y pelea | services/pelea_pose.py, services/capabilities.py | test_vision_helpers.py y test_forensics.py, guardia estática y muñecas ambiguas |
| RF-06 Filtrado | core/config.py, detector.py, js/admin.js | test_forensics.py, umbrales y cuadros. test_api.py, cambio solo ADMIN |
| RF-07 Visión nocturna | camera_manager.py, api/cameras.py | test_api.py cubre autorización de ajustes. Falta ensayo nocturno fotométrico OFF/AUTO/ON |
| RF-08 Auditoría y custodia | reportero.py, api/forensics.py | test_vision_helpers.py, test_forensics.py. Probar Gemini externo por separado |
| RF-09 Entrega y analítica | notificador.py, api/risk.py, api/dataset.py | test_delivery.py simula Telegram. test_risk.py y test_dataset.py evalúan S3 |
| RNF-01 Rendimiento concurrente | camera_manager.py, shared_model.py | test_camera_sources.py comprueba entrega. Falta ensayo sostenido con N cámaras |
| RNF-02 Hardware | shared_model.py, api/monitoring.py | test_camera_sources.py, cambio CPU y CUDA si disponible |
| RNF-03 Continuidad | js/auth.js, js/monitoring.js | test_api.py, permisos y sesión. Pendiente prueba 24/7 |
| RNF-04 Seguridad e integridad | core/security.py, main.py, services/forensics.py | test_forensics.py, versiones, hash, bitácora y restricciones |
| RNF-05 Mantenibilidad | main.py, frontend/js, backend/scripts | test_api.py, carga de frontend y node --check. Despliegue municipal pendiente |

Rúbrica del tutor: demostrar 1) permisos con tres sesiones, 2) independencia de video e inferencia, 3) selección de sistemas y disponibilidad real de pesos, 4) seguimiento de una evidencia y su versión derivada. Presentar los límites observados junto a los resultados.

## 4. Matriz RBAC y procedimiento operativo

| Rol | Responsabilidad | Restricción |
|---|---|---|
| OPERADOR | S1 24/7 en fuentes asignadas. Reportar si se habilita | Sin S2, S3, entrenamiento, perfiles ni expediente |
| FUNCIONARIO | S1 y S2. Ajustar fuentes con control, verificar aviso, contexto, cámara y hora de Lima. Coordinar por canal autorizado | Sin reanálisis, exportación forense, splits ni gestión global |
| ADMIN | Gestionar permisos, validar fuentes y perfil. Revisar historial, autorizar exportaciones, ejecutar laboratorio y custodiar la bitácora | Debe documentar la finalidad y justificar cada intervención |
| AGENTE | Consola de campo con cuenta propia. Atender y cerrar según asignación | Sin administración, reanálisis ni entrenamiento |

SOP. 1) OPERADOR registra el hecho y comunica el ID. 2) FUNCIONARIO contrasta evidencia y cámara, comprueba el lugar y registra incertidumbre. 3) ADMIN compara huellas y decide si procede un reanálisis. 4) El responsable humano contrasta fuentes y autoriza el cierre o la derivación. 5) Registrar entrega, finalidad, destinatario, acceso y plazo. Ante una huella inválida aislar el expediente, conservar el original y comunicar la incidencia.

## 5. Reanálisis manual, expediente e interoperabilidad

En S3, ADMIN introduce el ID de S2 y elige imagen completa o recorte manual de persona, cabeza o manos. Las coordenadas x, y, ancho y alto son fracciones de la imagen entre 0 y 1. Probar primero OpenCV local. El contraste se aplica a una copia. Se admiten JPG, PNG y WebP. El video requiere una extracción autorizada independiente.

POST /api/forense/{eid} devuelve 202. Un trabajador CPU separado admite cuatro solicitudes entre activas y en cola. Al saturarse responde 429. El reinicio marca las filas pendientes como interrumpidas. Las corridas se consultan en S3 y permanecen en forensic_runs. El administrador debe volver a solicitar una corrida interrumpida. La CPU y el disco siguen siendo recursos compartidos.

Opciones locales: opencv, yolo11n y pose_estatico. Los pesos experimentales se ofrecen con identificadores fijos y verificación de huella. yolo_world_opcional requiere recursos compatibles instalados. Gemini exige habilitación de laboratorio, clave y consentimiento explícito por envío. Su borrador no es una etiqueta validada. Ningún resultado cambia la disponibilidad de las cámaras. No reenviar una imagen identificable a proveedores externos sin evaluación y autorización institucional.

GET /api/forense/{eid}/expediente exporta JSON UTF-8 con event_id, fecha ISO 8601 en Lima, origen, modelo si se conoce, evidence_hash_sha256, integridad, revisión de retención y corridas. Cada registro terminado incluye ID, actor, fecha, modelo, parámetros, versión si hubo inferencia, estado y split experimental. Verificar digest aplicando SHA-256 al JSON de registro con claves ordenadas, UTF-8, sin escape ASCII ni espacios entre separadores. No incluye la fotografía. Transferir originales por canal separado, autorizado y cifrado.

Los metadatos de auditoría se guardan en audit_log con actor cuando hay sesión válida, rol, hora, método, ruta parametrizada y resultado HTTP. La bitácora no almacena cuerpos, secretos ni tokens. Un 202 constata la admisión, no el éxito del modelo. La tabla local no es inmutable ante un administrador de base de datos. Replicar fuera del nodo con permisos separados para una adopción real.

## 6. Ética, privacidad y alcance real de Machine Learning

Java CART y Weka J48 trabajan sobre tablas en S3. No procesan píxeles ni controlan cámaras. El backend también consulta en Python un árbol CART exportado al registrar eventos para sugerir un nivel. Presentar por separado sugerencia, severidad original, factores observados y decisión humana. Nunca interpretar una predicción como identificación de un infractor.

En el ejemplo de referencia aportado, dos ocupantes en moto se asociaban con 19,7 % de ALERTA. Al filtrar el CSV simulado local por MOTO y ocupantes = 2 se obtuvieron 88 ALERTA, 39 SOSPECHOSO y 313 NORMAL, es decir 88/440 = 20,0 %. Son muestras de simulación. No extrapolar a Lima ni usar el número de ocupantes como prueba de conducta. Los falsos positivos perjudican a las personas y consumen recursos de emergencia.

Separar simulación Java, muestras operativas sin revisar, experimentos y real_validated. El CSV validado continúa en 17 columnas. Un dato no observado queda vacío. La presencia de un objeto no prueba gesto_arma. El sistema no promociona corridas al dataset. Solo mediante revisión humana independiente de la evidencia original se puede corregir la ficha existente. Congelar la división temporal al comparar modelos y evitar duplicados por huella entre entrenamiento y prueba.

Marco de referencia: Ley N.° 29733, su Reglamento aprobado por D.S. N.° 016-2024-JUS y la Directiva de videovigilancia aprobada por R.D. N.° 02-2020-JUS/DGTAIPD. Antes del piloto, la municipalidad debe validar la base jurídica, finalidad declarada, información al público, gestión de derechos, responsable del tratamiento, minimización del campo visual y transferencias externas. Limitar acceso por función y conservar solo durante el periodo aplicable. Esta propuesta técnica no constituye una certificación jurídica.

## 7. Adopción municipal y continuidad

RETENCION_DIAS propone 30 días para revisar la conservación de cada expediente desde su captura. Es un parámetro piloto sujeto a aprobación legal local. No hay eliminación automática. Antes de purgar, revisar obligaciones de conservación, solicitudes de autoridad y bloqueos por investigación. Documentar doble autorización, alcance en réplicas y copias, fecha y constancia de disposición. Si existe una reserva, suspender la purga y fijar nueva revisión. Acordar por separado los plazos de los registros de acceso y de los experimentos.

MIN_FREE_MB reserva 1024 MiB por defecto para admitir reanálisis. Con poco espacio, S3 advierte y la API responde 507. El control no protege por sí solo el volumen de la cámara. Supervisar espacio y crecimiento diario, alertar al 80 % y escalar al 90 %. No sobrescribir evidencias para liberar capacidad. Usar un volumen separado y copias cifradas verificadas por restauración.

Si se pierde RTSP, la fuente intenta reconectar. Mantener vigilancia alternativa y registrar el periodo sin imagen. Si Gemini operativo falla, conservar el informe local de metadatos y revisar manualmente. Si Telegram falla, verificar la alerta local y comunicar por radio. Las colas son volátiles y no garantizan reenvío. El reanálisis Gemini fallido se registra como error y permite solicitar otra versión local.

Reinicio propuesto en Windows: configurar el Programador de tareas bajo una cuenta de servicio de mínimo privilegio. Al inicio ejecutar el Python del entorno con -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8766 --workers 1 desde la raíz. No iniciar una segunda instancia. Reiniciar cada minuto hasta tres intentos ante fallo, alertar y revisar logs si persiste. Validar acceso USB en esa sesión. No se ha instalado una tarea persistente.

La orden de demo aísla USB 2 y los MP4 identificados como demo o polígono. Las demás cámaras siguen su política normal. Para una prueba municipal separar además DB, equipos, credenciales, redes y carpetas de evidencias. Usar clips con consentimiento, desactivar canales externos y vigilar que no haya escrituras cruzadas.

## 8. Anexo ejecutivo · Piloto de 30 a 60 días

Días 1–7: permisos, señalización, inventario, revisión jurídica, roles, simulacro de desconexión, restauración y acotación de zonas. Días 8–30: dos cámaras controladas en turnos diurnos y nocturnos con revisión humana diaria. Días 31–60: ampliar solo tras aprobar los controles. Comparar por cámara, luz, clase y dispositivo con etiquetas independientes.

Criterios propuestos de aceptación: 100 % de controles RBAC y huellas de la muestra correctos, cero mezclas de datos y cero sanciones automáticas. Medir disponibilidad objetivo de 99 %, FPS de video e IA, latencia p95 de recepción local objetivo menor de 5 s, falsos avisos por hora, precisión, recall y F1 por clase. Exigir al menos 50 positivos y 100 negativos difíciles por capacidad antes de proponer su activación, con precisión y recall piloto de 0,90 o más y revisión de incertidumbre. Son metas propuestas, no resultados. Detener ante una fuga, una huella discordante o una función sin validar presentada como operativa.

| Escenario para dos cámaras | Supuesto de dimensionamiento | Reserva ilustrativa en soles |
|---|---|---|
| CPU existente | 6–8 núcleos, 16 GB RAM, SSD de 1 TB. Medir capacidad antes de ampliar | S/ 0 de equipo si se reutiliza + S/ 800 de reserva de almacenamiento y respaldo |
| GPU/CUDA | Mismo equipo compatible, NVIDIA de 8–12 GB VRAM y fuente adecuada | S/ 2 000 GPU + S/ 500 adecuación + S/ 800 respaldo = S/ 3 300 |
| Servicio mensual | 0,15 kW CPU o 0,30 kW GPU promedio durante 720 h a S/ 0,80 por kWh | S/ 86,40 CPU o S/ 172,80 GPU |

Ejercicio presupuestal sin cotización comercial. Excluye cámaras, obras, red, licencias, soporte, personal, almacenamiento remoto y servicios de IA. Sustituir los supuestos por mediciones, tarifa municipal y cotizaciones antes de adquirir.

<!-- FIN ESPECIFICACION -->

## Análisis y diseño del nodo

El objetivo del nodo SEM-LIMA-001 es mantener una sesión de captura por fuente autorizada. S1 presenta video, S2 consulta eventos y S3 agrega conteos. Las vistas son independientes del sistema de inferencia seleccionado para cada cámara.

| Ubicación | Responsabilidad |
|---|---|
| backend/app | FastAPI, JWT, permisos, persistencia, captura, inferencia y auditoría |
| backend/models, backend/videos y backend/evidencias | Pesos, archivos MP4 y capturas con SHA-256 |
| backend/.venv y backend/scripts | Entorno local, iniciador y pruebas |
| backend/_legacy_respaldo | Código anterior, materiales de prueba y copias originales fuera del servidor estático |
| frontend | HTML, CSS y módulos JavaScript |
| docs | Documento de diseño y referencias históricas |
| iniciar_pmv.bat y requirements.txt | Arranque local e instalación desde la raíz |

### Sistemas por cámara

| Valor de API | Uso | Selección |
|---|---|---|
| MODO_SISTEMA_1 | Sistema 1 · Tránsito y seguridad | Perfil de tránsito sin trabajador de pose |
| MODO_SISTEMA_2 | Sistema 2 · Comportamiento y esqueleto | Perfil de pose con seguimiento de personas |

El administrador selecciona un perfil en la tarjeta de S1 o en Administración. PUT /api/cameras/{id}/modo recibe el campo modo. La base conserva la elección mediante el indicador pose para mantener compatibilidad. Las fuentes nuevas usan el segundo perfil por defecto. Cada fuente conserva su propio ByteTrack. Los pesos se comparten por ruta y dispositivo. El segundo perfil utiliza las cajas y puntos clave del modelo de pose en una sola pasada. Al cambiar desde S1 se espera la finalización del trabajador anterior y se sustituye el detector sin cerrar la captura. La edición completa desde Administración sí reinicia la fuente. Las categorías disponibles dependen de los pesos instalados.

### Aceleración y continuidad

GET /api/estado devuelve dispositivo solicitado, disponibilidad de CUDA y estado de transición. POST /api/dispositivo acepta el campo dispositivo con cpu o cuda:0. Cada cámara real recarga su propio motor en el siguiente ciclo. La captura continúa durante la recarga. Los identificadores de seguimiento se reinician. Los acumulados se conservan al usar el botón de motor. La sesión usa CUDA FP16 o CPU FP32 mediante quantize de Ultralytics. El cambio es temporal. INFERENCE_DEVICE=auto selecciona CUDA cuando existe y cpu fuerza el procesador al arrancar. Medir FPS en el hardware y las fuentes finales.

### Matriz de autorización

| Función | ADMIN | FUNCIONARIO | OPERADOR |
|---|---|---|---|
| S1 y mosaico | Todas | Asignadas | Asignadas, renovación continua |
| Encuadre, zoom y enfoque | Sí | Con permiso de control | No |
| Reportar | Sí | Sí | Si se habilita |
| S2 e informes | Sí | Cámaras asignadas | No |
| S3 y gestión de usuarios | Sí | No | No |
| Ver telemetría de motor | Sí | Sí | No |
| Cambiar motor, sistema, perfil de filtrado y Telegram | Sí | No | No |

### Entrega de reportes

Copiar backend/.env.example a backend/.env y completar las variables autorizadas. Para las tres credenciales de integración prevalece backend/.env. Las demás variables del proceso tienen prioridad. Solo ADMIN puede consultar los indicadores enmascarados, guardar cambios o probar Telegram desde Administración. Los campos vacíos conservan su valor. El cambio se aplica al próximo envío o consulta sin reiniciar. Reiniciar para leer cambios. El trabajador registra la evidencia antes de encolar el envío. Las fuentes sintéticas quedan excluidas de Telegram. En Administración, Sin verificar indica ausencia de confirmación, En cola indica espera y Conectado corresponde al último envío aceptado por Telegram. Error indica fallo de entrega, incluso parcial. Los informes largos continúan en mensajes de texto. No hay reintento persistente ni confirmación de lectura del destinatario.

## Flujo de video y medición

La captura publica JPEG sin esperar el análisis. Cada cámara tiene un buzón de una imagen. Si llega otra durante la inferencia, sustituye a la pendiente. Las anotaciones caducan a los 450 ms. El objetivo de 30 FPS depende del origen y del cliente. Los FPS de video en S1 representan la publicación del servidor. La cifra de IA cuenta análisis completados.

VIDEO_WIDTH admite 640 o 960. FRAME_SKIP=0 usa un fotograma de cada dos con hasta tres cámaras reales y uno de cada tres a partir de cuatro. Un entero positivo fija el intervalo. El tamaño de inferencia es 640 para una cámara y 480 para varias. YOLO-World está deshabilitado por defecto. Un modelo local no proporciona categorías que no haya aprendido.

Para reproducir la medición en PowerShell desde la raíz:

~~~powershell
$env:PYTHONPATH="$PWD\backend"
$env:BENCH_SCENE="1"
backend\.venv\Scripts\python backend/scripts/benchmark_stream.py 2 4 8
~~~

Se genera un MP4 de 30 FPS con una imagen de ejemplo de Ultralytics desplazada y una figura móvil. Se alternan los perfiles y se observan los JPEG nuevos durante ocho segundos después del calentamiento. La prueba excluye transporte RTSP, red y renderizado del navegador.

## Inicio en Windows

Desde el directorio del proyecto, abre iniciar_pmv.bat. Mantén la consola abierta. El iniciador usa backend\.venv, inicia FastAPI y abre http://127.0.0.1:8766/ cuando está listo. Para detenerlo pulsa Ctrl+C. Evita ejecutar el dashboard antiguo junto al nuevo si usan la misma cámara.

También puedes arrancar manualmente desde PowerShell en la raíz.

~~~powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8766 --workers 1
~~~

FastAPI sirve frontend/ en la raíz y /api en el mismo origen. backend/_legacy_respaldo/Vista_previa.html es una demostración independiente de lectura con datos ficticios. No está conectada al servidor.

En una instalación nueva configura ADMIN_PASSWORD de forma segura o sigue el aviso inicial. No compartas credenciales.

## Configuración

- Solo ADMIN gestiona cámaras, cuentas, perfil de filtrado, historial de Telegram y reinicios. El funcionario ve S1 y S2 y necesita marcar Ver y Controlar para ajustar una fuente. El operador solo ve S1 y puede reportar si está habilitado.
- En Administración añade un índice USB, una URL rtsp:// o rtsps://, test:3 o el nombre de un MP4 ya copiado en backend/videos. La búsqueda local usa DirectShow si está instalado o sondea hasta USB_LIMIT índices (8 por defecto). No hay exploración de red. Los equipos USB deben estar conectados al servidor.
- Al editar una cámara, deja la fuente vacía para conservarla. Los polígonos ROI se definen en coordenadas normalizadas sobre la imagen encuadrada. El control de enfoque depende del dispositivo. La edición administrativa reinicia la captura y sus acumulados.
- S1 usa MJPEG autenticado. El mosaico recibe todas las fuentes autorizadas por una conexión MJPEG con identificador de cámara por imagen. En S2 habilita el sonido con un clic. La alarma funciona mientras esa vista muestra los informes recientes. S3 suma detecciones por fotograma desde el arranque de las capturas activas.
- El registro anterior y las imágenes se copiaron en backend/registro_alertas.txt y backend/evidencias. S2 consulta solo eventos nuevos con cámara identificada. El botón de enviar historial comparte el archivo completo, incluido el legado, con el chat configurado. Telegram se activa al arrancar con credenciales válidas salvo que TELEGRAM_ENABLED=0. Los eventos de prueba no generan notificaciones automáticas.
- Los tres pesos operativos de backend/models se resuelven desde app/core/config.py. Los módulos originales se conservan en backend/_legacy_respaldo/. La instalación de los scripts usa PYTHONPATH como en las pruebas.

## Instalación con conectividad y despliegue

En un entorno virtual Python 3.12 instala las dependencias y genera las utilidades Tailwind. Verifica la compatibilidad de PyTorch con la GPU del servidor. El CSS local funciona sin npm.

~~~powershell
python -m pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
~~~

Para una base nueva inyecta ADMIN_PASSWORD de 12 a 72 bytes por gestor de secretos. Solo se usa si no hay cuentas. Define PRODUCTION=1, JWT_SECRET aleatoria persistente de al menos 32 caracteres y DATABASE_URL con esquema postgresql+psycopg:// o sqlite:/// y ruta absoluta. En producción el proceso exige SQLAlchemy, PyJWT y bcrypt. Sin esos paquetes el modo local usa sqlite3, JWT HS256 con biblioteca estándar y scrypt. Tras instalar bcrypt el inicio de sesión migra el hash local. No copies la base de demostración al servidor.

Configura GEMINI_API_KEY, TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID únicamente para servicios autorizados. Si se usa un dominio separado configura FRONTEND_ORIGIN y un proxy para /api. Usa TLS, sin almacenamiento en caché ni buffering para MJPEG, un solo worker por nodo y volúmenes persistentes para evidencias, historial y base. Mantén privados el directorio del proyecto y los registros. Las URL RTSP se guardan en la base tal como se introducen. Restringe destinos de red y protege la base y las copias de seguridad. El hash comprueba integridad respecto del registro, sin firma ni almacenamiento inmutable.

Antes de exponer el servicio valida PostgreSQL, renovación prolongada, consumo de GPU por cámara, reconexión RTSP, carga sostenida, colas saturadas e integraciones externas. Los trabajos pendientes en memoria pueden perderse en un corte abrupto. La configuración no ofrece alta disponibilidad.

## Pruebas desde la raíz

~~~powershell
$env:PYTHONPATH="$PWD\backend"
.\backend\.venv\Scripts\python.exe backend/scripts/test_api.py
.\backend\.venv\Scripts\python.exe backend/scripts/test_vision_helpers.py
.\backend\.venv\Scripts\python.exe backend/scripts/preview.py
~~~

Las pruebas de API se ejecutan en un proceso separado con base temporal. También se pueden ejecutar test_camera_sources.py y test_delivery.py en el mismo directorio de scripts. El último comando reconstruye la demostración estática.

## Portal ciudadano y turnos de campo

Abrir /app-ciudadana.html desde el mismo origen que la API. La pantalla de acceso y la barra del panel tienen un enlace. El iniciador local usa 127.0.0.1 y solo es accesible desde el mismo equipo. Para celulares usar un dominio HTTPS con certificado válido y proxy al servidor. Permitir archivos de 12 MB y la cabecera X-Reporte. Configurar JWT_SECRET persistente y VAPID_SUBJECT con un correo institucional en formato mailto antes de registrar los teléfonos. La clave pública push se deriva de la clave del servidor. Su rotación exige volver a suscribirse.

1. ADMIN crea una cuenta AGENTE y marca las cámaras asignadas. En cada cámara puede indicar latitud y longitud para la navegación. El agente no tiene acceso al video en vivo ni al panel S1–S3.
2. Crear una cuenta AGENTE con nombre y contraseña de 12 a 72 bytes. Para una cuenta anterior sin contraseña conocida, cambiarla en Editar. Asignar las cámaras para recibir sus alertas.
3. En el teléfono abrir el perfil e ingresar con la cuenta de agente. La sesión dura una hora. Activar los avisos para el navegador. El selector permite ver casos abiertos o los últimos 100 del historial.
4. Los reportes ciudadanos se guardan como eventos con cid=0, visibles para ADMIN, FUNCIONARIO y todos los agentes en turno. Los eventos de cámara requieren asignación salvo para ADMIN. La toma de un caso es exclusiva. El cierre exige al mismo agente y una foto JPEG. La central puede consultar la evidencia inicial y de cierre en S2. El SHA-256 se calcula sobre los bytes recibidos y se verifica al abrirlos. No constituye una firma digital de identidad.
5. El reporte público envía una foto JPEG o MP4 como cuerpo binario y metadatos JSON UTF-8 en base64 en X-Reporte. Se limita a seis intentos por IP cada diez minutos. Gemini agrega una observación si está disponible. Tanto el contenido como el GPS declarado requieren verificación humana. No hay garantía de atención por una entidad oficial. Antes de un despliegue público definir retención de datos, medidas contra abuso, autoridades responsables y consentimiento. Los informes ciudadanos quedan en S2 y despacho. El flujo de Telegram de las cámaras continúa separado.
6. En Administración → Gestión de Noticias retirar los cuatro ejemplos antes de publicar. El estado del sector muestra comunicados públicos de seguridad y tránsito. El clima usa Open-Meteo para Lima. El directorio y la interfaz se conservan para consulta sin conexión. El envío de reportes y el despacho necesitan red.

Referencias del directorio: https://www.gob.pe/547-telefonos-de-emergencia y https://www.gob.pe/institucion/sutran/noticias/1327039-fiscafono-sutran-la-linea-gratuita-que-te-protege-durante-tus-viajes . Verificar vigencia con las instituciones antes de publicar. SUTRAN se abre con WhatsApp.

Prueba local con PYTHONPATH apuntando a backend y Python del entorno virtual: backend/scripts/test_portal.py. Usa una base temporal sin enviar evidencias reales.

## S3 · Riesgo por evento

En Administración, el usuario ADMIN puede abrir S3 y elegir Historial real o Simulación Java · Mis datos de prueba. La pantalla inicia con el historial completo. Se puede limitar a una fecha de Lima. Para revisar un evento, abrirlo en S2, pulsar Corregir clasificación y seleccionar tipo y nivel. Si se vacían ambos campos, vuelve a regir la sugerencia automática. Se guarda la última revisión con fecha y usuario. El cambio no modifica las imágenes, los informes, la severidad original ni el despacho.

El gráfico agrupa por hora de Lima y representa SOSPECHOSO y ALERTA en segmentos separados. Las etiquetas muestran su suma. Se incluyen las 24 horas, los empates en el máximo y los pendientes en la tabla. La unidad es un registro de evento. Los gráficos de escena y acumulados continúan midiendo detecciones por fotograma. Los reportes reales solo representan incidentes registrados y revisados. Su distribución no estima la frecuencia de incidentes entre todas las personas del cruce.

La simulación usa las etiquetas del CSV completo. La comparación de modelos utiliza únicamente 900 filas de prueba reservadas con la partición Java. La poda de CART y la codificación de categorías de scikit-learn son distintas. Los ejemplos ficticios no sirven como validación en la calle. El generador vuelve a elegir una de tres clases en el 4 % de los casos y puede elegir la misma etiqueta. Esto no impone un límite fijo de exactitud.

### Reproducir la charla

Desde la raíz ejecutar python backend/laboratorio/generar.py con un JDK 17+ y scikit-learn instalado en el Python seleccionado. El servidor utiliza eventos_cruce.csv y resumen.json ya generados y no compila Java durante la captura. El directorio build contiene la traza de recursividad, la búsqueda binaria, el backtracking con poda, el árbol impreso y las predicciones de prueba. Para la comparación adicional colocar weka.jar y bounce.jar en backend/laboratorio/lib y volver a ejecutar el script. ConWeka usa J48 con validación cruzada de diez pliegues, por lo que sus métricas se presentan aparte.

Las rutas GET /api/analytics/riesgo y PUT /api/analytics/revision/{eid} requieren ADMIN. La prueba aislada está en backend/scripts/test_risk.py.


## Clasificación automática y seguimiento

Los cuatro archivos Java se conservan en backend/laboratorio/src. Evaluar.java exporta el árbol podado a cart.json para su lectura en FastAPI. GeneradorEventos y Recursividad trabajan sobre la simulación. ConWeka requiere sus JAR y se usa solo para comparar.

Los eventos se clasifican al registrarse. Cuando falta una variable se evalúan las ramas compatibles. Solo se adopta el resultado CART si coinciden. En caso contrario se usa la severidad de origen. Crítica, alta y urgente equivalen a ALERTA, media a SOSPECHOSO y baja a NORMAL. Un reporte sin verificar permanece por verificar. OTRO indica que no se pudo establecer un tipo más específico. La revisión humana prevalece. El entrenamiento es simulado y la precisión sobre imágenes reales no ha sido validada.

Sin asignar significa que ningún agente ha tomado el caso. El cierre exige intervención registrada. S2, S3 y el portal consultan cambios cada tres segundos. Las imágenes del portal son referenciales.

## Prueba del portal en Android

1. Ejecutar iniciar_pmv.bat. En Administración, editar cada cámara real con dirección, distrito y coordenadas de instalación. Usar GPS únicamente junto a la cámara. Los eventos anteriores sin punto propio muestran en el móvil la posición actual como referencia.
2. Crear un usuario AGENTE y asignarle las cámaras. Las fotos y los videos se solicitan con la sesión del agente. La vista de campo consulta cada segundo mientras está visible y reutiliza resultados si el servidor responde 304. La captura, el análisis y la red suman tiempo adicional.
3. Ejecutar backend/scripts/probar_celular.bat. El túnel temporal publica el portal y permite recibir reportes. Mantener ambas ventanas abiertas durante la prueba. Abrir la URL impresa en Chrome para Android y elegir Instalar aplicación o Añadir a pantalla de inicio. Para empaquetar un APK, pegar esa misma URL en PWABuilder. Un nuevo túnel puede cambiar la URL y dejar inutilizable la instalación anterior.
4. Probar con una foto autorizada, verificar el punto en el mapa y comparar el número de reporte en la cuenta de agente y en S2. Para cerrar el túnel pulsar Ctrl+C. Para una instalación persistente utilizar un dominio HTTPS estable.

## S3 · Laboratorio IA y Recursividad (Java)

Con una cuenta ADMIN, abrir S3 y pulsar **Ejecutar todos los modelos Java**. El servidor busca javac y java en JAVA_HOME, PATH o el JDK de la extensión Java de VS Code. Se recomienda JDK 17 o superior. Al cambiar variables del sistema, reiniciar iniciar_pmv.bat.

POST /api/s3/ejecutar-java recibe un objeto JSON con el campo modulo. Admite todos, generador, recursividad, arbol o weka. Cada ejecución utiliza clases temporales y solo acepta programas predefinidos. Se permiten 25 segundos por compilación y 45 por programa. La consola separa stdout y stderr. Un aviso de dependencias opcionales se distingue de un fallo de compilación.

Para habilitar J48, colocar weka.jar y bounce.jar compatibles en backend/laboratorio/lib y ejecutar Weka J48. Se admiten nombres con versión. Conservar una sola versión de cada dependencia.

El generador usa semilla fija. Publica eventos_cruce.csv mediante reemplazo atómico tras generar 3000 filas. La hora pico reúne SOSPECHOSO y ALERTA. Java presenta el primer máximo y la gráfica muestra todos los empates. El botón de gráficos selecciona la simulación de S3. La comparación guardada en resumen.json pertenece a generar.py y se distingue de los resultados en vivo. La ejecución desde S3 nunca actualiza cart.json ni los expedientes de campo.

Para repetir las pruebas, ejecutar backend/scripts/test_java_lab.py y backend/scripts/test_risk.py con el entorno Python del proyecto y PYTHONPATH apuntando a backend.

## Historial global y clasificación Java en S3

Con ADMIN, seleccionar Historial global o una fecha de Lima. Cada expediente de events cuenta una sola vez por ID, aunque dos reportes compartan la misma fotografía. El archivo registro_alertas.txt se usa como comprobación, sin importarlo como segunda fuente de los mismos eventos. El acumulado por día y origen usa expedientes. Las detecciones por fotograma de la sesión son otra unidad.

GET /api/analytics/riesgo?source=historial&java=true devuelve el historial y, en java, las agregaciones de cart y weka y una comparación por ID. El parámetro source=real admite day en formato AAAA-MM-DD. Los botones de fuente de riesgo actualizan el gráfico horario, el acumulado diario y las tablas por objeto. S3 consulta cambios cada tres segundos mientras está abierto. El primer cálculo requiere JDK y ambos JAR. El proceso reutiliza predicciones de señales idénticas hasta que cambian los archivos fuente, pesos de entrenamiento o dependencias.

Historial.java entrena CART con la partición del laboratorio y J48 con el CSV sintético completo. No se introducen las etiquetas de riesgo del historial como predictores. Se utilizan el tipo de objeto disponible, las señales registradas y una franja día/noche aproximada según la hora. Los campos desconocidos se dejan ausentes. Se ponderan las ramas CART según soporte. Weka gestiona los valores faltantes. La falta de objeto y de indicios relevantes produce SIN_DATOS. Las propuestas se mantienen separadas de S2, de los cierres y de las correcciones humanas. Para medir exactitud en campo se necesitan etiquetas independientes.

## Dataset propio · S3 · Solo ADMIN

Abrir Mi dataset en S3. Las alertas quedan incluidas desde events. Para recoger también ejemplos sin incidentes, abrir una cámara con seguimiento activo, observar la escena en S1 y en S3 pulsar Guardar muestra sin alerta. Se conserva una fila por trayectoria visible sin emitir una alerta, guardar fotografías adicionales ni enviar mensajes. Los ID negativos distinguen estas observaciones. Evitar asignar una etiqueta si no se pudo comprobar la escena. La tabla se actualiza cada cinco segundos mientras está desplegada.

### Diccionario de las 17 columnas

| Campo | Procedencia y unidad |
|---|---|
| id | ID positivo del evento o negativo de la muestra |
| fecha_hora | Instante registrado, convertido a Lima |
| camara | Nombre de la fuente |
| hora | Hora local entre 0 y 23 |
| dia_semana | Día local derivado de la fecha |
| iluminacion | DIA o NOCHE según el brillo medio de la imagen antes de la corrección nocturna. Umbral 65 en gris de 8 bits. No es una medición en lux |
| tipo_objeto | MOTO, AUTO, PEATON, GRUPO_PERSONAS u OTRO |
| ocupantes | Personas asociadas a una moto. No se utiliza el total de la escena |
| casco_peaton | SI o NO cuando existe detección asociada a la cabeza de una persona fuera de la moto |
| placa | VISIBLE, CUBIERTA, SEMICUBIERTA y SIN_PLACA requieren verificación. Detectar una placa solo genera una observación complementaria. NA indica que no aplica |
| agresion | Indicio de pelea o anotación humana. Revisar antes de entrenar |
| gesto_arma | Anotación manual de la acción. Detectar un objeto no confirma un gesto |
| velocidad_kmh | Estimación del último recorrido completo en carril calibrado con zoom 1× |
| permanencia_seg | Tiempo desde la primera observación del ID en la trayectoria local |
| pasadas_30min | Cruces completos entre dos líneas verticales en la ventana de 30 minutos de un mismo ID continuo |
| confianza | Confianza de la detección de 0 a 1. No se usa como predictor ni se atribuye un 100 % a reportes manuales |
| nivel_riesgo | Etiqueta humana de S2 o corrección específica del dataset. Nunca se rellena con la predicción |

### Calibración y límites

En una cámara fija con tráfico transversal, medir sobre el mismo carril la distancia real entre los puntos que coinciden con 1/3 y 2/3 del ancho de la imagen. En Administración, editar la cámara, introducir los metros y guardar. La estimación es 3,6 por distancia entre segundos del cruce. Usar únicamente con video en tiempo real, perspectiva adecuada y calibración verificada. Si cambia el encuadre físico, borrar o recalibrar. Sin distancia no hay velocidad. No utilizar para sanciones. La pérdida del identificador interrumpe las mediciones. No se reconoce a una persona que reaparece con otro ID.

### Etiquetado y evaluación

Revisar cada ejemplo con su evidencia si está disponible. La corrección del dataset se almacena aparte y tiene prioridad en este conjunto. No modifica el expediente original. Las celdas vacías son desconocidas. El CSV completo permite inspeccionar faltantes. El CSV validado excluye registros sin etiqueta, sin señales relevantes y duplicados de huella. En caso de etiquetas contradictorias para la misma huella se excluye todo el grupo. Las señales de prueba marcadas como sintéticas no se incorporan.

El botón de entrenamiento requiere como mínimo de demostración 30 ejemplos válidos y al menos dos casos de cada clase en el tramo de entrenamiento. Es una condición operativa del prototipo, no un umbral de validez estadística. Se reserva aproximadamente el 20 % final por tiempo para prueba sin dividir instantes iguales. EntrenarPropio.java calcula medianas con entrenamiento únicamente y usa DESCONOCIDO para categorías faltantes. Si falta por completo una columna numérica en entrenamiento se utiliza una constante de relleno interna, sin alterar el CSV. Solo entran variables de escena y hora. Los archivos de cada ensayo, incluidas matrices y modelos, se guardan en backend/laboratorio/propios, fuera del frontend. No se reemplazan los modelos activos. Verificar independencia de escenas y usar validación externa antes de considerar despliegue.

### Comprobación de las 17 columnas

La ficha de S3 muestra por separado los cascos de ocupantes, la presencia de arma y la detección de placa. Se conservan como observaciones complementarias en JSON y no se convierten en las variables casco_peaton, gesto_arma ni placa del CSV. La confianza de un reporte manual queda vacía. Sin una etiqueta humana, nivel_riesgo se mantiene vacío. La iluminación se omite ante una imagen prácticamente negra o saturada. Para una pelea con todos los participantes seguidos, la permanencia corresponde al menor tiempo continuo de los involucrados. No se suman cruces individuales como si fueran del grupo.

Para ejecutar una prueba aislada desde PowerShell con backend en PYTHONPATH, usar backend\.venv\Scripts\python.exe -B backend\scripts\check_camera_dataset.py 2. El número final es el índice USB. El ensayo utiliza la cámara, almacenamiento temporal y reportes manuales sin integraciones externas. El script test_event_fields.py comprueba por separado la persistencia de eventos controlados y sus campos ausentes.

## Procedimiento reproducible del laboratorio

Guardar únicamente pesos de procedencia conocida y revisados por TI. Los nombres permitidos bajo backend/models/experimental/ son armas.pt, casco.pt, placas.pt y world.pt. El administrador del servidor fija LAB_SHA256_ARMAS, LAB_SHA256_CASCO, LAB_SHA256_PLACAS o LAB_SHA256_WORLD con la huella hexadecimal en minúsculas verificada contra el proveedor. El hash identifica el peso, no acredita su rendimiento. LAB_GEMINI=false por defecto. No activar servicios externos durante la evaluación local.

PERMITIR_ARMAS_EN_POSE=false y MODELO_ARMAS_PATH vacío mantienen la fusión apagada. Una activación futura requiere aprobación documentada, ruta de armas confiable, huella ARMAS_POSE_SHA256_VALIDADO coincidente y bandera activa. La geometría de las muñecas 9 y 10 usa el mismo cuadro, confianza mínima 0,60 y un solo ID candidato. Solo genera telemetría experimental. No determina porte, amenaza o gesto. No usar la clase de cuchillo como sustituto de arma de fuego.

Desde PowerShell en la raíz. Preparar un CSV de referencia con encabezado frame,presente y una fila por fotograma etiquetado desde 1 con SI o NO. El ejemplo requiere un archivo autorizado y un checkpoint cuyo hash ya esté registrado.

~~~powershell
$env:PYTHONPATH="$PWD\backend;$PWD\backend\scripts"
$py=".\backend\.venv\Scripts\python.exe"
& $py -B backend/scripts/diagnosticar_escena.py backend/videos/diagnostico/prueba.mp4 --experimental armas --etiquetas backend/videos/diagnostico/referencia.csv --frames 300 --device cpu --umbral 0.65
& $py -B backend/scripts/diagnosticar_escena.py backend/videos/diagnostico/celular.jpg --experimental armas --negativo
& $py -B -m unittest test_vision_helpers test_demo
foreach($t in 'test_forensics','test_api','test_camera_sources','test_event_fields','test_dataset','test_risk','test_java_lab','test_portal','test_delivery'){ & $py -B "backend/scripts/$t.py" }
Get-ChildItem frontend/js/*.js,frontend/*.js | ForEach-Object { node --check $_.FullName }
~~~

Cambiar el objetivo a casco o placas y ajustar el umbral de prueba. Para CUDA usar --device cuda:0. La métrica mide presencia por cuadro sobre ejemplos etiquetados, no localización ni identidad. FPS incluye lectura e inferencia. VRAM es el máximo asignado por PyTorch y queda vacío en CPU. F1 queda vacío si no es calculable. Código 2 indica configuración incompleta o entrada inválida. En la prueba negativa, 1 indica candidato inesperado con cobertura disponible. Incluir celulares, herramientas, paraguas y reflejos. Estratificar por iluminación y distancia.

Fuentes oficiales para revisión municipal

- Ley 29733 https://www.sat.gob.pe/transparenciav2/Normas/descargar/LEY%20N%2029733.pdf
- Reglamento https://www.gob.pe/institucion/anpd/normas-legales/6554453-n-016-2024-jus
- Directiva https://www.gob.pe/institucion/anpd/normas-legales/2018480-02-2020-ju-dgtaipd
