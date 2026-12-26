import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import hardware_inventory as h
from external_rgb import ExternalRGB
from managed_rgb import ManagedRGB

class AutomaticSetupTests(unittest.TestCase):
    def setUp(self):
        self.e=ExternalRGB(); self.m=Mock(spec=ManagedRGB); self.e.manager=self.m
        self.m.running.return_value=False; self.m.listening.return_value=False; self.m.other_running.return_value=False; self.m.gui=None
        self.m.binary.return_value='/tmp/OpenRGB.AppImage'; self.m.is_nzxt_detector.side_effect=lambda name:'NZXT' in name
        self.e.inventory={'suggestions':[{'name':'GPU','confidence':'exact','kind':'gpu'},{'name':'Generic RAM','confidence':'candidate','kind':'ram'}], 'ram':[{'Manufacturer':'V-Color'}]}
    def test_prepare_no_scan_no_admin_with_cached_ram(self):
        self.m.detector_config.return_value=({}, {'GPU':False,'NZXT':False})
        with patch('external_rgb.ensure_bridge'),patch.object(self.e,'check_inventory',return_value=[]) as check:
            self.assertTrue(self.e.prepare_automatic(True)[0]['ok'])
            check.assert_called_once_with(); self.m.start.assert_not_called(); self.m.auto_configure.assert_not_called()
            self.assertEqual(self.e.automatic_plan(),['GPU'])
    def test_prepare_creates_catalogue_and_requests_admin_only_when_needed(self):
        self.e.inventory['ram']=[]; self.m.detector_config.side_effect=[ValueError(), ({},{'GPU':False})]
        with patch('external_rgb.ensure_bridge'),patch.object(self.e,'check_inventory',return_value=[]) as check:
            self.assertTrue(self.e.prepare_automatic(True)[0]['ok']); self.m.bootstrap_catalogue.assert_called_once()
            self.assertEqual(check.call_count,2);check.assert_called_with(privileged=True);self.m.start.assert_not_called()
    def test_no_approval_no_install(self):
        with patch('external_rgb.ensure_bridge') as bridge:
            self.assertFalse(self.e.prepare_automatic(False)[0]['ok']);bridge.assert_not_called()
    def test_auto_scan_rejects_unmatched_ram(self):
        with patch.object(self.e,'check_inventory',return_value=[]),patch.object(self.e,'repair_all') as repair:
            r=self.e.action('external_repair_all',{'automatic':True,'approved':True,'auto_config':True,'detectors':['GPU','Generic RAM']})
            self.assertFalse(r[0]['ok']);repair.assert_not_called()
    def test_auto_scan_uses_exact_plan(self):
        self.e.devices=[{'type':'GPU','usable':True,'nzxt':False}]
        with patch.object(self.e,'check_inventory',return_value=[]),patch.object(self.e,'repair_all',return_value=[{'ok':True,'output':'ok'}]) as repair:
            self.assertTrue(self.e.action('external_repair_all',{'automatic':True,'approved':True,'auto_config':True,'detectors':['GPU']})[0]['ok'])
            repair.assert_called_once_with(True,None,True,['GPU']);self.m.invalidate_verification.assert_not_called()
    def test_partial_scan_does_not_verify_missing_board(self):
        self.e.inventory['suggestions'].append({'name':'Board','confidence':'exact','kind':'motherboard'})
        self.e.devices=[{'type':'GPU','usable':True,'nzxt':False}]
        with patch.object(self.e,'check_inventory',return_value=[]),patch.object(self.e,'repair_all',return_value=[{'ok':True,'output':'ok'}]):
            r=self.e.action('external_repair_all',{'automatic':True,'approved':True,'auto_config':True,'detectors':['Board','GPU']})
            self.assertTrue(r[-1]['pending']);self.m.invalidate_verification.assert_called_once()
    def test_usb_motherboard_exact_id_only(self):
        board={'board_vendor':'ASUSTeK COMPUTER INC.','board_name':'ROG STRIX B650E-F GAMING WIFI'}
        name='ASUS Aura USB Mainboard Device (0B05 19AF)';cat=[name,'ASUS Aura Motherboard','ASUS Aura USB Generic']
        self.assertEqual(h.recommendations([],[],cat,board,[{'vendor':'0b05','product':'19af'}])[0]['name'],name)
        self.assertEqual(h.recommendations([],[],cat,board,[{'vendor':'0b05','product':'1111'}]),[])
        self.assertEqual(h.recommendations([],[],cat,{'board_vendor':'MSI'},[{'vendor':'0b05','product':'19af'}]),[])
    def test_usb_inventory_reads_sysfs_only(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'1-1';p.mkdir();(p/'idVendor').write_text('0b05');(p/'idProduct').write_text('19af');(p/'product').write_text('Aura')
            self.assertEqual(h.usb_inventory(Path(tmp)),[{'vendor':'0b05','product':'19af','name':'Aura'}])
    def test_automatic_ui_default_and_manual_tools_collapsed(self):
        s=Path(__file__).with_name('interface.html').read_text();self.assertIn('Set up RGB automatically',s);self.assertIn('Manual setup (advanced)',s);self.assertIn('automatic:true,start_on_launch:startOnLaunch',s);self.assertIn("const startOnLaunch=!repair||$('startupRGB').checked",s);self.assertIn("openSettings('rgb')",s)
