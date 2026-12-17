import unittest
import test_cooling
from controller import cooling_curve

class CustomCurveTests(unittest.TestCase):
    def test_quiet(self):
        pts=cooling_curve({'mode':'quiet','low_confirmed':True})
        self.assertEqual(pts,[(0,30),(28,30),(32,40),(35,55),(40,80),(45,100),(59,100)])
    def test_custom(self):
        pts=cooling_curve({'mode':'custom','low_confirmed':True,'points':[[26,35],[31,45],[38,90]]})
        self.assertEqual(pts,[(0,35),(26,35),(31,45),(38,90),(40,90),(45,100),(59,100)])
    def test_invalid(self):
        for points in [[[25,0],[32,40],[37,65]],[[25,50],[32,40],[37,65]],[[25,30],[25,40],[37,65]],[[25,30],[32,40],[45,65]],[[25,30],[32,40]],[[25,30],[32,40],[37,65.5]]]:
            with self.subTest(points=points), self.assertRaises(ValueError):
                cooling_curve({'mode':'custom','low_confirmed':True,'points':points})
        with self.assertRaises(ValueError): cooling_curve({'mode':'quiet'})
    def fixture(self):
        f=test_cooling.CoolingTests();f.setUp();self.addCleanup(f.tearDown);f.model='NZXT Kraken 2023 Elite (broken)';f.c.selected={'nzxt-kraken':f.model};self.assertTrue(f.c.action('kraken_init')['ok']);return f
    def test_quiet_command(self):
        f=self.fixture(); self.assertTrue(f.c.action('cooling',{'mode':'quiet','low_confirmed':True})['ok']); self.assertIn(('nzxt-kraken',['set','fan','speed','0','30','28','30','32','40','35','55','40','80','45','100','59','100']),f.calls)
    def test_low_rpm_fallback(self):
        f=self.fixture();f.status='Liquid temperature 27.5 °C\nPump speed 2200 rpm\nFan speed 0 rpm';self.assertFalse(f.c.action('cooling',{'mode':'quiet','low_confirmed':True})['ok']);self.assertIn(('nzxt-kraken',['set','fan','speed','100']),f.calls)
    def test_bad_sensor_blocks_quiet(self):
        f=self.fixture();f.status='Liquid temperature 27.5 °C\nPump speed 0 rpm';self.assertFalse(f.c.action('cooling',{'mode':'quiet','low_confirmed':True})['ok']);self.assertFalse(any(a[:2]==['set','fan'] for _,a in f.calls))
    def test_offset_opt_in(self):
        f=self.fixture();self.assertTrue(f.c.action('lcd',{'mode':'orientation','value':0,'offset':True})['ok']);self.assertIn(('nzxt-kraken',['set','lcd','screen','orientation','270']),f.calls)
        self.assertTrue(f.c.action('lcd',{'mode':'orientation','value':90})['ok']);self.assertIn(('nzxt-kraken',['set','lcd','screen','orientation','90']),f.calls)
        f.c.selected={'nzxt-kraken':'NZXT Kraken 2024 Elite RGB'}
        with self.assertRaises(ValueError): f.c.action('lcd',{'mode':'orientation','value':0,'offset':True})
# Avoid collecting imported TestCase twice.
