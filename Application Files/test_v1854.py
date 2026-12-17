"""Quiet Zero RPM policy and curve-only fallback tests with simulated firmware."""
import unittest
from unittest.mock import Mock
import gpu_cooling as gpu
import test_gpu_fan_control as fixture
import test_supervised_curve as supervised
import test_master_cooling as master

class QuietIdleTests(supervised.CurveTransactionTests):
    # This subclass adds specific cases and reuses the existing fixture; inherited cases
    # are deliberately not collected twice below (see load_tests).
    def stopped(self,temp=46):
        return dict(self.obs(temp=temp,zero=True,duty=0,rpm=0),zero_rpm_stop_temperature_raw='FAN_ZERO_RPM_STOP_TEMPERATURE:\n50\nOD_RANGE:\nZERO_RPM_STOP_TEMPERATURE: 30 80')
    def test_cold_stop_is_not_verified_spin(self):
        self.spec['zero']=True
        r=self.run_curve([self.stopped()]*24)
        self.assertTrue(r['holding']);self.assertEqual(r['response_check']['status'],'zero_rpm_idle_unverified');self.assertIn('restart is not verified',r['message']);self.f.reset.assert_not_called()
    def test_warm_stop_recovers(self):
        self.spec['zero']=True
        r=self.run_curve([self.stopped()]*8+[self.stopped(55)]*5)
        self.assertFalse(r['ok']);self.f.reset.assert_called_once()
    def test_curve_without_zero_interface(self):
        self.f.zp.unlink()
        r=self.run_curve([self.obs(zero=None)]*24)
        self.assertTrue(r['holding']);self.assertTrue(r['zero_control_absent']);self.assertFalse(any(n=='fan_zero_rpm_enable' for n,v in self.f.commands))
    def test_no_zero_interface_no_spin_recovers(self):
        self.f.zp.unlink()
        r=self.run_curve([self.obs(zero=None,duty=0,rpm=0)]*24)
        self.assertFalse(r['ok']);self.f.reset.assert_called_once()
    def test_unreadable_zero_interface_not_bypassed(self):
        self.f.zp.write_text('invalid')
        with self.assertRaises(ValueError):self.run_curve()
        self.assertEqual(self.f.commands,[])
    def test_cannot_enable_missing_zero_interface(self):
        self.f.zp.unlink();self.spec['zero']=True
        with self.assertRaises(ValueError):self.run_curve()
        self.assertEqual(self.f.commands,[])

class CurveOnlyWatchTests(unittest.TestCase):
    def test_missing_zero_interface_watchdog_and_stall(self):
        f=fixture.FanControlTests();f.setUp();self.addCleanup(f.doCleanups)
        obs=Mock(return_value={'pwm_raw':102,'pwm_max':255,'fan_rpm':1600,'hotspot':46,'zero_rpm_enabled':None})
        reset=Mock(return_value={'ok':True,'message':'Reset accepted.'})
        watch=gpu.StaticWatch(obs,lambda:[],reset,lambda:0,lambda _:f.dev)
        watch.start(f.pci,{'points':fixture.POINTS,'zero':False},no_zero=True)
        self.assertTrue(watch.tick()['holding']);obs.return_value.update(pwm_raw=0,fan_rpm=0)
        for _ in range(2): self.assertTrue(watch.tick()['holding'])
        self.assertFalse(watch.tick()['holding']);reset.assert_called_once()

class MasterPreviewTests(master.MasterCoolingTests):
    def test_zero_preset_auto_zero(self):
        self.run_js("$('masterCoolingPreset').value='zero';await masterCoolingApply();assert.equal($('gpuCurveZero').checked,true);")
    def test_zero_preset_without_zero_falls_back(self):
        self.run_js("$('masterCoolingPreset').value='zero';g.fan_diagnostics={zero_control_absent:true};$('masterGPUFloor').value='35';await masterCoolingApply();assert.equal($('gpuCurveZero').checked,false);assert.equal(calls.find(x=>x[0]==='curve')[1][0][1],35);")
    def test_overrides_and_previews(self):
        self.run_js("$('masterGPUFloor').value='35';$('masterRadiatorFloor').value='45';$('masterCaseFloor').value='55';const p=masterCoolingState().p;assert.deepEqual(p.radiatorPoints,[[0,45],[35,45],[40,80],[45,100],[59,100]]);await masterCoolingApply();assert.equal(calls[1][1].duty,45);assert.equal(calls[2][1].duty,55);assert.match($('masterGPUCurve').innerHTML,/40°C: 35%/);assert.match($('masterCaseCurve').textContent,/55% fixed/);")
    def test_maximum_ignores_overrides(self):
        self.run_js("const p=masterCoolingPlan('full',info,{gpuFloor:35,radiatorFloor:45,caseFloor:50,quietZero:true,zeroSupported:true});assert(p.points.every(x=>x[1]===100));assert.equal(p.caseDuty,100);assert.equal(p.radiator,100);assert.equal(p.zero,false);")
    def test_bad_selected_minimum_blocks_all_writes(self):
        self.run_js("$('masterGPUFloor').value='5';await masterCoolingApply();assert.equal(calls.length,0);assert.match($('masterCurveError').textContent,/GPU/);")
    def test_zero_idle_message_is_not_spin_verification(self):
        self.run_js("gpuFanAction=async()=>({ok:true,holding:true,response_check:{status:'zero_rpm_idle_unverified'}});await masterCoolingApply();assert.match($('masterCoolingStatus').textContent,/restart not verified/);")

def load_tests(loader, tests, pattern):
    suite=unittest.TestSuite()
    for cls in (QuietIdleTests,CurveOnlyWatchTests,MasterPreviewTests):
        suite.addTests(cls(name) for name in cls.__dict__ if name.startswith('test_'))
    return suite
