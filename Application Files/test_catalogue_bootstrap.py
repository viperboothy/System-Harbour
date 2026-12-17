import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from managed_rgb import ManagedRGB

class CatalogueBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.m=ManagedRGB(self.tmp.name); self.m.config.mkdir()
        self.file=self.m.config/'OpenRGB.json'
        self.file.write_text('{"Server":{"port":6742}}')
        self.binary=self.m.base/'OpenRGB.AppImage';self.binary.touch(); self.binary.chmod(0o700)
        for name in ('listening','other_running'):
            patcher=patch.object(self.m,name,return_value=False);patcher.start();self.addCleanup(patcher.stop)
    def test_missing_sandbox_does_not_run(self):
        with patch('managed_rgb.shutil.which',return_value=None),patch('managed_rgb.subprocess.run') as run:
            with self.assertRaisesRegex(ValueError,'Bubblewrap'):self.m.bootstrap_catalogue()
            run.assert_not_called()
        self.assertEqual(json.loads(self.file.read_text()),{'Server':{'port':6742}})
    def test_sandbox_catalogue_disabled_and_preserves_server(self):
        names={'NZXT Kraken':True,**{f'Detector {i}':True for i in range(30)}}
        def fake(cmd,**kwargs):
            self.assertIn('--unshare-all',cmd);self.assertIn('--clearenv',cmd);self.assertIn('--dev',cmd)
            self.assertNotIn('--dev-bind',cmd);self.assertNotIn('--nodetect',cmd)
            self.assertIn('--noautoconnect',cmd);self.assertIn('offscreen',cmd)
            work=Path(cmd[cmd.index('--bind')+1]);(work/'OpenRGB.json').write_text(json.dumps({'Detectors':{'detectors':names}}))
            return Mock(returncode=0)
        with patch('managed_rgb.shutil.which',return_value='/usr/bin/bwrap'),patch('managed_rgb.subprocess.run',side_effect=fake) as run:
            self.assertIn('Detector list ready',self.m.bootstrap_catalogue());run.assert_called_once()
        self.assertEqual(json.loads(self.file.read_text())['Server'],{'port':6742})
        self.assertEqual(self.m.detector_config()[1],{k:False for k in names})
        self.assertEqual(self.m.approved_detectors(),[])
        self.assertTrue(list(self.m.config.glob('OpenRGB.before-catalogue-*.json')))
    def test_failed_sandbox_does_not_fallback_or_modify(self):
        with patch('managed_rgb.shutil.which',return_value='/usr/bin/bwrap'),patch('managed_rgb.subprocess.run',return_value=Mock(returncode=1)) as run:
            with self.assertRaisesRegex(ValueError,'no host scan'):self.m.bootstrap_catalogue()
            run.assert_called_once()
        self.assertEqual(json.loads(self.file.read_text()),{'Server':{'port':6742}})
