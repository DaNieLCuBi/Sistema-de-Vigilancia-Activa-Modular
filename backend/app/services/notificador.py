# notificador.py
import os
import requests
from ..core import config

def __getattr__(name):
  if name in ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID'):
    return getattr(config,name)
  raise AttributeError(name)

def telegram_settings():
  with config.credential_lock:
    return tuple(globals().get(k,getattr(config,k)) for k in ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID'))

from ..core.config import (

    TELEGRAM_CONNECT_TIMEOUT_SECONDS,
    TELEGRAM_READ_TIMEOUT_SECONDS,
    NODO_COORDENADAS,
    NODO_ID,
    NODO_UBICACION,
)


def _error_redactado(error):
  detalle = str(error)
  for secreto in telegram_settings():
    if secreto:
      detalle = detalle.replace(secreto, "[REDACTED]")
  return detalle[:240]


def _registrar_error_respuesta(operacion, response, respuesta):
  if isinstance(respuesta, dict):
    codigo = respuesta.get("error_code", response.status_code)
    descripcion = respuesta.get("description", "sin descripción")
  else:
    codigo = response.status_code
    descripcion = "respuesta JSON inválida de Telegram"
  descripcion = _error_redactado(descripcion)
  print(
      f"[TELEGRAM] {operacion} rechazado "
      f"(HTTP {response.status_code}, error_code={codigo}): {descripcion}"
  )


def _variables_faltantes():
  TELEGRAM_BOT_TOKEN,TELEGRAM_CHAT_ID=telegram_settings()
  faltantes = []
  if not TELEGRAM_BOT_TOKEN:
    faltantes.append("TELEGRAM_BOT_TOKEN")
  if not TELEGRAM_CHAT_ID:
    faltantes.append("TELEGRAM_CHAT_ID")
  return faltantes


def formatear_mensaje_alerta(
    event_id, confianza, detalles, severidad, resumen, sha256="", placa="NO_VERIFICADA"
):
  detalles = detalles or {}
  tipo_evento = detalles.get("tipo_evento", "EVENTO")
  prefijo = (
      "🚨 ALERTA PRIORITARIA"
      if detalles.get("inmediato")
      else "🚨 ALERTA CONFIRMADA"
  )
  lineas = [
      f"{prefijo} | {NODO_ID} | {event_id}",
      f"Ubicación: {NODO_UBICACION} ({NODO_COORDENADAS})",
      f"Evento: {detalles.get('motivo', tipo_evento)}",
      f"Severidad: {severidad} | Confianza: {float(confianza):.0%}",
  ]
  ids_involucrados = detalles.get("ids_involucrados", [])
  if ids_involucrados:
    lineas.append(
        "IDs involucrados: "
        + ", ".join(str(track_id) for track_id in ids_involucrados)
    )
  if detalles.get("persistencia_frames") is not None:
    lineas.append(
        "Persistencia: "
        f"{detalles['persistencia_frames']}/"
        f"{detalles.get('persistencia_requerida', 0)} frames consecutivos "
        f"| Acciones pose: {detalles.get('pose_action_hits', 0)}"
    )
  lineas.extend([
      f"Placa: {placa}",
      f"Ocupantes: {detalles.get('pasajeros', 0)} "
      f"(Casco: {detalles.get('con_casco', 0)} | "
      f"Sin casco: {detalles.get('sin_casco', 0)})",
      f"SHA256: {sha256}",
      "",
      f"Informe:\n{resumen}",
  ])
  return "\n".join(lineas)


def enviar_alerta_telegram(mensaje, ruta_imagen):
  TELEGRAM_BOT_TOKEN,TELEGRAM_CHAT_ID=telegram_settings()
  faltantes = _variables_faltantes()
  if faltantes:
    print(f"[TELEGRAM] Variables de entorno ausentes: {', '.join(faltantes)}.")
    return False
  try:
    # Limpiamos asteriscos y comillas invertidas por si vienen del dashboard
    mensaje_limpio = mensaje
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
    with open(ruta_imagen, "rb") as foto:
      payload = {"chat_id": TELEGRAM_CHAT_ID, "caption": mensaje_limpio[:500]}
      files = {"photo": foto}
      response = requests.post(
          url,
          data=payload,
          files=files,
          timeout=(TELEGRAM_CONNECT_TIMEOUT_SECONDS, TELEGRAM_READ_TIMEOUT_SECONDS),
      )
      try:
        respuesta = response.json()
      except ValueError:
        respuesta = None
      if (
          response.status_code == 200
          and isinstance(respuesta, dict)
          and respuesta.get("ok") is True
      ):
        for start in range(500,len(mensaje_limpio),2000):
          r=requests.post(url.replace('/sendPhoto','/sendMessage'),
              data={'chat_id':TELEGRAM_CHAT_ID,'text':mensaje_limpio[start:start+2000]},
              timeout=(TELEGRAM_CONNECT_TIMEOUT_SECONDS,TELEGRAM_READ_TIMEOUT_SECONDS))
          if r.status_code!=200 or not r.json().get('ok'):
            return False
        print("[TELEGRAM] Alerta y evidencia enviadas con éxito.")
        return True
      else:
        _registrar_error_respuesta("sendPhoto", response, respuesta)
        return False
  except (OSError, ValueError, requests.RequestException) as e:
    print(
        f"[TELEGRAM] Falló sendPhoto "
        f"({type(e).__name__}): {_error_redactado(e)}"
    )
    return False


def enviar_documento_telegram(ruta_archivo, descripcion=""):
  TELEGRAM_BOT_TOKEN,TELEGRAM_CHAT_ID=telegram_settings()
  faltantes = _variables_faltantes()
  if faltantes:
    print(f"[TELEGRAM] Variables de entorno ausentes: {', '.join(faltantes)}.")
    return False
  ruta_abs = os.path.abspath(ruta_archivo)
  if not os.path.exists(ruta_abs):
    print(f"[TELEGRAM] No existe el archivo: {ruta_abs}")
    return False
  try:
    desc_limpia = descripcion.replace("*", "").replace("`", "")
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument"
    with open(ruta_abs, "rb") as doc:
      payload = {"chat_id": TELEGRAM_CHAT_ID, "caption": desc_limpia[:1020]}
      files = {"document": (os.path.basename(ruta_abs), doc, "text/plain")}
      response = requests.post(
          url,
          data=payload,
          files=files,
          timeout=(TELEGRAM_CONNECT_TIMEOUT_SECONDS, TELEGRAM_READ_TIMEOUT_SECONDS),
      )
      try:
        respuesta = response.json()
      except ValueError:
        respuesta = None
      if (
          response.status_code == 200
          and isinstance(respuesta, dict)
          and respuesta.get("ok") is True
      ):
        print("[TELEGRAM] Historial TXT enviado con éxito.")
        return True
      else:
        _registrar_error_respuesta("sendDocument", response, respuesta)
        return False
  except (OSError, ValueError, requests.RequestException) as e:
    print(
        f"[TELEGRAM] Falló sendDocument "
        f"({type(e).__name__}): {_error_redactado(e)}"
    )
    return False

def probar_telegram():
  token,chat=telegram_settings()
  if not token or not chat:
    return False,'Faltan credenciales de Telegram'
  try:
    response=requests.post(f'https://api.telegram.org/bot{token}/sendMessage',
        data={'chat_id':chat,'text':f'Prueba de conexión · {NODO_ID} · Telegram operativo.'},
        timeout=(5,10),allow_redirects=False)
    if response.status_code==200 and response.json().get('ok') is True:
      return True,'Telegram confirmó el envío de prueba'
    return False,f'Telegram rechazó la solicitud (HTTP {response.status_code})'
  except requests.ConnectionError:
    return False,'No se pudo conectar con api.telegram.org'
  except (requests.RequestException,ValueError,AttributeError):
    return False,'No se pudo confirmar el envío de prueba'
