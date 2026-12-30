# VIGÍA

Sistema de Vigilancia Activa Modular con Inteligencia Artificial

SENATI 2026 · Seminario Complementario Práctico I

Documentación técnica y arquitectura de software

Daniel Cubillas Zela · Autor

Martin Morales T. · Tutor

Nodo SEM-LIMA-001 · Lima, Perú

Producto mínimo viable para piloto municipal

## 01. Objetivo y alcance del piloto

VIGÍA reúne video de cámaras autorizadas y avisos ciudadanos para priorizar la revisión de incidentes. El operador observa la escena, el funcionario verifica el aviso y el administrador puede reproducir el análisis sin sustituir la evidencia. El agente de campo documenta su intervención.

> Decisión de alcance. El piloto evalúa la utilidad de las alertas, la calidad de los datos y la continuidad del servicio. Ningún resultado impone sanciones ni determina culpabilidad.

### Cómo se usa el nodo

| Vista | Pregunta que responde | Resultado |
|---|---|---|
| S1 · Monitoreo | ¿Qué ocurre ahora en cada cámara? | Video, estado de señal, capacidades actuales y reporte manual autorizado. |
| S2 · Alertas | ¿Qué evidencia originó el aviso? | Evento con ID, origen, hora de Lima, fotografía o video y observaciones. |
| S3 · Analítica | ¿Qué patrones se repiten y qué falta comprobar? | Historial, datos revisados, laboratorio Java y versiones de reanálisis. |
| Aplicativo | ¿Cómo se reporta y atiende el incidente? | Reporte ciudadano y consola restringida para atención en campo. |

### Guía de lectura

Las secciones 02 y 03 presentan requisitos y pruebas. Las secciones 04 a 06 explican la arquitectura, los modelos y los permisos. Las secciones 07 y 08 describen el reanálisis y la custodia. Las secciones 09 y 10 cubren los datos, las decisiones humanas y los sesgos. Las secciones finales reúnen el plan municipal, las pruebas y el procedimiento de demostración.

La rúbrica académica evalúa cuatro dimensiones. Para la sustentación conviene mostrar un cambio de rol, una captura concurrente, un cambio de sistema por cámara y dos versiones derivadas de una misma imagen.

## 02. Requisitos funcionales

Cada requisito se vincula con una acción observable. Las funciones sin modelo validado se presentan como pendientes aunque el sistema ya cuente con la interfaz correspondiente.

| Código | Función | Criterio de aceptación |
|---|---|---|
| RF-01 | Autenticación y control de acceso | Validar JWT y permisos en servidor. Rechazar una sesión inválida con 401 y un rol insuficiente con 403. |
| RF-02 | Gestión de cuentas | ADMIN crea, modifica o retira usuarios, restablece contraseñas y asigna cámaras y permisos de control. |
| RF-03 | Ingesta multicámara | Enumerar fuentes locales, registrar RTSP y MP4 y mantener la captura de cada cámara independiente. |
| RF-04 | Tránsito y seguridad | Seguir personas y vehículos. Distinguir la detección de cuchillos de las funciones pendientes de casco, placa y arma de fuego. |
| RF-05 | Pose y comportamiento | Representar el esqueleto y evaluar movimiento temporal. La proximidad estática por sí sola no confirma una pelea. |
| RF-06 | Perfiles de filtrado operativo | Permitir a ADMIN elegir Conservador, Balanceado o Cobertura alta. Mostrar umbrales, persistencia y tiempos de espera. |
| RF-07 | Visión nocturna | Permitir OFF, AUTO y ON. Evaluar la iluminación antes de la corrección y ensayar en condiciones nocturnas reales. |
| RF-08 | Auditoría y custodia | Vincular evidencia, informe y SHA-256. Una nueva evaluación crea otra versión y requiere revisión humana. |
| RF-09 | Alertas y analítica | Separar avisos de S2, estadísticas de S3 y simulaciones. Registrar el estado de entrega del canal de notificación. |

### Revisión de prioridades

El equipo debe verificar primero quién puede ver cada fuente y qué modelo está activo. Solo después se interpreta el conteo. La falta de un detector es una limitación de cobertura que el operador debe conocer antes de actuar.

