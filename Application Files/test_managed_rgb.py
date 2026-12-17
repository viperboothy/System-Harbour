import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from managed_rgb import ManagedRGB
from external_rgb import ExternalRGB
from portable import PortableController

class ManagedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.m=ManagedRGB(self.tmp.name)
        self.m.config.mkdir()
    def config(self,detectors):
        (self.m.config/'OpenRGB.json').write_text(json.dumps({'Detectors':{'detectors':detectors}}))
    def test_config_blocks_nzxt(self):
        for d in [{},{'NZXT Kraken':True},{'NZXT Kraken':False,'NZXT RGB':True},[]]:
            self.config(d)
            with self.assertRaises(ValueError):self.m.validate_config()
        self.config({'NZXT Kraken':False,'GPU':True});self.m.validate_config()
    def test_approval_required(self):
        with patch.object(self.m,'listening',return_value=False),patch.object(self.m,'other_running',return_value=False),patch('managed_rgb.subprocess.Popen') as start:
            with self.assertRaises(ValueError):self.m.start(False)
            start.assert_not_called()
    def test_existing_server_not_replaced(self):
        with patch.object(self.m,'listening',return_value=True),patch('managed_rgb.subprocess.Popen') as start:
            with self.assertRaises(ValueError):self.m.start(True)
            start.assert_not_called()
    def test_start_loopback(self):
        self.config({'NZXT Kraken':False,'GPU':True}); proc=Mock();proc.poll.return_value=None
        with patch.object(self.m,'listening',side_effect=[False,True]),patch.object(self.m,'other_running',return_value=False),patch.object(self.m,'binary',return_value='/usr/bin/openrgb'),patch.object(self.m,'flags'),patch('managed_rgb.subprocess.Popen',return_value=proc) as launch:
            self.m.start(True)
            args=launch.call_args.args[0]
            self.assertEqual(args[args.index('--server-host')+1],'127.0.0.1');self.assertIn('--noautoconnect',args)
            self.m.stop();proc.terminate.assert_called_once()
    def test_configure_no_detection(self):
        with patch.object(self.m,'listening',return_value=False),patch.object(self.m,'other_running',return_value=False),patch.object(self.m,'binary',return_value='/usr/bin/openrgb'),patch.object(self.m,'flags'),patch('managed_rgb.subprocess.Popen') as launch:
            self.m.configure();self.assertIn('--nodetect',launch.call_args.args[0]);self.assertIn('--noautoconnect',launch.call_args.args[0])
    def test_demo_no_process(self):
        with patch('managed_rgb.subprocess.Popen') as launch:
            c=PortableController(config=self.tmp.name,demo=True)
            for action in ['external_configure','external_start','external_stop']:self.assertTrue(c.action(action,{'approved':True})['ok'])
            launch.assert_not_called()
    def test_start_scans(self):
        e=ExternalRGB();e.venv=Path(self.tmp.name);p=e.venv/'bin/python';p.parent.mkdir();p.touch()
        with patch.object(e.manager,'start',return_value='started') as start,patch('external_rgb.subprocess.run',return_value=Mock(returncode=0,stdout=json.dumps({'ok':True,'devices':[],'message':'scanned'}))) as run:
            out=e.action('external_start',{'approved':True});self.assertTrue(all(x['ok'] for x in out));start.assert_called_once_with(True);self.assertEqual(json.loads(run.call_args.kwargs['input']),{'action':'scan'})
