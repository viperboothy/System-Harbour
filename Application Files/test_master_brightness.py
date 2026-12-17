import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path
from portable import PortableController
from external_rgb import ExternalRGB

class MasterBrightnessTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.c=PortableController(config=tmp.name,demo=True)
        self.c.action('startup');self.c.action('external_scan')
    def test_master_applies_scaled_colour_and_native_lcd(self):
        self.assertTrue(self.c.kraken_initialized)
        with patch.object(self.c,'run',wraps=self.c.run) as run,patch.object(self.c.external,'action',wraps=self.c.external.action) as ext:
            r=self.c.action('sync_rgb',{'color':'ff8040','brightness':50})
            self.assertTrue(r['ok']);self.assertEqual(r['sync_lcd_brightness'],50)
            self.assertEqual(self.c.profile['sync']['colors'],['804020'])
            self.assertEqual(ext.call_count,3)
            self.assertTrue(all(x.args[1]['color']=='804020' for x in ext.call_args_list))
            self.assertIn(['set','lcd','screen','brightness','50'],[x.args[0] for x in run.call_args_list]);self.assertFalse(any(x.args[0][:2] in (['set','fan'],['set','pump']) for x in run.call_args_list))
    def test_all_off_then_restore_no_compounding(self):
        for level in (30,0,30,100):
            r=self.c.action('sync_rgb',{'color':'ffffff','brightness':level});self.assertTrue(r['ok']);self.assertEqual(r['sync_lcd_brightness'],level)
            if level==0:self.assertEqual(self.c.profile['sync']['effect'],'off')
            else:self.assertEqual(self.c.profile['sync']['colors'],['4d4d4d' if level==30 else 'ffffff'])
        r=self.c.action('sync_rgb',{'color':'abcdef','brightness':100,'off':True});self.assertEqual(r['sync_lcd_brightness'],0)
    def test_invalid_brightness_no_writes(self):
        with patch.object(self.c,'run') as run,patch.object(self.c.external,'action') as ext:
            for value in (-1,101,True,50.0,'50',None):
                with self.assertRaises(ValueError):self.c.action('sync_rgb',{'color':'ff8040','brightness':value})
            run.assert_not_called();ext.assert_not_called()
    def test_lcd_only(self):
        self.c.initialized=False;self.c.external.devices=[]
        r=self.c.action('sync_rgb',{'color':'ffffff','brightness':25});self.assertTrue(r['ok']);self.assertEqual(r['sync_lcd_brightness'],25)
    def test_lcd_failure_visible(self):
        original=self.c.run
        def run(args,*a,**k):
            if args[:4]==['set','lcd','screen','brightness']:return dict(ok=False,command='LCD',output='failed')
            return original(args,*a,**k)
        with patch.object(self.c,'run',side_effect=run):
            r=self.c.action('sync_rgb',{'color':'ffffff','brightness':40});self.assertFalse(r['ok']);self.assertIsNone(r['sync_lcd_brightness']);self.assertIn('4 target(s) accepted',r['sync_summary'])
    def test_legacy_colour_only_leaves_lcd(self):
        with patch.object(self.c,'run',wraps=self.c.run) as run:
            r=self.c.action('sync_rgb',{'color':'ffffff'});self.assertIsNone(r['sync_lcd_brightness']);self.assertFalse(any(x.args[0][:3]==['set','lcd','screen'] for x in run.call_args_list))
    def test_status_distinguishes_inventory_approval_and_sdk(self):
        e=ExternalRGB(demo=True);e.inventory={'ram':[{'Manufacturer':'V-Color','Part Number':'TMXSAL1660830KWK'}],'motherboard':{'board_name':'ASUS Board'},'suggestions':[{'name':'ASUS Board USB','kind':'motherboard','confidence':'exact'}]}
        rows=e.pending_lighting();self.assertIn('no verified',rows[0]['reason']);self.assertIn('approve',rows[1]['reason'])
        rows=e.pending_lighting({'approved_detectors':['ASUS Board USB']});self.assertIn('not running',rows[1]['reason'])
        rows=e.pending_lighting({'approved_detectors':['ASUS Board USB'],'managed':True});self.assertIn('SDK has not exposed',rows[1]['reason'])
    def test_ui_has_master_slider(self):
        s=Path(__file__).with_name('interface.html').read_text();self.assertIn('id="syncBrightness"',s);self.assertIn("brightness:Number($('syncBrightness').value)",s);self.assertIn('sync_lcd_brightness',s)