## 03. Calidad y trazabilidad de pruebas

| Código | Atributo | Evidencia de aceptación |
|---|---|---|
| RNF-01 | Rendimiento y concurrencia | La captura continúa al procesar IA. Medir FPS de video, FPS de inferencia, latencia y descartes con varias fuentes. |
| RNF-02 | Aceleración | Cambiar CPU y CUDA con permisos de ADMIN. Confirmar el dispositivo activo y medir consumo de VRAM. |
| RNF-03 | Continuidad | Mantener el modo de sala del operador y probar reconexión, renovación de sesión y reinicio controlado. |
| RNF-04 | Seguridad e integridad | Verificar permisos, hash de contraseña, revocación, huellas de evidencia y trazabilidad de accesos. |
| RNF-05 | Mantenibilidad | Separar frontend, API, servicios y persistencia. Repetir el arranque y las pruebas en un entorno limpio. |

### Matriz de comprobación

| Cobertura | Módulos principales | Pruebas en backend/scripts |
|---|---|---|
| RF-01, RF-02, RNF-04 | security.py, auth.py, users.py | test_api.py y test_forensics.py |
| RF-03, RNF-01, RNF-02 | camera_manager.py, shared_model.py | test_camera_sources.py |
| RF-04, RF-05, RF-06 | detector.py, pelea_pose.py, config.py | test_vision_helpers.py y test_forensics.py |
| RF-07, RNF-03 | cameras.py, auth.js, monitoring.js | test_api.py y ensayo de sala pendiente |
| RF-08, RF-09 | reportero.py, forensics.py, dataset.py | test_event_fields.py, test_dataset.py y test_delivery.py |
| RNF-05 | main.py, frontend/js | test_api.py y comprobación de sintaxis JS |

> Una prueba de integración verifica la conexión entre componentes. La precisión de los modelos, la continuidad durante un turno completo y la capacidad de una red municipal requieren ensayos de campo.

## 04. Arquitectura y flujo de información

### Separación de responsabilidades

| Componente | Implementación | Responsabilidad |
|---|---|---|
| Interfaz | frontend/ · HTML, CSS y JavaScript | Presentar las vistas autorizadas, consultar la API y mostrar resultados explicables. |
| API | backend/app/main.py y api/ | Validar identidad y entradas. Coordinar usuarios, cámaras, reportes, analítica y expedientes. |
| Captura | services/camera_manager.py | Leer cada fuente, mantener el último cuadro y publicar video MJPEG sin esperar a cada inferencia. |
| Visión | detector.py, shared_model.py, pelea_pose.py | Compartir pesos, conservar el seguimiento local de cada cámara y aplicar reglas temporales. |
| Evidencia | reportero.py y notificador.py | Guardar imagen, calcular la huella, generar el informe y gestionar notificaciones. |
| Persistencia | database/ y evidencias/ | Mantener eventos, permisos, revisiones, informes y referencias a archivos. |

### Recorrido de un evento

1. La cámara entrega imágenes a su hilo de captura. La cola de inferencia conserva un cuadro para evitar una acumulación de retraso.

2. El detector seleccionado actualiza las observaciones. ByteTrack mantiene la trayectoria dentro de la cámara. Un ID de seguimiento puede cambiar al reiniciar y no identifica legalmente a una persona.

3. Un evento aceptado pasa al trabajador de auditoría. Las colas de eventos y entrega admiten 16 trabajos cada una. Vigilar los descartes y los fallos de entrega.

4. El backend consulta SQLite en el nodo piloto. Antes de trasladar la operación a PostgreSQL se deben verificar migraciones, restauración y capacidad de carga. El servidor de cámaras requiere un solo proceso propietario de los dispositivos.

## 05. Modelos y filtrado operativo

| Motor o peso | Estado en el nodo | Alcance comprobable |
|---|---|---|
| yolo11n.pt | Activo en Sistema 1 | Persona, auto, moto y cuchillo. Un cuchillo no equivale a un arma de fuego. |
| yolo11n-pose.pt | Activo en Sistema 2 | Puntos corporales y seguimiento. Las reglas de pelea utilizan varias observaciones. |
| best.pt | Desactivado | Archivo conservado. No interviene en la inferencia operativa. |
| Cascos y armas de fuego | Pendiente | Falta validar pesos especializados para cascos integrales, placas y armas de fuego. |
| YOLO-World | Desactivado en vivo | Uso opcional en laboratorio con autorización y recursos compatibles. |

