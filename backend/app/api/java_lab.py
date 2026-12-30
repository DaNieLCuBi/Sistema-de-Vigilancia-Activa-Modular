"""Run only the four bundled classroom programs, independently of live triage."""
import csv
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from ..core.security import admin
from .risk import LAB, simulated

router = APIRouter(prefix="/api/s3", dependencies=[Depends(admin)])
LOCK = threading.Lock()
CLASSES = dict(generador="GeneradorEventos", recursividad="Recursividad",
               arbol="ArbolDecision", weka="ConWeka")
CSV = "eventos_cruce.csv"


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modulo: Literal["todos", "generador", "recursividad", "arbol", "weka"] = "todos"


def jdk():
    suffix = ".exe" if os.name == "nt" else ""
    bins = []
    if os.getenv("JAVA_HOME"):
        bins.append(Path(os.environ["JAVA_HOME"]) / "bin")
    if compiler := shutil.which("javac"):
        bins.append(Path(compiler).parent)
    bins.extend(Path.home().glob(".vscode/extensions/redhat.java*/jre/*/bin"))
    for folder in bins:
        pair = [folder / (tool + suffix) for tool in ("javac", "java")]
        if all(f.is_file() for f in pair):
            return pair
    raise FileNotFoundError("No se encontraron javac y java. Instala JDK 17 o superior y configura JAVA_HOME o PATH. Reinicia el servidor.")


def metrics(out):
    values = {}
    patterns = {
        "exactitud_prueba": r"(?m)^Exactitud:\s*([\d.,]+)\s*%",
        "exactitud_weka": r"(?im)^\s*Correctly Classified Instances\s+\d+\s+([\d.,]+)\s*%",
    }
    for key, pattern in patterns.items():
        if match := re.search(pattern, out):
            values[key] = float(match[1].replace(",", "."))
    if match := re.search(r"SOSPECHOSO/ALERTA:\s*(\d{2}:\d{2}).*?\((\d+) eventos\)", out):
        values.update(hora_pico=match[1], eventos_pico=int(match[2]))
    if match := re.search(r"Poda:\s*(\d+)\D+(\d+) nodos", out):
        values.update(nodos_antes=int(match[1]), nodos_despues=int(match[2]))
    return values


def count_csv(path):
    if not path.is_file():
        raise FileNotFoundError("Falta eventos_cruce.csv. Ejecuta primero el generador.")
    with path.open(encoding="utf-8", newline="") as stream:
        return sum(1 for _ in csv.DictReader(stream))


def run_module(key, work):
    start = time.perf_counter()
    name = CLASSES[key]
    result = dict(archivo=name+".java", estado="ok", salida_consola="", stderr="", metricas={})
    try:
        cp = [str(work)]
        if key == "weka":
            missing = []
            for dep in ("weka", "bounce"):
                jars = sorted((LAB/"lib").glob(dep+"*.jar"))
                if not jars:
                    missing.append(dep+".jar")
                else:
                    cp.append(str(jars[0].resolve()))
            if missing:
                result.update(estado="aviso", mensaje="Weka J48 no se ejecutó. Coloca en backend/laboratorio/lib/ los archivos que faltan: "+", ".join(missing)+". Luego pulsa Ejecutar Weka J48.")
                return result
        compiler, java = jdk()
        src = LAB/"src"/result["archivo"]
        classpath = os.pathsep.join(cp)
        args = ["3000", CSV] if key == "generador" else [CSV]
        if key != "generador" and not (work/CSV).exists():
            count_csv(work/CSV)
        # Keep Weka's package cache inside this run, including on restricted Windows accounts.
        jvm_options = [f"-Duser.home={work}", f"-DWEKA_HOME={work / 'wekafiles'}"] if key == "weka" else []
        steps = [
            ("compilación", [compiler, "-J-Dfile.encoding=UTF-8", "-J-Dstderr.encoding=UTF-8", "-encoding", "UTF-8",
                             "-proc:none", "-cp", classpath, "-d", work, src], 25),
            ("ejecución", [java, *jvm_options, "-Xss8m", "-Xmx384m", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",
                           "-Dstderr.encoding=UTF-8", "-Duser.language=en", "-Duser.country=US",
                           "-cp", classpath, name, *args], 45),
        ]
        for phase, cmd, limit in steps:
            proc = subprocess.run(cmd, cwd=work, timeout=limit, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
            result["salida_consola"] += proc.stdout
            result["stderr"] += proc.stderr
            if proc.returncode:
                result.update(estado="error", mensaje=f"Error de {phase} en {name} (código {proc.returncode}).")
                return result
        result["metricas"] = metrics(result["salida_consola"])
        if key == "generador":
            total = count_csv(work/CSV)
            if total != 3000:
                raise ValueError(f"Se generaron {total} filas. Se esperaban 3000. Se conserva el CSV anterior.")
            result["metricas"]["total_eventos"] = total
    except subprocess.TimeoutExpired as exc:
        result.update(estado="error", mensaje=f"{name} superó {limit} s en {phase}.")
        for field, data in (("salida_consola", exc.stdout), ("stderr", exc.stderr)):
            if data:
                result[field] += data.decode("utf-8", "replace") if isinstance(data,bytes) else data
    except (OSError, ValueError, csv.Error) as exc:
        result.update(estado="error", mensaje=str(exc))
    finally:
        result["tiempo_ms"] = round((time.perf_counter()-start)*1000)
    return result


@router.post("/ejecutar-java")
def execute(body: Selection):
    start = time.perf_counter()
    response = dict(estado="ok", tiempo_ms=0, modulos={}, metricas={}, avisos=[])
    if not LOCK.acquire(blocking=False):
        return dict(response, estado="error", mensaje="Ya hay una ejecución Java en curso. Espera a que termine.")
    try:
        keys = list(CLASSES) if body.modulo == "todos" else [body.modulo]
        with tempfile.TemporaryDirectory(dir=LAB, prefix="ejecucion-") as folder:
            work = Path(folder)
            if "generador" not in keys and (LAB/CSV).is_file():
                shutil.copyfile(LAB/CSV, work/CSV)
                response["metricas"]["total_eventos"] = count_csv(work/CSV)
            for key in keys:
                item = run_module(key, work)
                response["modulos"][key] = item
                if item["estado"] == "aviso":
                    response["avisos"].append(item["mensaje"])
                elif item["estado"] == "error":
                    response["estado"] = "error"
                    if key == "generador":
                        break
                else:
                    response["metricas"].update(item["metricas"])
            if response["modulos"].get("generador", {}).get("estado") == "ok":
                os.replace(work/CSV, LAB/CSV)
                simulated.cache_clear()
    except (OSError, ValueError, csv.Error) as exc:
        response.update(estado="error", mensaje=str(exc))
    finally:
        LOCK.release()
        response["tiempo_ms"] = round((time.perf_counter()-start)*1000)
    return response
