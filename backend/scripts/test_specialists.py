"""Offline checks with fake bytes and synthetic tracks only."""
import hashlib
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from app.core import config
from app.services.capabilities import status
from app.services.detector import DetectorVial
from app.services.pelea_pose import PoseDisplay


class Pilot(unittest.TestCase):
    def test_pin(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(config, "BASE", Path(tmp)):
            file = Path(tmp)/"models"/"experimental"/"casco.pt"
            file.parent.mkdir(parents=True)
            file.write_bytes(b"fake")
            digest = hashlib.sha256(b"fake").hexdigest()
            with patch.dict(os.environ, LAB_SHA256_CASCO=digest, LAB_ORIGEN_CASCO="fixture",
                            LAB_LICENCIA_CASCO="test"):
                self.assertEqual(config.checkpoint_info("casco",file)["sha256"],digest)
                self.assertIsNone(config.checkpoint_info("armas",file))
                file.write_bytes(b"changed")
                self.assertIsNone(config.checkpoint_info("casco",file))

    def test_classes(self):
        mapped = DetectorVial._mapear_clases(["helmet","nohelmet","license_plate","pistol","knife"])
        self.assertEqual(list(mapped.values()),["casco","sin_casco","placa","arma_fuego","arma_blanca"])

    def test_modes(self):
        cam = SimpleNamespace(test=False, experimental=True, status="En vivo", ai_status="Activa",
                              capability_snapshot=(time.monotonic(),False,{"placa":0}))
        self.assertEqual(status(cam,False)["placa"],"Experimental")
        self.assertEqual(status(cam,False)["arma_fuego"],"No disponible")
        self.assertEqual(status(cam,True)["placa"],"No disponible")

    def test_experimental_history(self):
        from app.services.capabilities import DemoSession
        lab = DemoSession()
        fake = SimpleNamespace(experimental_limits={"n_confirmar":8},especialistas={
            "placas":{"modelo":"placas.pt","sha256":"a"*64}},experiment_hits=[
            ("placas","PLACA DETECTADA","M-1",.8),("placas","PLACA DETECTADA","M-1",.6)])
        for t in (1,2,3):
            lab.update(fake,"hora",t)
        self.assertEqual(len(lab.history),1)
        self.assertEqual(lab.history[0]["confianza"],.8)
        self.assertNotIn("SIN CASCO",lab.scene)
        lab.update(fake,"otra",14)
        self.assertEqual(lab.total["PLACA DETECTADA"],2)

    def test_filter(self):
        view = PoseDisplay()
        one = [{"track_id":1,"box":[10,10,50,100]}]
        two = [{"track_id":1,"box":[20,10,60,100]}]
        obs = {1:{"keypoints":np.ones((17,2))*15}}
        view.update(0,one,obs,{1:"indicio"})
        obs[1]["keypoints"] *= 2
        people,points,labels = view.update(.07,two,obs,{})
        self.assertEqual(labels[1],"indicio")
        self.assertTrue(10 < people[0]["box"][0] < 20)
        self.assertTrue(15 < points[1]["keypoints"][0,0] < 30)
        self.assertEqual(obs[1]["keypoints"][0,0],30)
        self.assertEqual(view.update(.8,two,obs,{})[2][1],"normal")


if __name__ == "__main__":
    unittest.main()
