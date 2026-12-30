"""Integration test with the installed JDK, isolated DB, CSV and Java classes."""
import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    pwd = secrets.token_urlsafe(20)
    os.environ.update(PMV_ISOLATED_TEST="1", ADMIN_PASSWORD=pwd, GEMINI_API_KEY="",
                      TELEGRAM_BOT_TOKEN="", DATABASE_URL="sqlite:///"+folder.as_posix()+"/test.db")
    from app.main import app
    from app.api import java_lab as lab, risk
    from app.database.db import query
    from app.core.security import issue
    shutil.copytree(lab.LAB/"src", folder/"src")
    shutil.copyfile(lab.LAB/"resumen.json",folder/"resumen.json")
    url = "/api/s3/ejecutar-java"
    with patch.object(lab,"LAB",folder),patch.object(risk,"LAB",folder),patch("app.services.camera_manager.discover",return_value={}),TestClient(app) as client:
        root = {"Authorization":"Bearer "+client.post("/api/auth/login",json=dict(name="admin",password=pwd)).json()["token"]}
        def run(key):
            resp = client.post(url,headers=root,json={"modulo":key})
            resp.raise_for_status()
            return resp.json()
        assert client.post(url,json={}).status_code == 401
        for role in ("AGENTE","FUNCIONARIO","OPERADOR"):
            client.post("/api/users",headers=root,json=dict(name=role,role=role,password=pwd)).raise_for_status()
            user = query("SELECT * FROM users WHERE name=:n",n=role)[0]
            assert client.post(url,headers={"Authorization":"Bearer "+issue(user)},json={}).status_code == 403
        assert client.post(url,headers=root,json={"modulo":"otro"}).status_code == 422
        assert client.post(url,headers=root,json={"modulo":"arbol","args":["test"]}).status_code == 422
        assert run("arbol")["estado"] == "error"
        result=run("todos")
        print(result["tiempo_ms"],result["metricas"])
        assert result["estado"]=="ok" and result["metricas"]["total_eventos"]==3000
        assert result["metricas"]["hora_pico"]=="07:00" and result["metricas"]["exactitud_prueba"]==96.1
        assert result["metricas"]["nodos_antes"]==35 and result["metricas"]["nodos_despues"]==19
        assert "if (" in result["modulos"]["arbol"]["salida_consola"]
        assert result["modulos"]["weka"]["estado"]=="aviso"
        assert "bounce.jar" in result["avisos"][0]
        assert lab.metrics("Correctly Classified Instances     2910       97.00 %")["exactitud_weka"]==97
        for key in lab.CLASSES:
            assert list(run(key)["modulos"])==[key]
        with lab.LOCK:
            assert run("todos")["estado"]=="error"
        with patch.object(lab,"jdk",side_effect=FileNotFoundError("Sin JDK")):
            assert run("arbol")["modulos"]["arbol"]["mensaje"]=="Sin JDK"
        with patch.object(lab.subprocess,"run",side_effect=subprocess.TimeoutExpired("javac",25,output=b"parcial")):
            assert run("arbol")["modulos"]["arbol"]["salida_consola"]=="parcial"
        (folder/"src"/"GeneradorEventos.java").write_text("invalid syntax",encoding="utf8")
        bad=run("todos")
        assert bad["estado"]=="error" and "GeneradorEventos.java" in bad["modulos"]["generador"]["stderr"]
        assert client.get("/api/analytics/riesgo?source=simulado",headers=root).json()["peaks"]==[7,8]
        assert client.get("/api/analytics/riesgo?source=historial",headers=root).json()["total"]==0
        assert not query("SELECT id FROM events")
        print("OK Java, RBAC, errores, timeout, Weka opcional, CSV y aislamiento")
