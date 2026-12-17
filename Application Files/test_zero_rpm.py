import unittest
import test_gpu_fan_control
from gpu_cooling import zero_state, zero_path

class ZeroRPMTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_gpu_fan_control.FanControlTests(); self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.path=self.fixture.curve.parent/'fan_zero_rpm_enable'; self.path.write_text('FAN_ZERO_RPM_ENABLE: 1\nOD_RANGE:\n0 1\n'); self.pending=None; self.commands=[]
    def writer(self,path,value):
        self.assertEqual(path,self.path); self.commands.append(value)
        if value=='c': path.write_text('FAN_ZERO_RPM_ENABLE: '+self.pending)
        else: self.pending=value
    def test_toggle(self):
        for value in (False,True):
            result=self.fixture.apply('zero_rpm',value,writer=self.writer)
            self.assertIs(result['observation']['zero_rpm_enabled'],value)
        self.assertEqual(self.commands,['0','c','1','c'])
    def test_unsupported(self):
        self.path.chmod(0o444); self.assertIsNone(zero_path(self.fixture.dev)); self.assertRaises(ValueError,self.fixture.apply,'zero_rpm',False,writer=self.writer)
        self.assertEqual(self.commands,[])
    def test_invalid_input(self):
        self.assertRaises(ValueError,self.fixture.apply,'zero_rpm',0,writer=self.writer); self.assertEqual(self.commands,[])
    def test_conflict(self):
        self.assertRaises(ValueError,self.fixture.apply,'zero_rpm',False,writer=self.writer,conflicts=lambda:['lact']); self.assertEqual(self.commands,[])
    def test_hot(self):
        self.fixture.sensor.write_text('80000'); self.assertRaises(ValueError,self.fixture.apply,'zero_rpm',True,writer=self.writer); self.assertEqual(self.commands,[])
    def test_readback_failure_rollback(self):
        def ignore(path,value): self.commands.append(value)
        with self.assertRaisesRegex(ValueError,'previous setting restored'): self.fixture.apply('zero_rpm',False,writer=ignore)
        self.assertEqual(self.commands,['0','c','1','c'])
    def test_parser(self):
        self.assertIs(zero_state('0'),False); self.assertIs(zero_state('FAN_ZERO_RPM_ENABLE: 1\nOD_RANGE:\n0 1'),True); self.assertIsNone(zero_state('unknown'))

    def test_independent_of_curve(self):
        self.fixture.curve.unlink()
        result=self.fixture.apply('zero_rpm',False,writer=self.writer)
        self.assertIs(result['observation']['zero_rpm_enabled'],False)
        self.assertEqual(self.commands,['0','c'])
    def test_wrong_gpu_without_curve(self):
        self.fixture.curve.unlink()
        (self.fixture.dev/'vendor').write_text('0x10de')
        self.assertRaises(ValueError,self.fixture.apply,'zero_rpm',False,writer=self.writer)
        self.assertEqual(self.commands,[])
    def test_reports_actual_rpm(self):
        (self.fixture.sensor.parent/'fan1_input').write_text('0')
        result=self.fixture.apply('zero_rpm',False,writer=self.writer)
        self.assertEqual(result['observation']['fan_rpm'],0)
        self.assertIs(result['observation']['zero_rpm_enabled'],False)

    def test_curve_preserves_disabled_zero_rpm(self):
        self.path.write_text('0')
        def writer(path,value):
            if path==self.fixture.curve:
                self.fixture.writer(path,value)
                if value=='c': self.path.write_text('1')
            else: self.writer(path,value)
        result=self.fixture.apply(writer=writer)
        self.assertIs(result['observation']['zero_rpm_enabled'],False)
        self.assertEqual(self.commands,['0','c'])

    def test_curve_does_not_rewrite_unchanged_zero_rpm(self):
        result=self.fixture.apply()
        self.assertIs(result['observation']['zero_rpm_enabled'],True)
        self.assertEqual(self.commands,[])

    def test_restore_mismatch_reported(self):
        self.path.write_text('0')
        def writer(path,value):
            if path==self.fixture.curve:
                self.fixture.writer(path,value)
                if value=='c': self.path.write_text('1')
        with self.assertRaisesRegex(ValueError,'both cooling settings could not be verified'):
            self.fixture.apply(writer=writer)