### SHA-256 de best.pt

D48A256280A5600E15810A76D82E0248A51168DCFF00437AE9780F14577A6C27

### RF-06 · Perfiles de Filtrado Operativo

| Perfil | General | Movimiento | Armas | Cuadros evento | N_CONFIRMAR sin casco |
|---|---|---|---|---|---|
| Conservador | 0,562 | 0,938 | 0,65 | 5 | 12 |
| Balanceado | 0,450 | 0,750 | 0,65 | 3 | 8 |
| Cobertura alta | 0,270 | 0,450 | 0,65 | 1 | 4 |

Los valores entre 0 y 1 representan umbrales mínimos. Balanceado es el perfil recomendado. Conservador aumenta la persistencia y puede perder un suceso breve. Cobertura alta se reserva para auditoría, donde se acepta revisar más falsos positivos. Ningún perfil clasifica automáticamente a una persona por su presencia.

La espera entre avisos es de 10 segundos para armas y 20 para movimiento o pelea. N_CONFIRMAR solo cuenta observaciones consecutivas de ausencia de casco cuando existe un detector activo. La bandera PERMITIR_ARMAS_EN_POSE está apagada. Una coincidencia entre muñeca y objeto no prueba porte, gesto ni intención.

## 06. Permisos y operación de sala

| Rol | Responsabilidad | Restricción |
|---|---|---|
| OPERADOR | S1 24/7 en fuentes asignadas. Reportar si se habilita | Sin S2, S3, entrenamiento, perfiles ni expediente |
| FUNCIONARIO | S1 y S2. Ajustar fuentes con control, verificar aviso, contexto, cámara y hora de Lima. Coordinar por canal autorizado | Sin reanálisis, exportación forense, splits ni gestión global |
| ADMIN | Gestionar permisos, validar fuentes y perfil. Revisar historial, autorizar exportaciones, ejecutar laboratorio y custodiar la bitácora | Debe documentar la finalidad y justificar cada intervención |
| AGENTE | Consola de campo con cuenta propia. Atender y cerrar según asignación | Sin administración, reanálisis ni entrenamiento |

### Interpretación de los indicadores por cámara

| Indicador | Interpretación operativa |
|---|---|
| 0 detecciones | Modelo activo y muestra reciente sin candidatos de esa clase. No garantiza ausencia. |
| No disponible | Sin motor aplicable, fuente pausada/sintética o función fuera del modo. |
| Desconocido | Cargando, sin datos suficientes, en reconexión o muestra de más de 5 segundos. |
| Experimental | Fuente de demostración o asociación en evaluación. No validar como hecho. |

### Protocolo de actuación

El operador comunica el número del evento y la fuente. El funcionario comprueba hora, lugar, continuidad, calidad y limitaciones de la imagen. Ante una discrepancia solicita revisión y mantiene visible la incertidumbre. El agente autorizado recibe el reporte y documenta la atención. El administrador controla las exportaciones y conserva la bitácora.

Las rutas restringidas validan el permiso en el servidor incluso cuando el botón no está disponible en pantalla. Ante una huella discordante se detiene la revisión y se comunica el incidente al responsable de custodia.

## 07. Reanálisis forense en S3

El administrador introduce el ID de S2 y selecciona el modelo y la región. La evaluación manual usa una copia en memoria. Puede aplicar contraste o recortar persona, cabeza o manos mediante coordenadas relativas. El expediente conserva los parámetros de cada ejecución.

### Ejemplo de lectura de la tarjeta

| Campo | Ejemplo ilustrativo |
|---|---|
| Evento y estado | Evento #19 · Experimental · Requiere revisión humana |
| Modelo utilizado | YOLO11n · Objetos |
| Región analizada | Completa |
| Fecha y hora en Lima | 24 de diciembre de 2026, 15:15:00 |
| Mejora de contraste | No |
| Hallazgos | Una coincidencia de persona y una de motocicleta. Verificar ambas en la imagen. |

