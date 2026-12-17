import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from portable import PortableController
from controller import cooling_curve
from game_profiles import cooling_settings, default_cooling
from gpu_cooling import parse_curve,validate_curve
from test_gpu_fan_control import text,POINTS
import test_cooling
class PreferencesTests(unittest.TestCase):
    def test_roundtrip_and_no_permissions(self):
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            state={'masterCoolingPreset':'quiet','masterRadiatorFloor':'15','masterCaseFloor':'15','masterGPU':False,'gpuRememberAdmin':True,'lightingDraft':{'target':'sync','palette':['aabbcc']}}
            c.action('control_preferences',state)
            self.assertEqual(PortableController(config=d,demo=True).state()['control_preferences'],state)
            for k in ['gpuFanConfirm','masterCoolingConfirm','stopConfirm','lowConfirm','hubConfirm','password','gpuSystemwideConfirm']:
                with self.assertRaises(ValueError): c.action('control_preferences',{k:True})
    def test_corrupt_file(self):
        with TemporaryDirectory() as d:
            Path(d,'demo-controls.json').write_text('bad')
            self.assertEqual(PortableController(config=d,demo=True).state()['control_preferences'],{})
    def test_curve_floor_and_driver_limit(self):
        info=parse_curve(text());self.assertEqual(info['duty_min'],15);validate_curve(info,[[40,15],*POINTS[1:]])
        high=parse_curve(text(duties='35% 100%'));self.assertEqual(high['duty_min'],35)
        with self.assertRaises(ValueError):validate_curve(high,[[40,15],*POINTS[1:]])
    def test_profile_minima(self):
        c=cooling_settings({**default_cooling(),'gpuFloor':15,'radiatorFloor':15,'caseFloor':15});self.assertEqual(c['caseFloor'],15)
        with self.assertRaises(ValueError): cooling_settings({**c,'caseFloor':14})
    def test_radiator_low_limits(self):
        p=cooling_curve({'mode':'normal','duty':15,'low_confirmed':True});self.assertEqual(p[0],(0,15));self.assertIn((45,100),p)
        with self.assertRaises(ValueError):cooling_curve({'mode':'normal','duty':15})
        with self.assertRaises(ValueError):cooling_curve({'mode':'normal','duty':14,'low_confirmed':True})
    def test_hub_low_duty_readback_and_recovery(self):
        f=test_cooling.CoolingTests();f.setUp();self.addCleanup(f.tearDown);f.c.action('hub_fan_init');f.status='Fan 1 speed 350 rpm\nFan 2 speed 400 rpm\nFan 3 speed 450 rpm'
        self.assertTrue(f.c.action('hub_fan_speed',{'channel':'sync','duty':15,'confirmed':True})['ok'])
        old=f.c.run
        def stall(args,device='nzxt-rgb'):
            r=old(args,device)
            if args==['set','fan1','speed','15']: f.status='Fan 1 speed 0 rpm'
            return r
        f.c.run=stall;self.assertFalse(f.c.action('hub_fan_speed',{'channel':'fan1','duty':15,'confirmed':True})['ok']);self.assertIn(('nzxt-fan-hub',['set','fan1','speed','100']),f.calls)
