"""Named LCD profiles: capture, private storage, compatibility and restoration."""
import base64,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from game_profiles import GameProfiles,default_profile
from portable import PortableController,LCD_MODEL

ROOT=Path(__file__).parent
class CompleteProfilesTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.c=PortableController(config=tmp.name,demo=True);self.c.action('startup');self.p=GameProfiles(self.c)
    def upload(self,mode):
        settings={'mode':mode,'image':base64.b64encode((ROOT/'samples'/('lcd-test.gif' if mode=='gif' else 'lcd-test.png')).read_bytes()).decode()}
        self.assertTrue(self.c.action('lcd',settings)['ok']);return settings['image']
    def save(self,name,brightness):
        s=self.p.state();s['profiles'][name]=default_profile();return self.p.save(s,{'name':name,'brightness':brightness})
    def test_named_graphics_independent_and_reloaded(self):
        png=self.upload('static');self.save('Default',21);gif=self.upload('gif');self.save('Gaming',74)
        self.p=GameProfiles(self.c)
        for name,image,mode,brightness in [('Default',png,'static',21),('Gaming',gif,'gif',74)]:
            with patch.object(self.c,'action',wraps=self.c.action) as action:
                r=self.p.apply(name);self.assertTrue(r['display_result']['ok']);self.assertTrue(r['display_result']['mode_applied']);self.assertEqual(r['display_result']['brightness'],brightness)
                self.assertEqual(action.call_args_list[-1].args,('lcd',{'mode':'brightness','value':brightness}))
            self.assertEqual(self.c.read_saved_lcd()['settings']['image'],image);self.assertEqual(self.c.read_saved_lcd()['settings']['mode'],mode)
    def test_private_summary_and_unrelated_edits(self):
        image=self.upload('gif');s=self.save('Default',42);self.assertEqual(s['profiles']['Default']['display'],{'brightness':42,'mode':'gif'});self.assertNotIn(image,json.dumps(s));s['games']={'123':'Default'};self.p.save(s);self.assertEqual(GameProfiles(self.c).data['profiles']['Default']['display']['record']['settings']['image'],image)
    def test_default_protection_with_graphic(self):
        image=self.upload('static');s=self.save('Default',20);del s['profiles']['Default'];self.p.save(s);self.assertEqual(self.p.data['profiles']['Default']['display']['record']['settings']['image'],image)
    def test_automatic_does_not_replay_graphic(self):
        self.upload('gif');self.save('Default',22)
        with patch.object(self.c,'action',return_value={'ok':True}) as action:
            self.assertIsNone(self.p.apply('Default',automatic=True)['display_result']);action.assert_called_once();self.assertEqual(action.call_args.args[0],'sync_rgb')
    def test_mismatched_device_and_repair_gate(self):
        self.upload('gif');self.save('Default',22);d=self.p.data['profiles']['Default']['display'];self.c.selected['nzxt-kraken']=LCD_MODEL
        with patch.object(self.c,'action',return_value={'ok':True}) as action:
            self.assertFalse(self.p.apply_display(d)['ok']);action.assert_not_called()
            d['device']=LCD_MODEL;d['record']['device']=LCD_MODEL;self.c.lcd_repair_enabled=False;self.assertFalse(self.p.apply_display(d)['ok']);action.assert_called_once_with('lcd',{'mode':'brightness','value':22})
    def test_partial_failure_keeps_cooling_available(self):
        self.upload('gif');self.save('Default',22)
        with patch.object(self.c,'action',side_effect=[{'ok':True},{'ok':False},{'ok':True}]):
            r=self.p.apply('Default');self.assertFalse(r['display_result']['ok']);self.assertTrue(r['display_result']['brightness_applied']);self.assertIsNotNone(r['cooling'])
    def test_invalid_capture_rejected(self):
        for capture in ({'name':'Default','brightness':101},{'name':'missing','brightness':20},{'name':'Default','brightness':True}):
            with self.assertRaises(ValueError):self.p.save(self.p.state(),capture)
        with self.assertRaises(ValueError):self.p.save({}, {'name':'Default','brightness':20})
    def test_title_style_and_ui_wiring(self):
        html=(ROOT/'interface.html').read_text();self.assertIn('#profilesPanel>.panel-toggle>summary{color:var(--text);font-size:14px;font-weight:600;margin-top:0}',html);self.assertIn('capture_display:captureDisplay',html);self.assertIn('await loadSavedLCD();}if(d.brightness_applied)',html)