> Este ejemplo utiliza datos ficticios para explicar la interfaz. El porcentaje de confianza del detector no representa una probabilidad de culpabilidad.

### Cómo interpretar el resultado

OpenCV informa de dimensiones y brillo. No busca objetos. Si un detector no encuentra coincidencias, la tarjeta explica las limitaciones de cobertura. Pose estática permite observar una postura, pero no confirmar una pelea. El informe de Gemini, si está habilitado y autorizado, es un borrador. Una ejecución interrumpida o fallida queda separada de un resultado sin detecciones.

Los controles Copiar permiten obtener cada huella completa. El acordeón «Ver detalle técnico (JSON)» empieza cerrado. Al desplegarlo se inspecciona una corrida. «Exportar expediente JSON» descarga el historial del evento seleccionado.

## 08. Custodia, versiones y exportación

### Dos huellas para dos objetos distintos

| Campo | Qué se verifica | Cuándo se revisa |
|---|---|---|
| evidence_hash_sha256 | Bytes de la imagen registrada originalmente. | Antes de interpretar una evidencia y al comprobar el expediente. |
| digest | JSON canónico de una corrida individual. | Al exportar el historial o contrastar dos versiones. |

La vista abrevia las huellas largas y conserva sus 64 caracteres para copia. Una discrepancia puede indicar cambios, ausencia del archivo o un formato que el reanálisis no admite. Antes de actuar se consulta el original por el canal autorizado.

### Contrato de la API

POST /api/forense/{eid} devuelve 202. Un trabajador CPU separado admite cuatro solicitudes entre activas y en cola. Al saturarse responde 429. El reinicio marca las filas pendientes como interrumpidas. Las corridas se consultan en S3 y permanecen en forensic_runs. El administrador debe volver a solicitar una corrida interrumpida. La CPU y el disco siguen siendo recursos compartidos.

GET /api/forense/{eid}/expediente exporta JSON UTF-8 con event_id, fecha ISO 8601 en Lima, origen, modelo si se conoce, evidence_hash_sha256, integridad, revisión de retención y corridas. Cada registro terminado incluye ID, actor, fecha, modelo, parámetros, versión si hubo inferencia, estado y split experimental. Verificar digest aplicando SHA-256 al JSON de registro con claves ordenadas, UTF-8, sin escape ASCII ni espacios entre separadores. No incluye la fotografía. Transferir originales por canal separado, autorizado y cifrado.

### Revisión independiente

Los archivos de imagen admitidos son JPG, JPEG, PNG y WebP. El proceso no modifica el JPEG capturado, no cierra el incidente y no promueve la predicción al conjunto validado. Si se requiere corregir una etiqueta, se revisa el dato original por el flujo administrativo correspondiente.

Los metadatos de auditoría se guardan en audit_log con actor cuando hay sesión válida, rol, hora, método, ruta parametrizada y resultado HTTP. La bitácora no almacena cuerpos, secretos ni tokens. Un 202 constata la admisión, no el éxito del modelo. La tabla local no es inmutable ante un administrador de base de datos. Replicar fuera del nodo con permisos separados para una adopción real.

## 09. Diccionario de las 17 columnas

La unidad de análisis es un evento o una muestra. En el CSV los campos desconocidos se conservan vacíos. Un cero solo representa una medición válida y observada.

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

## 10. Ética y análisis de datos

### Qué puede aprender el árbol

Java CART y Weka J48 trabajan sobre tablas en S3. No procesan píxeles ni controlan cámaras. El backend también consulta en Python un árbol CART exportado al registrar eventos para sugerir un nivel. Presentar por separado sugerencia, severidad original, factores observados y decisión humana. Nunca interpretar una predicción como identificación de un infractor.

Separar simulación Java, muestras operativas sin revisar, experimentos y real_validated. El CSV validado continúa en 17 columnas. Un dato no observado queda vacío. La presencia de un objeto no prueba gesto_arma. El sistema no promociona corridas al dataset. Solo mediante revisión humana independiente de la evidencia original se puede corregir la ficha existente. Congelar la división temporal al comparar modelos y evitar duplicados por huella entre entrenamiento y prueba.

