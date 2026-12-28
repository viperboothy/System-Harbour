"""Read-only feature evidence from the Corsair Hydro and NCT fixtures."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock
from cooler_adapters import LiquidctlReader, feature_status, hwmon_snapshot, readings


class CoolerEvidenceTests(unittest.TestCase):
    def test_hydro_telemetry_requires_speed_units_and_no_write_path(self):
        model='Corsair Hydro H150i Pro XT'
        runner=Mock(side_effect=[
            subprocess.CompletedProcess([],0,'Device #0: '+model),
            subprocess.CompletedProcess([],0,'Fan speed 850 rpm\nLiquid temperature 27 °C\nPump speed 1100 rpm\nFirmware version 1.2.3')
        ])
        observed=LiquidctlReader('/example/liquidctl',runner).probe(model)
        features=feature_status(observed)
        self.assertEqual(features['fan speed'],'non-zero RPM reported')
        self.assertEqual(features['pump speed'],'non-zero RPM reported')
        self.assertEqual(features['coolant telemetry'],'observed')
        self.assertEqual(features['fan control'],'disabled')
        self.assertEqual(features['pump control'],'not offered')
        self.assertEqual([call.args[0] for call in runner.call_args_list],[
            ['/example/liquidctl','list'],['/example/liquidctl','--match',model,'status']])

    def test_duty_does_not_establish_rotation_and_zero_does_not_prove_failure(self):
        def probe(status):
            return feature_status({'control':'disabled','readings':readings(status)})
        result=probe('Fan duty 50 %\nPump speed 0 rpm')
        self.assertEqual(result['fan telemetry'],'observed')
        self.assertEqual(result['fan speed'],'unverified')
        self.assertEqual(result['pump speed'],'0 RPM reported')
        self.assertEqual(probe('Fan 1 speed 0 rpm\nFan 2 speed 850 rpm')['fan speed'],'mixed zero and non-zero RPM')
        self.assertEqual(probe('Pump temperature 34 °C')['pump telemetry'],'unverified')

    def test_nct_channel_detection_and_unknown_sensor_separation(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for i,(driver,mode,rpm) in enumerate([('nct6799','5','750'),('nct6798','bad','0'),('amdgpu','5','900'),('nct6799','9','bad')]):
                path=root/f'hwmon{i}';path.mkdir()
                for key,value in [('name',driver),('fan2_input',rpm),('pwm2_enable',mode)]:
                    (path/key).write_text(value)
            def contents(): return {p:p.read_bytes() for p in root.glob('hwmon*/*')}
            before=contents()
            rows=hwmon_snapshot(root)
            self.assertEqual(contents(),before)
            self.assertEqual(rows[0]['pwm_mode'],5)
            self.assertEqual(rows[0]['family'],'NCT motherboard monitor')
            self.assertEqual(rows[1]['state'],'monitoring only')
            self.assertEqual(rows[1]['rpm'],0)
            self.assertIsNone(rows[1]['pwm_mode'])
            self.assertNotIn('pwm_mode',rows[2])
            self.assertNotIn('family',rows[2])
            self.assertEqual(rows[3]['state'],'unavailable')
            self.assertIsNone(rows[3]['pwm_mode'])
            self.assertTrue(all(row['control']=='not assessed' for row in rows))
