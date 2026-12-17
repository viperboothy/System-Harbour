import unittest
from pathlib import Path
from unittest.mock import Mock
import gpu_cooling as gpu
import test_gpu_fan_control as fixture

class ZeroIdlePolicyTests(unittest.TestCase):
    def setUp(self):
        self.obs={'zero_rpm_enabled':True,'pwm_raw':0,'pwm_max':255,'fan_rpm':0,'hotspot':46,'zero_rpm_stop_temperature_raw':'FAN_ZERO_RPM_STOP_TEMPERATURE:\n50\nOD_RANGE:\nZERO_RPM_STOP_TEMPERATURE: 30 80'}
    def test_entry_requires_margin(self):
        self.assertTrue(gpu.zero_rpm_idle_state(self.obs));self.obs['hotspot']=48;self.assertFalse(gpu.zero_rpm_idle_state(self.obs))
    def test_restart_margin(self):
        self.obs['hotspot']=52;self.assertTrue(gpu.zero_rpm_idle_state(self.obs,True));self.obs['hotspot']=53;self.assertFalse(gpu.zero_rpm_idle_state(self.obs,True))
    def test_requires_zero_enabled(self):
        self.obs['zero_rpm_enabled']=False;self.assertFalse(gpu.zero_rpm_idle_state(self.obs))
    def test_requires_both_zero_readings(self):
        self.obs['pwm_raw']=10;self.assertFalse(gpu.zero_rpm_idle_state(self.obs));self.obs['pwm_raw']=0;self.obs['fan_rpm']=1;self.assertFalse(gpu.zero_rpm_idle_state(self.obs))
    def test_missing_stop_temperature(self):
        self.obs['zero_rpm_stop_temperature_raw']=None;self.assertFalse(gpu.zero_rpm_idle_state(self.obs))
    def test_missing_hotspot(self):
        self.obs['hotspot']=None;self.assertFalse(gpu.zero_rpm_idle_state(self.obs))
    def test_invalid_threshold(self):
        self.obs['zero_rpm_stop_temperature_raw']='FAN_ZERO_RPM_STOP_TEMPERATURE:\n100';self.assertFalse(gpu.zero_rpm_idle_state(self.obs))
    def test_watchdog_stop_restart_and_failure(self):
        f=fixture.FanControlTests();f.setUp();self.addCleanup(f.doCleanups)
        obs=Mock(return_value=dict(self.obs)); reset=Mock(return_value={'ok':True,'message':'Reset accepted.'})
        w=gpu.StaticWatch(obs,lambda:[],reset,lambda:0,lambda _:f.dev);w.start(f.pci,{'points':fixture.POINTS,'zero':True})
        for _ in range(5):self.assertEqual(w.tick()['response_state'],'zero_rpm_idle_unverified')
        obs.return_value.update(hotspot=54,pwm_raw=round(gpu.curve_duty(fixture.POINTS,54)*255/100),fan_rpm=1600)
        self.assertEqual(w.tick()['response_state'],'matching')
        obs.return_value.update(pwm_raw=0,fan_rpm=0)
        for _ in range(2):self.assertTrue(w.tick()['holding'])
        self.assertFalse(w.tick()['holding']);reset.assert_called_once()
    def test_watchdog_thermal_limit_still_applies(self):
        f=fixture.FanControlTests();f.setUp();self.addCleanup(f.doCleanups)
        obs=Mock(return_value=dict(self.obs,hotspot=70));reset=Mock(return_value={'ok':True,'message':'Reset accepted.'})
        w=gpu.StaticWatch(obs,lambda:[],reset,lambda:0,lambda _:f.dev);w.start(f.pci,{'points':fixture.POINTS,'zero':True})
        self.assertFalse(w.tick()['holding']);reset.assert_called_once()

class InterfaceContractTests(unittest.TestCase):
    def setUp(self):self.html=Path(__file__).with_name('interface.html').read_text()
    def test_baseline_read_only(self):
        code=self.html.split("$('gpuBaseline').onclick=async()=>",1)[1].split('async function pollExtras()',1)[0]
        self.assertIn("api('/api/gpu')",code);self.assertNotIn('/api/gpu-control',code);self.assertIn('generation!==fanResponseGeneration',code)
    def test_draft_and_active_distinction(self):
        self.assertIn('Edits not applied',self.html);self.assertIn('verified active curve',self.html);self.assertIn('activeProfile.points',self.html)
    def test_autosave_only_successful_supervised_hold(self):
        self.assertIn("if(staticActive&&$('gpuAutoSave').checked)",self.html);self.assertIn("never auto-applied",self.html)