### Dos ocupantes en motocicleta

Se leyó el archivo local backend/laboratorio/eventos_cruce.csv de 3 000 eventos simulados. Se seleccionaron las filas cuyo tipo_objeto es MOTO y cuyo campo ocupantes vale 2. El denominador incluye todas las etiquetas del grupo, incluso NORMAL.

| Etiqueta | Eventos | Porcentaje del grupo |
|---|---|---|
| NORMAL | 313 | 71,1 % |
| SOSPECHOSO | 39 | 8,9 % |
| ALERTA | 88 | 20,0 % |
| Total | 440 | 100,0 % |

> 88 ÷ 440 = 20,0 %. El 19,7 % corresponde a la referencia aportada. La diferencia es de 0,3 puntos porcentuales. No se dispone de una base equivalente para explicar la diferencia y ninguna cifra mide el riesgo real de la población de Lima.

No se debe inferir peligrosidad por viajar acompañado. Un falso positivo puede llevar a intervenir a una persona inocente. Para evaluar el sistema se revisan también los casos omitidos, la iluminación, el ángulo de captura y la calidad de la evidencia.

## 11. Privacidad y continuidad municipal

### Finalidad y protección de datos

Marco de referencia: Ley N.° 29733, su Reglamento aprobado por D.S. N.° 016-2024-JUS y la Directiva de videovigilancia aprobada por R.D. N.° 02-2020-JUS/DGTAIPD. Antes del piloto, la municipalidad debe validar la base jurídica, finalidad declarada, información al público, gestión de derechos, responsable del tratamiento, minimización del campo visual y transferencias externas. Limitar acceso por función y conservar solo durante el periodo aplicable. Esta propuesta técnica no constituye una certificación jurídica.

RETENCION_DIAS propone 30 días para revisar la conservación de cada expediente desde su captura. Es un parámetro piloto sujeto a aprobación legal local. No hay eliminación automática. Antes de purgar, revisar obligaciones de conservación, solicitudes de autoridad y bloqueos por investigación. Documentar doble autorización, alcance en réplicas y copias, fecha y constancia de disposición. Si existe una reserva, suspender la purga y fijar nueva revisión. Acordar por separado los plazos de los registros de acceso y de los experimentos.

### Contingencias

MIN_FREE_MB reserva 1024 MiB por defecto para admitir reanálisis. Con poco espacio, S3 advierte y la API responde 507. El control no protege por sí solo el volumen de la cámara. Supervisar espacio y crecimiento diario, alertar al 80 % y escalar al 90 %. No sobrescribir evidencias para liberar capacidad. Usar un volumen separado y copias cifradas verificadas por restauración.

Si se pierde RTSP, la fuente intenta reconectar. Mantener vigilancia alternativa y registrar el periodo sin imagen. Si Gemini operativo falla, conservar el informe local de metadatos y revisar manualmente. Si Telegram falla, verificar la alerta local y comunicar por radio. Las colas son volátiles y no garantizan reenvío. El reanálisis Gemini fallido se registra como error y permite solicitar otra versión local.

Reinicio propuesto en Windows: configurar el Programador de tareas bajo una cuenta de servicio de mínimo privilegio. Al inicio ejecutar el Python del entorno con -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8766 --workers 1 desde la raíz. No iniciar una segunda instancia. Reiniciar cada minuto hasta tres intentos ante fallo, alertar y revisar logs si persiste. Validar acceso USB en esa sesión. No se ha instalado una tarea persistente.

### Separación de ambientes

La orden de demo aísla USB 2 y los MP4 identificados como demo o polígono. Las demás cámaras siguen su política normal. Para una prueba municipal separar además DB, equipos, credenciales, redes y carpetas de evidencias. Usar clips con consentimiento, desactivar canales externos y vigilar que no haya escrituras cruzadas.

## 12. Plan municipal de 30 a 60 días

### Secuencia de validación

