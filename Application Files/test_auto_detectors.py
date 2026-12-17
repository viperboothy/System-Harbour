import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from managed_rgb import ManagedRGB
from external_rgb import ExternalRGB

class AutoDetectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.m=ManagedRGB(self.tmp.name); self.m.config.mkdir()
        self.path=self.m.config/'OpenRGB.json'
        self.data={'Detectors':{'detectors':{'NZXT Kraken':True,'NZXT RGB':True,'Corsair DRAM':False,'GPU A':True,'Other':True},'hid_safe_mode':True},'OtherSetting':{'a':1}}
        self.path.write_text(json.dumps(self.data))
    def test_exact_allowlist_and_backup(self):
        with patch.object(self.m,'listening',return_value=False),patch.object(self.m,'other_running',return_value=False):
            self.m.auto_configure(['Corsair DRAM','GPU A'])
        data=json.loads(self.path.read_text());self.assertEqual(data['Detectors']['detectors'],{'NZXT Kraken':False,'NZXT RGB':False,'Corsair DRAM':True,'GPU A':True,'Other':False});self.assertEqual(data['OtherSetting'],{'a':1});self.assertTrue(data['Detectors']['hid_safe_mode']);self.assertEqual(self.m.approved_detectors(),['Corsair DRAM','GPU A']);self.assertEqual(json.loads(next(self.m.config.glob('OpenRGB.before-auto-*.json')).read_text()),self.data)
    def test_reject_empty_unknown_nzxt(self):
        with patch.object(self.m,'listening',return_value=False),patch.object(self.m,'other_running',return_value=False):
            for names in [[],['NZXT Kraken'],['Missing'],['GPU A','NZXT RGB'],'GPU A']:
                with self.assertRaises(ValueError):self.m.auto_configure(names)
        self.assertEqual(json.loads(self.path.read_text()),self.data)
    def test_active_process_blocks_edit(self):
        with patch.object(self.m,'listening',return_value=True):
            with self.assertRaises(ValueError):self.m.auto_configure(['GPU A'])
        self.assertEqual(json.loads(self.path.read_text()),self.data)
    def test_catalogue_excludes_nzxt(self):
        self.assertEqual(self.m.state()['detector_catalog'],['Corsair DRAM','GPU A','Other'])
    def test_invalid_catalogue(self):
        self.path.write_text('{"Detectors":{"detectors":{"NZXT":true,"GPU":"true"}}}')
        with self.assertRaises(ValueError):self.m.detector_config()
    def test_auto_repair_uses_saved_catalogue_no_gui(self):
        e=ExternalRGB(); e.manager=Mock(spec=ManagedRGB);m=e.manager;m.base=Path(self.tmp.name);m.running.return_value=False;m.listening.return_value=False;m.other_running.return_value=False;m.gui=None;m.binary.return_value='/usr/bin/openrgb'
        with patch('external_rgb.ensure_bridge',return_value='Verified'),patch.object(e,'action',return_value=[{'ok':True,'output':'scanned'}]):
            self.assertTrue(e.repair_all(True,False,True,['GPU A'])[0]['ok'])
        m.auto_configure.assert_called_once_with(['GPU A']);m.configure.assert_not_called();m.start.assert_called_once_with(True)
    def test_auto_requires_selection_before_scan(self):
        e=ExternalRGB(); e.manager=Mock(spec=ManagedRGB);m=e.manager;m.base=Path(self.tmp.name);m.running.return_value=False;m.listening.return_value=False;m.other_running.return_value=False;m.gui=None;m.binary.return_value='/usr/bin/openrgb'
        with patch('external_rgb.ensure_bridge',return_value='Verified'):
            self.assertFalse(e.repair_all(True,False,True,[])[0]['ok'])
        m.start.assert_not_called();m.auto_configure.assert_not_called()
    def test_missing_catalogue_bootstrap_does_not_scan(self):
        e=ExternalRGB(); e.manager=Mock(spec=ManagedRGB);m=e.manager;m.base=Path(self.tmp.name);m.running.return_value=False;m.listening.return_value=False;m.other_running.return_value=False;m.gui=Mock();m.gui.poll.return_value=0;m.gui.wait.return_value=0;m.binary.return_value='/usr/bin/openrgb';m.detector_config.side_effect=[ValueError('missing'),({}, {})]
        with patch('external_rgb.ensure_bridge',return_value='Verified'):
            self.assertFalse(e.repair_all(True,False,True,[])[0]['ok'])
        m.bootstrap_catalogue.assert_called_once();m.configure.assert_not_called();m.start.assert_not_called()
