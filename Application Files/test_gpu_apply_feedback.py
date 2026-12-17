import unittest
from pathlib import Path
import test_gpu_fan_control as fixture
from test_gpu_fan_control import POINTS, text
from gpu_cooling import fan_observation

class GPUApplyFeedback(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture.FanControlTests('test_apply_commit')
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
    def test_success_includes_requested_and_readback(self):
        f=self.fixture
        f.curve.write_text(text([[0,0]]*5))
        result=f.apply()
        self.assertEqual(result['pci'],f.pci)
        self.assertEqual(result['requested_points'],POINTS)
        self.assertIn('0: 0C 0%',result['before_curve'])
        self.assertIn('0: 40C 30%',result['after_curve'])
        self.assertIn('Physical fan response is not yet verified',result['message'])
    def test_zero_rpm_observed_without_writes(self):
        f=self.fixture
        zero=f.curve.parent/'fan_zero_rpm_enable'; zero.write_text('FAN_ZERO_RPM_ENABLE:\n1\n')
        stop=f.curve.parent/'fan_zero_rpm_stop_temperature'; stop.write_text('FAN_ZERO_RPM_STOP_TEMPERATURE:\n50C\n')
        (f.sensor.parent/'fan1_input').write_text('0')
        o=fan_observation(f.dev)
        self.assertEqual(o['fan_rpm'],0)
        self.assertEqual(o['zero_rpm_raw'],'FAN_ZERO_RPM_ENABLE:\n1')
        self.assertEqual(zero.read_text(),'FAN_ZERO_RPM_ENABLE:\n1\n')
        self.assertEqual(f.commands,[])
    def test_failed_point_identified_and_reset(self):
        f=self.fixture
        def writer(path,value):
            f.commands.append(value)
            if value.startswith('2 '): raise OSError('Invalid argument')
        with self.assertRaisesRegex(ValueError,'writing point 3.*Invalid argument.*reset command sent'):
            f.apply(writer=writer)
        self.assertEqual(f.commands[-1],'r')
    def test_ui_feedback_and_no_second_confirmation(self):
        html=Path(__file__).with_name('interface.html').read_text()
        action=html.split('async function gpuFanAction(operation)')[1].split("$('gpuFanApply').onclick")[0]
        self.assertNotIn('window.confirm(',action)
        self.assertIn("$('gpuFanConfirm').checked",action)
        self.assertIn('[REQUEST]',action)
        self.assertIn('gpuFanResult',html)
        self.assertIn('gpuFanHint',html)
        self.assertIn("await api('/api/gpu')",action)
