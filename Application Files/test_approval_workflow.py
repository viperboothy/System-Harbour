import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from external_rgb import ExternalRGB
from managed_rgb import ManagedRGB
from portable import PortableController

class ApprovalWorkflowTests(unittest.TestCase):
    def test_verification_is_bound_to_binary_and_selected_detectors(self):
        with TemporaryDirectory() as tmp:
            m=ManagedRGB(tmp);m.config.mkdir();binary=m.base/'OpenRGB.AppImage';binary.write_text('app');binary.chmod(0o700)
            m.atomic_json(m.config/'OpenRGB.json',{'Detectors':{'detectors':{'NZXT':False,'GPU':True}}})
            m.atomic_json(m.base/'approved-detectors.json',['GPU'])
            self.assertEqual(m.verified_detectors(),[])
            self.assertTrue(m.remember_verified());self.assertEqual(m.verified_detectors(),['GPU'])
            binary.write_text('updated app');self.assertEqual(m.verified_detectors(),[])
            m.invalidate_verification();self.assertFalse((m.base/'verified-detectors.json').exists())
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.e=ExternalRGB();self.e.venv=Path(self.tmp.name);p=self.e.venv/'bin/python';p.parent.mkdir();p.touch()
        self.m=Mock(spec=ManagedRGB);self.e.manager=self.m
        self.m.binary.return_value='/tmp/OpenRGB.AppImage';self.m.running.return_value=False;self.m.listening.return_value=False;self.m.other_running.return_value=False;self.m.gui=None
        self.m.is_nzxt_detector.side_effect=lambda k:k=='NZXT';self.m.start.return_value='started'
    def test_no_approval_is_pending_not_failure(self):
        self.m.detector_config.return_value=({}, {'NZXT':False,'GPU':False});self.m.approved_detectors.return_value=[]
        r=self.e.startup()[0];self.assertTrue(r['ok'] and r['pending']);self.m.start.assert_not_called()
    def test_unverified_config_never_autostarts(self):
        self.m.detector_config.return_value=({}, {'NZXT':False,'GPU':True});self.m.approved_detectors.return_value=['GPU'];self.m.verified_detectors.return_value=[]
        self.assertTrue(self.e.startup()[0]['pending']);self.m.start.assert_not_called()
    def test_verified_start_invalidates_before_scan_and_renews_on_success(self):
        self.m.detector_config.return_value=({}, {'NZXT':False,'GPU':True});self.m.approved_detectors.return_value=['GPU'];self.m.verified_detectors.return_value=['GPU']
        def scan(*args):
            self.m.invalidate_verification.assert_called_once();self.e.devices=[{'usable':True,'nzxt':False}];return [{'ok':True,'output':'scan'}]
        with patch.object(self.e,'action',side_effect=scan): self.assertTrue(self.e.startup()[0]['ok'])
        self.m.remember_verified.assert_called_once()
    def test_optional_ram_read_never_enables_new_suggestions(self):
        with patch.object(self.e,'check_inventory',return_value=[{'ok':True,'output':'read'}]) as read,patch.object(self.e,'repair_all',return_value=[{'ok':True,'output':'scan'}]) as repair:
            self.e.action('external_repair_all',{'approved':True,'auto_config':True,'read_ram':True,'detectors':['GPU']})
            read.assert_called_once_with(privileged=True);repair.assert_called_once_with(True,None,True,['GPU'])
    def test_unified_scan_disables_automatic_start_until_requested_success(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            c.action('external_repair_all',{'approved':True,'unified':True})
            self.assertFalse(c.startup_options['openrgb'])
            c.action('external_repair_all',{'approved':True,'unified':True,'start_on_launch':True})
            self.assertTrue(c.startup_options['openrgb'])
    def test_ui_stages_exact_matches_without_enabling_and_names_approval(self):
        s=Path(__file__).with_name('interface.html').read_text()
        self.assertIn('Approve selected hardware &amp; start RGB',s)
        self.assertIn('(approved.length?approved:exact)',s)
        self.assertIn('detectors,read_ram:readRam,unified:true,start_on_launch:startOnLaunch',s)
