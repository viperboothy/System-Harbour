import unittest
import test_gpu_fan_control
from gpu_cooling import minimum_info

class MinimumTests(unittest.TestCase):
    def setUp(self):
        self.f=test_gpu_fan_control.FanControlTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.path=self.f.curve.parent/'fan_minimum_pwm'; self.write_state(15); self.commands=[]; self.pending=None
    def write_state(self,value): self.path.write_text(f'FAN_MINIMUM_PWM:\n{value}\nOD_RANGE:\nMINIMUM_PWM: 15 100')
    def writer(self,path,value):
        self.assertEqual(path,self.path); self.commands.append(value)
        if value=='c': self.write_state(self.pending)
        elif value=='r': self.write_state(15)
        else: self.pending=int(value)
    def apply(self,value=30): return self.f.apply('minimum_pwm',value,writer=self.writer)
    def test_readback(self):
        self.assertEqual(self.apply()['observation']['minimum_pwm']['current'],30); self.assertEqual(self.commands,['30','c'])
    def test_no_curve_required(self):
        self.f.curve.unlink(); self.assertTrue(self.apply()['ok'])
    def test_validation(self):
        for v in (14,101,True,'30'): self.assertRaises(ValueError,self.apply,v)
        self.assertEqual(self.commands,[])
    def test_hot(self):
        self.f.sensor.write_text('80000'); self.assertRaises(ValueError,self.apply); self.assertEqual(self.commands,[])
    def test_unsupported(self):
        self.path.chmod(0o444); self.assertIsNone(minimum_info(self.f.dev)); self.assertRaises(ValueError,self.apply)
    def test_rollback(self):
        def ignore(path,value): self.commands.append(value)
        with self.assertRaisesRegex(ValueError,'previous minimum restored'): self.f.apply('minimum_pwm',30,writer=ignore)
        self.assertEqual(self.commands,['30','c','15','c'])
    def test_reset(self):
        self.apply(); self.f.apply('minimum_reset',None,writer=self.writer); self.assertEqual(minimum_info(self.f.dev)['current'],15)
    def test_no_lowering(self):
        self.apply(); self.assertRaises(ValueError,self.apply,20)
