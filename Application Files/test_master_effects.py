import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from portable import PortableController, master_sdk_mode
from rgb_sdk import inventory,operate
from test_external import device
from types import SimpleNamespace as S

class SharedEffectsTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup);self.c=PortableController(config=t.name,demo=True);self.c.action('startup');self.c.action('external_scan')
    def test_rainbow_across_hub_ram_gpu_and_lcd(self):
        with patch.object(self.c.external,'action',wraps=self.c.external.action) as ext,patch.object(self.c,'run',wraps=self.c.run) as run:
            r=self.c.action('sync_rgb',{'color':'ff8040','effect':'rainbow','brightness':40})
            self.assertTrue(r['ok']);self.assertEqual(self.c.profile['sync']['effect'],'spectrum-wave');self.assertEqual(r['sync_lcd_brightness'],40)
            self.assertEqual([a.args[1]['mode'] for a in ext.call_args_list],['Rainbow','Rainbow','Rainbow Wave']);self.assertIn('brightness not adjustable',r['sync_summary']);self.assertFalse(any(a.args[0][:2] in (['set','fan'],['set','pump']) for a in run.call_args_list))
    def test_breathing_scales_colour_skips_gpu(self):
        with patch.object(self.c.external,'action',wraps=self.c.external.action) as ext:
            r=self.c.action('sync_rgb',{'color':'ff8040','effect':'breathing','brightness':50})
            self.assertTrue(r['ok']);self.assertEqual(self.c.profile['sync']['colors'],['804020']);self.assertEqual([a.args[1]['key'] for a in ext.call_args_list],['ram1','ram2']);self.assertIn('1 skipped',r['sync_summary'])
    def test_spectrum_cycle_leaves_other_devices(self):
        self.c.action('sync_rgb',{'color':'abcdef','brightness':100})
        before=self.c.profile.copy()
        with patch.object(self.c.external,'action',wraps=self.c.external.action) as ext:
            r=self.c.action('sync_rgb',{'color':'abcdef','effect':'spectrum-cycle','brightness':100})
            self.assertTrue(r['ok']);self.assertEqual(before,self.c.profile);self.assertEqual(ext.call_count,1);self.assertEqual(ext.call_args.args[1]['mode'],'Spectrum Cycle');self.assertIn('3 skipped',r['sync_summary'])
    def test_all_off_and_restore_effect(self):
        for setting in ({'off':True,'brightness':70},{'off':False,'brightness':0}):
            r=self.c.action('sync_rgb',{'color':'abcdef','effect':'rainbow',**setting});self.assertTrue(r['ok']);self.assertEqual(self.c.profile['sync']['effect'],'off');self.assertEqual(r['sync_lcd_brightness'],0)
        self.c.action('sync_rgb',{'color':'abcdef','effect':'rainbow','brightness':70,'off':True})
        c=PortableController(config=self.c.config,demo=True);self.assertEqual(c.master_lighting,{'color':'abcdef','brightness':70,'off':True,'effect':'rainbow'})
    def test_bad_effect_no_writes(self):
        with patch.object(self.c,'run') as run,patch.object(self.c.external,'action') as ext:
            with self.assertRaises(ValueError):self.c.action('sync_rgb',{'color':'abcdef','effect':'external control','brightness':100})
            run.assert_not_called();ext.assert_not_called()
    def test_ram_native_modes_advertised_only(self):
        d=device(kind='DRAM');d.modes.append(S(name='External Control',color_mode=S(name='NONE')));r=inventory([d])[0];self.assertIn('Rainbow',[m['name'] for m in r['modes']]);self.assertNotIn('External Control',[m['name'] for m in r['modes']]);operate(S(devices=[d]),{'action':'apply','key':r['key'],'mode':'Rainbow'},tuple);d.set_mode.assert_called_once_with('Rainbow',save=False);d.set_color.assert_not_called()
    def test_ui_removes_old_shortcuts(self):
        s=Path(__file__).with_name('interface.html').read_text();self.assertIn('id="syncEffect"',s);self.assertNotIn('id="extAddExact"',s);self.assertNotIn('id="extReviewRam"',s);self.assertIn('reviewRam();',s);self.assertIn('id="extAddSuggested"',s);self.assertIn('id="extSetup"',s)
