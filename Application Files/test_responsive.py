import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, MagicMock
from external_rgb import ExternalRGB
from portable import PortableController

class ResponsiveTests(unittest.TestCase):
    def test_pending_action_skips_monitoring(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            c.pending_actions=1
            with patch.object(c,'run') as run:
                self.assertEqual(c.live_readings(),{'busy':True})
                run.assert_not_called()
    def test_action_counter_cleared_on_exception(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            with patch.object(c,'_action',side_effect=RuntimeError('test')):
                with self.assertRaises(RuntimeError): c.action('scan')
            self.assertEqual(c.pending_actions,0)
    def test_sdk_missing_bridge(self):
        with TemporaryDirectory() as tmp:
            e=ExternalRGB();e.venv=Path(tmp)
            r=e.action('external_check',{})[0]
            self.assertFalse(r['ok']);self.assertIn('bridge missing',r['output'])
    def test_sdk_refused(self):
        with TemporaryDirectory() as tmp:
            e=ExternalRGB();e.venv=Path(tmp);p=e.venv/'bin/python';p.parent.mkdir();p.touch()
            with patch('external_rgb.subprocess.run',return_value=MagicMock(returncode=0)),patch('external_rgb.socket.create_connection',side_effect=ConnectionRefusedError):
                r=e.action('external_check',{})[0]
            self.assertFalse(r['ok']);self.assertIn('not listening',r['output'])
    def test_sdk_tcp_available(self):
        with TemporaryDirectory() as tmp:
            e=ExternalRGB();e.venv=Path(tmp);p=e.venv/'bin/python';p.parent.mkdir();p.touch()
            with patch('external_rgb.subprocess.run',return_value=MagicMock(returncode=0)),patch('external_rgb.socket.create_connection',return_value=MagicMock()):
                r=e.action('external_check',{})[0]
            self.assertTrue(r['ok']);self.assertIn('actual SDK protocol',r['output'])