| Periodo | Actividades | Producto de control |
|---|---|---|
| Días 1 a 7 | Delimitar zonas, permisos, responsables, señalización y canales autorizados. Probar restauración y desconexión. | Acta de preparación y lista de riesgos. |
| Días 8 a 30 | Operar dos cámaras con turnos diurnos y nocturnos. Comparar detecciones con etiquetas humanas. | Registro de incidencias, errores y rendimiento por cámara. |
| Días 31 a 60 | Ampliar solo si se cumplen los controles aprobados. Reevaluar sesgos y pendientes. | Dictamen de continuidad, corrección o suspensión. |

### Criterios propuestos

Criterios propuestos de aceptación: 100 % de controles RBAC y huellas de la muestra correctos, cero mezclas de datos y cero sanciones automáticas. Medir disponibilidad objetivo de 99 %, FPS de video e IA, latencia p95 de recepción local objetivo menor de 5 s, falsos avisos por hora, precisión, recall y F1 por clase. Exigir al menos 50 positivos y 100 negativos difíciles por capacidad antes de proponer su activación, con precisión y recall piloto de 0,90 o más y revisión de incertidumbre. Son metas propuestas, no resultados. Detener ante una fuga, una huella discordante o una función sin validar presentada como operativa.

### Dimensionamiento y presupuesto de referencia

| Escenario para dos cámaras | Supuesto de dimensionamiento | Reserva ilustrativa en soles |
|---|---|---|
| CPU existente | 6–8 núcleos, 16 GB RAM, SSD de 1 TB. Medir capacidad antes de ampliar | S/ 0 de equipo si se reutiliza + S/ 800 de reserva de almacenamiento y respaldo |
| GPU/CUDA | Mismo equipo compatible, NVIDIA de 8–12 GB VRAM y fuente adecuada | S/ 2 000 GPU + S/ 500 adecuación + S/ 800 respaldo = S/ 3 300 |
| Servicio mensual | 0,15 kW CPU o 0,30 kW GPU promedio durante 720 h a S/ 0,80 por kWh | S/ 86,40 CPU o S/ 172,80 GPU |

Ejercicio presupuestal sin cotización comercial. Excluye cámaras, obras, red, licencias, soporte, personal, almacenamiento remoto y servicios de IA. Sustituir los supuestos por mediciones, tarifa municipal y cotizaciones antes de adquirir.

## 13. Verificación y entrega

### Archivos de la revisión

| Archivo | Modificación |
|---|---|
| frontend/js/forensics.js | Líneas 3–76 y 77–127. Traducción de hallazgos, tarjeta, copia de huellas, JSON opcional y exportación. |
| frontend/css/styles.css | Líneas 63–75. Rejilla adaptable, contraste, ajuste de texto y controles de custodia. |
| docs/Documentacion_Tecnica_Vigilancia_IA.md | Fuente maestra de la entrega institucional. |
| docs/Documentacion_Tecnica_Vigilancia_IA.pdf | Edición PDF con portada, secciones y marcadores. |

### Comprobaciones de esta entrega

| Prueba | Resultado |
|---|---|
| node --check | 16 archivos JavaScript sin errores de sintaxis. |
| test_forensics.py | Aprobada. Control de roles, dos versiones con hashes propios, hora de Lima y original conservado en prueba aislada. |
| test_api.py y test_portal.py | Aprobadas. Permisos, acceso al frontend y flujo de reporte en entornos temporales. |
| Vista S3 en navegador | Datos ficticios en 390, 720, 960 y 1366 px sin desbordamiento horizontal. Se comprobó la apertura del JSON y el inicio de descarga. |

### Demostración en Windows

Desde la raíz, ejecutar .\iniciar_pmv.bat demo y abrir http://127.0.0.1:8766/. Actualizar con Ctrl + F5 e ingresar como ADMIN. En S2 tomar el ID de una fotografía histórica autorizada. En S3 ejecutar OpenCV y comprobar la hora, las dos huellas y el detalle técnico. Una nueva ejecución crea una versión experimental.

La demostración de USB 2 no aísla las demás fuentes. No usar datos personales reales en una exposición. Las pruebas de interfaz no acreditan la precisión de modelos pendientes.

## 14. Fuentes y control de edición

### Material del proyecto

