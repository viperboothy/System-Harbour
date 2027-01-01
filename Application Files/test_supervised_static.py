import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import gpu_cooling as gpu
import test_gpu_fan_control as fixture
import test_static_test as static_fixture

class SupervisedStaticTests(unittest.TestCase):
    def setUp(self):
        self.now=0; self.pci='0000:03:00.0'; self.dev=Path('/fake/device')
        self.observe=Mock(return_value=dict(pwm_raw=102,pwm_max=255,hotspot=45,fan_rpm=1686,zero_rpm_enabled=False))
        self.reset=Mock(return_value={'ok':True,'message':'Factory reset requested.'}); self.detect=Mock(return_value=[])
        self.watch=gpu.StaticWatch(self.observe,self.detect,self.reset,lambda:self.now,lambda _:self.dev)
        self.watch.start(self.pci,40)
    def test_steady_response(self):
        self.assertTrue(self.watch.tick()['holding']); self.assertEqual(self.watch.last['actual_duty'],40); self.reset.assert_not_called()
    def test_timeout_recovers_once(self):
        self.now=60; self.assertFalse(self.watch.tick()['holding']); self.watch.tick(); self.reset.assert_called_once_with(self.dev)
    def test_heartbeat_renews_lease(self):
        # The helper continues sampling between client heartbeats.
        for self.now in range(2,55,2): self.assertTrue(self.watch.tick()['holding'])
        self.now=55; self.watch.heartbeat()
        for self.now in range(56,115,2): self.assertTrue(self.watch.tick()['holding'])
        self.now=116; self.assertFalse(self.watch.tick()['holding'])
    def test_late_stall(self):
        self.watch.tick(); self.observe.return_value.update(pwm_raw=0,fan_rpm=0)
        self.assertTrue(self.watch.tick()['holding']); self.assertTrue(self.watch.tick()['holding']); self.assertFalse(self.watch.tick()['holding']); self.reset.assert_called_once()
    def test_thermal_limit(self):
        self.observe.return_value['hotspot']=70; self.assertFalse(self.watch.tick()['holding']); self.reset.assert_called_once()
    def test_gpu_load_stops_hold(self):
        self.observe.return_value['utilization']=70; self.assertFalse(self.watch.tick()['holding']); self.reset.assert_called_once()
    def test_memory_temperature_stops_hold(self):
        self.observe.return_value['memory_temperature']=90; self.assertFalse(self.watch.tick()['holding']); self.reset.assert_called_once()
    def test_missing_sensor(self):
        self.observe.return_value['hotspot']=None; self.assertFalse(self.watch.tick()['holding']); self.reset.assert_called_once()
    def test_zero_changed(self):
        self.observe.return_value['zero_rpm_enabled']=True; self.assertFalse(self.watch.tick()['holding']); self.reset.assert_called_once()
    def test_conflict_does_not_fight_other_controller(self):
        self.detect.return_value=['lact']; result=self.watch.tick(); self.assertFalse(result['ok']); self.assertFalse(result['holding']); self.reset.assert_not_called()
    def test_manual_stop(self):
        self.assertTrue(self.watch.stop('User stopped')['ok']); self.reset.assert_called_once(); self.assertIsNone(self.watch.pci)
    def test_failed_reset_is_reported(self):
        self.reset.return_value={'ok':False,'message':'Failed'}; self.assertFalse(self.watch.stop('Stopped')['ok'])
    def test_supervised_only(self):
        with self.assertRaisesRegex(ValueError,'supervised'):gpu.apply_firmware(self.pci,'static_hold',40)
        with patch.object(gpu,'systemwide_state',return_value='unknown'):
            with self.assertRaisesRegex(ValueError,'Stop background'):gpu.request_fan_control({'confirmed':True,'operation':'static_hold','pci':self.pci,'points':40})
        with patch.object(gpu,'systemwide_state',return_value='inactive'):
            with self.assertRaisesRegex(ValueError,'administrator'):gpu.request_fan_control({'confirmed':True,'operation':'static_hold','pci':self.pci,'points':40})
    def test_status_does_not_prompt_when_no_session(self):
        with patch('gpu_cooling._SESSION',None),patch('gpu_cooling.session_request') as call:
            self.assertFalse(gpu.request_fan_control({'confirmed':True,'operation':'static_status'})['holding']); call.assert_not_called()

class StaticHoldTransactionTests(unittest.TestCase):
    def setUp(self):
        self.f=static_fixture.StaticDiagnosticTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def run_hold(self,seq):
        return gpu.static_test(self.f.dev,self.f.path,40,self.f.writer,lambda:[],Mock(side_effect=seq+[self.f.obs()]*30),lambda _:None,self.f.reset,keep=True)
    def test_successful_test_leaves_firmware_active(self):
        r=self.run_hold([]); self.assertTrue(r['ok']); self.assertTrue(r['holding']); self.f.reset.assert_not_called()
    def test_unsustained_hold_recovers(self):
        r=self.run_hold([self.f.obs()]*8+[self.f.obs(0,0)]*4); self.assertFalse(r['ok']); self.f.reset.assert_called_once()
    def test_hot_hold_recovers(self):
        r=self.run_hold([self.f.obs(),self.f.obs(temp=75)]);self.assertFalse(r['ok']);self.f.reset.assert_called_once()

class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.FanControlTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        for k,v in [('device','0x7550'),('subsystem_vendor','0x1da2'),('subsystem_device','0x3490')]: (self.f.dev/k).write_text(v)
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
    def call(self,operation,profile=None):
        return gpu.cooling_profile(self.tmp.name,{'pci':self.f.pci,'operation':operation,'profile':profile},root=self.f.root)
    def test_roundtrip_no_writes(self):
        before=self.f.curve.read_text();self.assertTrue(self.call('save',{'mode':'static','points':40})['ok']);self.assertEqual(self.call('load')['profile'],{'mode':'static','points':40});self.assertEqual(self.f.curve.read_text(),before)
    def test_unsupported_profile(self):
        with self.assertRaises(ValueError):self.call('save',{'mode':'static','points':20})
    def test_identity_isolation(self):
        self.call('save',{'mode':'custom','points':fixture.POINTS});(self.f.dev/'subsystem_device').write_text('0x1234');self.assertFalse(self.call('load')['ok'])
    def test_revalidate_on_load(self):
        self.call('save',{'mode':'static','points':40});self.f.curve.write_text(fixture.text(duties='50% 100%'))
        with self.assertRaises(ValueError):self.call('load')
