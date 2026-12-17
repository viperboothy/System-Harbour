import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from types import SimpleNamespace as S
from external_rgb import ExternalRGB
from managed_rgb import ManagedRGB
from rgb_sdk import inventory,operate
from test_external import device

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.e=ExternalRGB();self.m=Mock(spec=ManagedRGB);self.e.manager=self.m
        self.m.verified_detectors.return_value=['GPU'];self.m.is_nzxt_detector.return_value=False
        self.m.running.return_value=True
        self.e.inventory={'suggestions':[{'name':'GPU','kind':'gpu','confidence':'exact'},{'name':'ENE','kind':'ram','confidence':'exact'}]}
        self.gpu={'type':'GPU','usable':True,'nzxt':False};self.ram={'type':'DRAM','usable':True,'nzxt':False}
        self.opts={'approved':True,'auto_config':True,'automatic':True,'detectors':['ENE','GPU']}
    def run_setup(self,first,first_devices,second_devices):
        def repair(approved,close,config,detectors):
            self.e.scan_attempted=True
            self.e.devices=first_devices if detectors==['ENE','GPU'] else second_devices
            return [{'ok':first if detectors==['ENE','GPU'] else bool(second_devices),'command':'OpenRGB SDK','output':'scan'}]
        with patch.object(self.e,'check_inventory',return_value=[]),patch.object(self.e,'repair_all',side_effect=repair) as mocked:
            result=self.e.action('external_repair_all',self.opts)
            return result,[x.args[-1] for x in mocked.call_args_list]
    def test_gpu_recovers_when_combined_sdk_fails(self):
        r,calls=self.run_setup(False,[],[self.gpu]);self.assertEqual(calls,[['ENE','GPU'],['GPU']]);self.assertEqual(self.e.devices,[self.gpu]);self.assertTrue(all(x['ok'] for x in r));self.assertIn('Recovered working RGB',r[-1]['output']);self.assertTrue(r[-1]['pending'])
    def test_missing_ram_restores_gpu_only(self):
        r,calls=self.run_setup(True,[self.gpu],[self.gpu]);self.assertEqual(calls,[['ENE','GPU'],['GPU']]);self.assertTrue(all(x['ok'] for x in r))
    def test_success_does_not_restart(self):
        r,calls=self.run_setup(True,[self.gpu,self.ram],[]);self.assertEqual(calls,[['ENE','GPU']]);self.assertEqual(len(self.e.devices),2);self.assertTrue(all(x['ok'] for x in r))
    def test_recovery_failure_is_not_success(self):
        r,calls=self.run_setup(False,[],[]);self.assertFalse(all(x['ok'] for x in r));self.m.invalidate_verification.assert_called_once()
    def test_fallback_after_previous_verification_lost(self):
        self.m.verified_detectors.return_value=[];r,calls=self.run_setup(False,[],[self.gpu]);self.assertEqual(calls,[['ENE','GPU'],['GPU']]);self.assertTrue(all(x['ok'] for x in r))
    def test_no_restart_if_preflight_fails(self):
        with patch.object(self.e,'check_inventory',return_value=[]),patch.object(self.e,'repair_all',return_value=[{'ok':False,'output':'preflight'}]) as repair:
            self.assertFalse(self.e.action('external_repair_all',self.opts)[0]['ok']);repair.assert_called_once();self.m.stop.assert_not_called()
    def test_no_restart_after_nzxt_conflict(self):
        r,calls=self.run_setup(False,[{'type':'DRAM','nzxt':True,'usable':False}],[]);self.assertEqual(calls,[['ENE','GPU']]);self.assertFalse(r[0]['ok'])
    def test_sdk_wait_only_reconnects(self):
        def scan(*args):
            self.e.devices=[self.gpu] if not self.e.devices else [self.gpu,self.ram]
            return [{'ok':True,'output':'scan'}]
        with patch.object(self.e,'action',side_effect=scan) as action,patch('external_rgb.time.sleep'):
            self.e.scan_after_start(['ENE','GPU']);self.assertEqual(action.call_count,2);self.m.start.assert_not_called()
    def test_malformed_ram_does_not_erase_gpu(self):
        ram=device('ENE DRAM');ram.modes=[S(name=None,color_mode=S(name='PER_LED'))];gpu=device('Sapphire',kind='GPU');rows=inventory([ram,gpu]);self.assertFalse(rows[0]['usable']);self.assertTrue(rows[1]['usable']);operate(S(devices=[ram,gpu]),{'action':'apply','key':rows[1]['key'],'mode':'Static','color':'112233'},lambda *x:x);gpu.set_mode.assert_called_once()
    def test_compact_dashboard_and_existing_server(self):
        s=Path(__file__).with_name('interface.html').read_text();self.assertIn("['syncPanel','externalPanel'].includes(section.id)",s);self.assertIn('id="readingsPanel"',s);self.assertIn('Use running OpenRGB',s);self.assertLess(s.index('id="externalPanel"'),s.index('id="channelPanel"'))