| Fuente | Aporte al documento maestro |
|---|---|
| Documentacion_Evaluacion_Arquitectura_Vigilancia_IA.pdf | Guía académica de cinco páginas. Estructura RF/RNF, actores, módulos, arquitectura y criterios de evaluación. |
| PMV.md | Operación actual, perfiles de filtrado, límites de modelos, análisis tabular y propuesta de piloto. |
| README.txt | Acceso al nodo, documentación operativa y advertencia sobre el alcance de demo. |
| Cambios_PMV.md | Trazabilidad por módulo, pruebas previas y alcance de las modificaciones. |

### Huella del PDF original de evaluación

91C077DC7266F2C65EB2FF6F4FE189CD68568757C5C0ACA55E5FF480D8134007

La edición institucional consolida los requisitos vigentes y mantiene el PDF de evaluación sin modificaciones. La edición técnica previa se conserva en docs/respaldo/. La vista técnica integrada del aplicativo continúa consultando PMV.md. Esta entrega no modifica el backend, los pesos ni los datos validados.

### Referencias normativas

Ley N.° 29733, Ley de Protección de Datos Personales. Texto disponible en el Servicio de Administración Tributaria de Lima.

Reglamento aprobado mediante Decreto Supremo N.° 016-2024-JUS. Autoridad Nacional de Protección de Datos Personales.

Directiva de tratamiento de datos personales mediante sistemas de videovigilancia. Resolución Directoral N.° 02-2020-JUS/DGTAIPD.

La municipalidad debe revisar la normativa aplicable, los plazos y los canales de transferencia antes de utilizar imágenes de personas en campo.

## 15. Modelos y rendimiento medido

### Estado de los pesos locales

Sistema 1 utiliza YOLO11n y Sistema 2 utiliza YOLO11n Pose con ByteTrack. Los tres especialistas están descargados y aislados. Véase la sección 16. YOLO-World y armas en Pose siguen apagados.

yolo11n.pt   /   Activo   /   SHA-256

0EBBC80D4A7680D14987A577CD21342B65ECFD94632BD9A8DA63AE6417644EE1

yolo11n-pose.pt   /   Activo   /   SHA-256

869E83FCDFFDC7371FA4E34CD8E51C838CC729571D1635E5141E3075E9319DC0

best.pt   /   Desactivado   /   SHA-256

D48A256280A5600E15810A76D82E0248A51168DCFF00437AE9780F14577A6C27

### Medición local con NVIDIA GeForce RTX 4060

Dos fuentes MP4 de prueba a 30 FPS, una por sistema, con la escena bus.jpg de Ultralytics. El script benchmark_stream.py mide ocho segundos después del calentamiento. Las cifras de video corresponden a JPEG publicados por el servidor. La IA procesa cuadros alternos.

| Métrica | Antes | Después |
|---|---|---|
| FPS de video por fuente | 30,1 y 30,1 | 30,1 y 30,1 |
| Inferencias por segundo por fuente | 15,0 y 15,0 | 15,0 y 15,0 |
| Pico de VRAM asignada por PyTorch | 85,84 MB | 86,48 MB |
| Pico de RAM residente del proceso | 1 837,24 MB | 1 867,88 MB |

### Alcance de la comparación

Se mantuvo la tasa de video en esta prueba corta. Los picos de memoria incluyen ambos sistemas y pueden variar entre ejecuciones. La VRAM indicada excluye la memoria reservada por el controlador. No se midió la latencia del navegador ni el costo de los tres especialistas. La sección 16 describe las pruebas individuales posteriores.

## 16. Auditoría de especialistas · 24 de diciembre de 2026

Los tres pesos descargados en backend/models/experimental/ permanecen en CUARENTENA / NO_PROMOVER. En demo y operación figuran como «No disponible (Pendiente)». No se habilitaron rutas ni claves de validación. Las huellas locales coinciden con las publicadas en Hugging Face.

### casco.pt · Apache-2.0

https://huggingface.co/sharathhhhh/safetyHelmet-detection-yolov8/resolve/main/best.pt

SHA-256  06297f6c2d27bd157297866e526710e8ffc06b5c04da28ab77db949e805c141c

Clases {"0": "With helmet", "1": "  Without helmet"}. Tamaño de archivo en bytes 6246570. Rendimiento aislado 64.12 FPS y 14.0 MiB de VRAM de PyTorch.

