import unittest
from unittest.mock import Mock
import test_gpu_fan_control as fixture
from gpu_cooling import response_guard, restore_factory, apply_firmware

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.FanControlTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.base=self.f.curve.parent
        (self.base/'fan_minimum_pwm').write_text('FAN_MINIMUM_PWM:\n30\nOD_RANGE:\nMINIMUM_PWM: 15 100')
        (self.base/'fan_zero_rpm_enable').write_text('FAN_ZERO_RPM_ENABLE:\n0\nOD_RANGE:\nZERO_RPM_ENABLE: 0 1')
    def test_factory_reset_only_app_managed_attributes(self):
        (self.base/'acoustic_limit_rpm_threshold').write_text('6000')
        writer=Mock(); result=apply_firmware(self.f.pci,'factory_reset',root=self.f.root,writer=writer,conflicts=lambda:[])
        self.assertTrue(result['ok']); self.assertEqual([c.args[0].name for c in writer.call_args_list],['fan_minimum_pwm','fan_zero_rpm_enable','fan_curve']); self.assertTrue(all(c.args[1]=='r' for c in writer.call_args_list))
    def test_partial_reset_not_success(self):
        def writer(p,v):
            if p.name=='fan_zero_rpm_enable': raise OSError('driver rejected reset')
        result=restore_factory(self.f.dev,writer); self.assertFalse(result['ok']); self.assertIn('fan_curve',result['reset_attributes'])
    def test_reset_without_curve(self):
        self.f.curve.unlink(); writer=Mock(); self.assertTrue(restore_factory(self.f.dev,writer)['ok']); self.assertEqual(writer.call_count,2)
    def run_guard(self,obs,op='minimum_pwm',points=30,conflicts=lambda:[]):
        reset=Mock(return_value={'ok':True,'message':'Factory reset requested'}); observe=Mock(side_effect=obs+[obs[-1]]*21); result=response_guard(self.f.dev,op,points,{'ok':True,'message':'Stored'},conflicts,observe,lambda x:None,reset); return result,reset
    def obs(self,rpm=0,pwm=0,hotspot=37,zero=False): return dict(fan_rpm=rpm,pwm_raw=pwm,pwm_max=255,hotspot=hotspot,zero_rpm_enabled=zero)
    def test_reported_minimum_failure_recovery(self):
        r,reset=self.run_guard([self.obs(663,3),*[self.obs()]*3]); self.assertFalse(r['ok']); self.assertEqual(r['response_check']['status'],'mismatch'); reset.assert_called_once_with(self.f.dev)
    def test_full_curve_low_duty_recovery(self):
        r,reset=self.run_guard([self.obs(724,38,52)]*4,'apply',[[40,100],[51,100],[62,100],[74,100],[85,100]]); self.assertFalse(r['ok']); reset.assert_called_once()
    def test_zero_rpm_enabled_not_failure(self):
        r,reset=self.run_guard([self.obs(zero=True)]*4); self.assertTrue(r['ok']); reset.assert_not_called()
    def test_no_false_physical_confirmation(self):
        r,reset=self.run_guard([self.obs(1300,77)]*4); self.assertTrue(r['ok']); self.assertEqual(r['response_check']['status'],'inconclusive'); reset.assert_not_called()
    def test_missing_telemetry_not_assumed_failure(self):
        r,reset=self.run_guard([self.obs(None,None)]*4); self.assertTrue(r['ok']); reset.assert_not_called()
    def test_conflict_no_override(self):
        r,reset=self.run_guard([self.obs()],conflicts=lambda:['lact']); self.assertFalse(r['ok']); reset.assert_not_called()
    def test_thermal_limit_recovery(self):
        r,reset=self.run_guard([self.obs(hotspot=76)]); self.assertFalse(r['ok']); reset.assert_called_once()

    def test_delayed_loss_after_initial_success(self):
        obs=[self.obs(844,38,48),self.obs(992,102,48),self.obs(1447,102,47),self.obs(1542,102,47),self.obs(1625,102,47),self.obs(1640,36,45),self.obs(362,0,45),self.obs(0,0,45)]
        r,reset=self.run_guard(obs,points=40)
        self.assertFalse(r['ok']); self.assertEqual(r['response_check']['status'],'mismatch'); self.assertEqual(r['response_check']['samples'][-1]['seconds'],14); reset.assert_called_once_with(self.f.dev)
    def test_sustained_response_does_not_reset(self):
        r,reset=self.run_guard([self.obs(844,38,48),self.obs(1500,102,47)],points=40)
        self.assertTrue(r['ok']); self.assertEqual(r['response_check']['samples'][-1]['seconds'],40); reset.assert_not_called()
    def test_transient_dip_does_not_reset(self):
        good=self.obs(1500,102,47); bad=self.obs(500,0,47)
        r,reset=self.run_guard([good]*5+[bad,good,bad,good],points=40)
        self.assertTrue(r['ok']); reset.assert_not_called()
    def test_late_thermal_limit_recovery(self):
        r,reset=self.run_guard([self.obs(1500,102,47)]*8+[self.obs(1500,102,76)],points=40)
        self.assertFalse(r['ok']); self.assertEqual(r['response_check']['status'],'thermal_limit'); reset.assert_called_once()
    def test_ui_minimum_warning_respects_zero_rpm(self):
        from pathlib import Path
        html=Path(__file__).with_name('interface.html').read_text()
        self.assertIn("operation==='minimum_pwm'&&sample.zero===false&&sample.duty!=null",html)

    def test_live_writes_require_valid_baseline(self):
        from unittest.mock import patch
        import gpu_cooling as gpu
        with patch.object(gpu,'amd_device',return_value=self.f.dev), patch.object(gpu,'apply_firmware') as write:
            for operation in ('apply','minimum_pwm','zero_rpm'):
                with self.assertRaisesRegex(ValueError,'Live fan speed'):
                    gpu.apply_checked(self.f.pci,operation)
            write.assert_not_called()

    def test_first_post_commit_loss_recovers(self):
        baseline=dict(self.obs(900,77),utilization=3)
        for first in (self.obs(None,None),self.obs(900,77),dict(baseline,utilization=90)):
            reset=Mock(return_value={'ok':True,'message':'Factory reset requested'})
            outcome=response_guard(self.f.dev,'minimum_pwm',30,{'ok':True},lambda:[],
                                   lambda _:first,lambda _:None,reset,baseline=baseline)
            self.assertFalse(outcome['ok'])
            self.assertEqual(outcome['response_check']['status'],'interrupted')
            reset.assert_called_once_with(self.f.dev)

    def test_recovery_available_without_fan_telemetry(self):
        from unittest.mock import patch
        import gpu_cooling as gpu
        with patch.object(gpu,'fan_observation') as observe, patch.object(gpu,'apply_firmware',return_value={'ok':True}) as write:
            self.assertTrue(gpu.apply_checked(self.f.pci,'factory_reset')['ok'])
            observe.assert_not_called()
            write.assert_called_once()
