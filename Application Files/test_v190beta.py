import unittest, tempfile, math
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from beta_features import thermal_colour,ThermalLighting,lighting_targets
from game_profiles import GameProfiles,default_profile,scheduled_profile,schedule_settings
from portable import PortableController
from cooler_adapters import simulation

class BetaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.controller=SimpleNamespace(config=Path(self.tmp.name),demo=True,action=Mock(return_value={'ok':True}))
        self.p=GameProfiles(self.controller);self.now=1000;self.t=ThermalLighting(clock=lambda:self.now,wall=lambda:self.now);self.setup_targets()
    def req(self,op,**kw):return self.t.request({'operation':op,**kw},self.p,self.controller)
    def start(self):return self.req('start',confirmed=True,sensor='gpuHotspot',brightness=70,targets=['sdk:gpu'])
    def setup_targets(self):
        import threading
        self.controller.lock=threading.Lock();self.controller.external_lock=threading.Lock();self.controller.sync_lock=threading.Lock();self.controller.selected={};self.controller.initialized=False;self.controller.override=None
        self.controller.external=SimpleNamespace(devices=[{'key':'gpu','name':'GPU','location':'demo','usable':True,'modes':[{'name':'Static','color':True}]}],action=Mock(return_value=[{'ok':True}]))
    def sample(self,v,stamp=None):return self.req('sample',sensor='gpuHotspot',temperature=v,timestamp=self.now if stamp is None else stamp)
    def test_thermal_bounded_no_lcd_or_fans(self):
        self.start();self.sample(45);self.sample(75);self.assertEqual(self.controller.external.action.call_count,1)
        for delta in (10,10,11):self.now+=delta;self.sample(75)
        self.assertEqual(self.controller.external.action.call_count,2)
        self.assertTrue(all(c.args[0]=='external_apply' and set(c.args[1])=={'color','mode','key'} and c.args[1]['key']=='gpu' for c in self.controller.external.action.call_args_list));self.controller.action.assert_not_called()
        self.now+=901;self.assertFalse(self.sample(85)['active']);self.assertEqual(self.controller.external.action.call_count,2)
    def test_stale_missing_or_bad_reading_stops(self):
        for v,stamp in ((None,1000),(60,980),(math.nan,1000)):
            self.start();self.assertFalse(self.sample(v,stamp)['active'])
        self.controller.action.assert_not_called()
    def test_explicit_consent_and_auto_exclusion(self):
        with self.assertRaises(ValueError):self.req('start',sensor='cpu',brightness=50)
        self.p.data['enabled']=True;self.assertFalse(self.start()['active']);self.controller.action.assert_not_called()
    def test_command_failure_stops(self):
        self.controller.external.action.return_value=[{'ok':False}];self.start();self.assertFalse(self.sample(50)['active']);self.sample(75);self.controller.external.action.assert_called_once();self.controller.action.assert_not_called()
    def test_schedule_boundaries(self):
        s={'profile':'Default','start':'22:00','end':'07:00'}
        for t in ('22:00','00:00','06:59'):self.assertEqual(scheduled_profile(s,t),'Default')
        for t in ('07:00','21:59'):self.assertIsNone(scheduled_profile(s,t))
        for bad in ({**s,'start':'25:00'},{**s,'end':'22:00'},{**s,'profile':[]}):
            with self.assertRaises(ValueError):schedule_settings(bad,self.p.data['profiles'])
    def test_schedule_game_priority_and_persistence(self):
        d=self.p.state();d['profiles']['Night']=default_profile();d['profiles']['Game']=default_profile();d.update(enabled=True,schedule={'profile':'Night','start':'22:00','end':'07:00'},games={'123':'Game'});self.p.save(d)
        p=GameProfiles(self.controller);self.assertEqual(p.state()['schedule']['profile'],'Night')
        with patch('game_profiles.scheduled_profile',return_value='Night'):
            p.tick([]);p.tick([]);self.assertEqual(p.active,'Night');p.tick(['123']);p.tick(['123']);self.assertEqual(p.active,'Game')
        self.assertTrue(all(c.args[1]['rgb_only'] for c in self.controller.action.call_args_list))
    def test_automatic_lighting_does_not_change_display(self):
        c=PortableController(config=self.tmp.name,demo=True);c.action('startup');c.action('external_scan')
        with patch.object(c,'run',wraps=c.run) as run:
            r=c.action('sync_rgb',{'color':'ffffff','brightness':35,'rgb_only':True});self.assertTrue(r['ok']);self.assertIsNone(r['sync_lcd_brightness']);self.assertFalse(any(x.args[0][:3]==['set','lcd','screen'] for x in run.call_args_list))
    def test_simulation_extra_scenarios(self):
        self.assertEqual(simulation('stall')['devices'][0]['readings'][0]['value'],0)
        self.assertEqual(len(simulation('missing_sensor')['devices'][0]['readings']),1)
        self.assertEqual(len(simulation('mixed')['devices']),2)
    def test_tray_has_one_profile_action_and_designer(self):
        root=Path(__file__).parent;s=(root/'desktop_window.py').read_text();h=(root/'interface.html').read_text();self.assertEqual(s.count("menu.addAction('Apply hardware profile…'"),1);self.assertNotIn("menu.addMenu('Apply hardware profile')",s);self.assertNotIn("menu.addAction('Choose hardware profile",s)
        for id in ('thermalLightingPanel','lcdDesignerPanel','schedulePanel'):self.assertIn('id="'+id+'"',h)
        self.assertIn("$('lcdFile').files=dt.files",h)
