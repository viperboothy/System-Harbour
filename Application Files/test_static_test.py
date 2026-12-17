import unittest
from unittest.mock import Mock
import test_gpu_fan_control as fixture
from gpu_cooling import static_points, static_test, apply_firmware

class StaticDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.FanControlTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.path=self.f.curve; self.dev=self.f.dev
        self.path.write_text(fixture.text([[0,0]]*5))
        self.zp=self.path.parent/'fan_zero_rpm_enable'
        self.zp.write_text('FAN_ZERO_RPM_ENABLE:\n1\nOD_RANGE:\nZERO_RPM_ENABLE: 0 1')
        self.commands=[]
        self.reset=Mock(return_value={'ok':True,'message':'Factory reset accepted.'})
    def writer(self,p,v):
        self.commands.append((p.name,v))
        if p==self.zp and v=='c': self.zp.write_text('FAN_ZERO_RPM_ENABLE:\n0\nOD_RANGE:\nZERO_RPM_ENABLE: 0 1')
    def obs(self,rpm=1627,pwm=102,temp=48,zero=False):
        return dict(fan_rpm=rpm,pwm_raw=pwm,pwm_max=255,hotspot=temp,zero_rpm_enabled=zero)
    def run_test(self,seq=None,conflicts=lambda:[]):
        observe=Mock(side_effect=(seq or [])+[self.obs()]*30)
        return static_test(self.dev,self.path,40,self.writer,conflicts,observe,lambda _:None,self.reset)
    def test_exact_hardware_extremes(self):
        self.assertEqual(static_points(self.path.read_text(),40),[[25,40]]+[[100,40]]*4)
    def test_invalid_speed(self):
        for value in (True,39,101,40.5,'40'):
            with self.assertRaises(ValueError): static_points(self.path.read_text(),value)
    def test_commit_order_and_zero_placeholder(self):
        r=self.run_test(); self.assertTrue(r['ok']); self.assertEqual(r['response_check']['status'],'telemetry_verified')
        self.assertEqual(self.commands,[('fan_zero_rpm_enable','0'),('fan_curve','0 25 40')]+[('fan_curve',f'{i} 100 40') for i in range(1,5)]+[('fan_curve','c'),('fan_zero_rpm_enable','c')]); self.reset.assert_called_once_with(self.dev)
    def test_no_zero_write_if_already_disabled(self):
        self.zp.write_text('FAN_ZERO_RPM_ENABLE:\n0\nOD_RANGE:\nZERO_RPM_ENABLE: 0 1'); self.assertTrue(self.run_test()['ok']); self.assertFalse(any(n=='fan_zero_rpm_enable' for n,v in self.commands))
    def test_late_loss(self):
        r=self.run_test([self.obs()]*8+[self.obs(0,0)]*4); self.assertFalse(r['ok']); self.assertEqual(r['response_check']['status'],'mismatch'); self.reset.assert_called_once()
    def test_temperature_cutoff(self):
        r=self.run_test([self.obs(),self.obs(temp=75)]); self.assertFalse(r['ok']); self.assertEqual(r['response_check']['status'],'safety_stop'); self.reset.assert_called_once()
    def test_invalid_initial_sensor_no_writes(self):
        with self.assertRaises(ValueError): self.run_test([self.obs(temp=None)])
        self.assertFalse(self.commands); self.reset.assert_not_called()
    def test_conflict_during_test_no_further_writes(self):
        r=self.run_test(conflicts=lambda:['lact']); self.assertFalse(r['ok']); self.assertEqual(r['response_check']['status'],'conflict'); self.reset.assert_not_called()
    def test_reset_failure_never_success(self):
        self.reset.return_value={'ok':False,'message':'Reset failed'}; self.assertFalse(self.run_test()['ok'])
    def test_failed_commit_restores(self):
        def fail(p,v):
            if p==self.path and v=='c': raise OSError('commit rejected')
            self.writer(p,v)
        r=static_test(self.dev,self.path,40,fail,lambda:[],lambda _:self.obs(),lambda _:None,self.reset); self.assertFalse(r['ok']); self.reset.assert_called_once()
    def test_outer_conflict_rejects_before_write(self):
        with self.assertRaisesRegex(ValueError,'competing'): apply_firmware(self.f.pci,'static_test',40,self.f.root,self.writer,lambda:['lact'])
        self.assertFalse(self.commands)