### placas.pt · MIT

https://huggingface.co/Koushim/yolov8-license-plate-detection/resolve/main/best.pt

SHA-256  2d95861825bb4184404344c9cf809f40fd31dba785fe54e8ba5b9a3583789822

Clases {"0": "license_plate"}. Tamaño de archivo en bytes 6248291. Rendimiento aislado 157.12 FPS y 14.0 MiB de VRAM de PyTorch.

### armas.pt · MIT

https://huggingface.co/Sai9391/Weapon-detection-yolov8m/resolve/main/model/yolo_v8m_best(65).pt

SHA-256 494d5b023a3b8a88b46ed73530959548758361a3e336e1700f5ded949a3b6f36

Licencia MIT declarada por el publicador. Clases reales {"0": "gun", "1": "knife"}; YOLOv8m, 25,857,478 parámetros y 52,027,410 bytes. Estado: CUARENTENA / NO_PROMOVER. El checkpoint anterior con clase anónima se conserva como armas_clase0_cuarentena.pt (SHA-256 2631a282bc9fe4bf10af87f1ea6a89b2c15f756e22a8c35f24a3e2303243caa6).

Criterio de promoción: clases explícitas verificadas (`pistol`, `handgun`, `gun`, `rifle` o equivalencia documentada), F1 y tasa de falsos positivos aceptables en negativos difíciles independientes (celulares, botellas, gorras, reflejos y manos/objetos cotidianos), auditoría reproducible, custodia/licencia y aprobación ADMIN explícita mediante bandera. El candidato no puede activar Sistema 1 ni correlación `Arma + muñeca` por defecto. Antes de promoción se deben fijar umbrales, conjunto de validación aprobado y responsables; una detección no confirma porte, gesto ni intención.

#### Diagnóstico documentado de falsos positivos de casco

En la auditoría visual experimental se registró que `casco.pt` marcó `CON CASCO` sobre pasamontañas/capucha en `ID:P-44` con 71 % de confianza y en `ID:P-97` con 62 % de confianza. Son ejemplos de confusión visual entre cobertura facial/capucha y casco; no validan presencia de casco de protección ni deben interpretarse como evidencia operativa. Este hallazgo refuerza el estado Experimental: el especialista no está aprobado para reglas operativas ni para cambiar conteos o alertas. Cualquier promoción exige evaluación independiente por persona/vehículo, negativos difíciles, revisión humana y criterio documentado.

### Método y límites

Ultralytics 8.4.216 sobre RTX 4060. Los tres pesos tienen estructura compatible con YOLOv8n, C2f, SPPF y Detect, con unos 3 millones de parámetros. El YAML no declaró escala. Resolución de entrenamiento 640. Se confirmó FP16 con quantize=16. Rendimiento aislado sobre bus.jpg con 5 calentamientos y 60 repeticiones. No extrapolar al video multicámara.

Prueba de presencia por imagen a 0,65 con diagnosticar_escena.py. Seis escenas de COCO128 y un automóvil de OpenALPR. El conjunto incluye celulares, gorra, botella, reflejos, un casco integral y una matrícula estadounidense. Los siete fotogramas incluyen el arranque en frío. No se evaluó precisión por caja ni OCR.

| Peso | Resultado | FPS de diagnóstico | VRAM MiB |
|---|---|---|
| casco.pt | 1 acierto de presencia y 6 negativos. Falta evaluar sin casco por persona | 3,74 | 16,55 |
| placas.pt | 1 omisión y 6 negativos. En control adicional se detectó la placa con recorte a 0,35 y 0,65. El cuadro completo falló en ambos umbrales | 3,69 | 16,55 |
| armas.pt | Código 2. La clase numérica 0 carece de semántica verificable. Sin sustitución por cuchillo | Sin medición válida | Sin medición válida |

El resultado de casco por cuadro no garantiza asociación correcta de ocupantes. En una escena adicional con personas fuera de una moto hubo etiquetas sin casco. Para el piloto se requiere validación independiente por persona y vehículo, matrícula peruana, oclusión, iluminación variable y falsos positivos por hora. Para armas se requiere un checkpoint con clases explícitas y ejemplos positivos autorizados.
