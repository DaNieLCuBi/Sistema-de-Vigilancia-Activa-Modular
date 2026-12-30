import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
os.environ.update(PMV_ISOLATED_TEST='1', TELEGRAM_BOT_TOKEN='', TELEGRAM_CHAT_ID='', GEMINI_API_KEY='')
from app.services import camera_manager as cm


class DemoTest(unittest.TestCase):
    def test_aislamiento(self):
        with (tempfile.TemporaryDirectory() as tmp, patch.object(cm.config, 'BASE', Path(tmp)),
              patch.dict(os.environ, VIGIA_DEMO_CAMERAS='USB 2'), patch.object(cm, 'query') as db):
            manager = cm.CameraManager()
            cam = cm.Capture(dict(id=5, name='USB 2', source='2', settings='{}'), manager)
            self.assertTrue(cam.experimental)
            self.assertTrue(cm.demo_source('Otra', 'poligono.MP4'))
            self.assertFalse(cm.demo_source('Otra', '0'))
            for kind in ('ARMA_EN_ESCENA', 'PELEA'):
                self.assertTrue(manager.submit(cam, np.zeros((100,100,3), np.uint8),
                                               dict(id=kind, tipo_evento=kind, confianza=.9)))
                manager.jobs.put(None)
                manager.audit()
            db.assert_not_called()
            self.assertTrue(manager.outbox.empty())
            files = list(Path(tmp).rglob('*.json'))
            self.assertEqual(len(files), 2)
            for file in files:
                record = json.loads(file.read_text(encoding='utf8'))
                self.assertEqual(record['estado'], 'REVISION_HUMANA')
                self.assertFalse(record['validado'])
                self.assertEqual(record['sha256'], hashlib.sha256(file.with_suffix('.jpg').read_bytes()).hexdigest())
