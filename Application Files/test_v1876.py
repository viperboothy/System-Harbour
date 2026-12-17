"""Persistent authorisation selections, unified graph rendering and saved LCD assets."""
import unittest,base64,json,subprocess,shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from portable import PortableController,LCD_MODEL
from test_v1859 import LayoutParser
HTML=Path(__file__).with_name('interface.html').read_text()
ROOT=Path(__file__).parent
class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.c=PortableController(config=self.tmp.name,demo=True);self.c.action('startup')
    def upload(self,mode='static'):
        data=(ROOT/'samples'/('lcd-test.gif' if mode=='gif' else 'lcd-test.png')).read_bytes()
        settings={'mode':mode,'image':base64.b64encode(data).decode()}
        self.assertTrue(self.c.action('lcd',settings)['ok'])
        return settings
    def test_png_roundtrip_and_reapply_after_startup(self):
        settings=self.upload();c=PortableController(config=self.tmp.name,demo=True)
        with patch.object(c,'run',wraps=c.run) as run:
            self.assertTrue(c.action('startup')['ok'])
            self.assertTrue(any(x.args[0][:4]==['set','lcd','screen','static'] for x in run.call_args_list))
            self.assertFalse(any(x.args[0][:2]==['set','fan'] for x in run.call_args_list))
        saved=c.action('lcd_saved')['display'];self.assertEqual(saved['mime'],'image/png');self.assertEqual(saved['settings']['image'],settings['image'])
    def test_gif_roundtrip_and_liquid_replacement(self):
        settings=self.upload('gif');c=PortableController(config=self.tmp.name,demo=True);c.action('startup');self.assertEqual(c.action('lcd_saved')['display']['settings']['image'],settings['image']);self.assertTrue(c.action('lcd',{'mode':'liquid'})['ok']);self.assertEqual(c.action('lcd_saved')['display']['settings'],{'mode':'liquid'})
    def test_failed_upload_retains_previous(self):
        self.upload();old=self.c.read_saved_lcd()
        with self.assertRaises(ValueError):self.c.action('lcd',{'mode':'gif','image':'invalid'})
        self.assertEqual(self.c.read_saved_lcd(),old)
    def test_brightness_does_not_overwrite_image(self):
        self.upload();old=self.c.read_saved_lcd();self.assertTrue(self.c.action('lcd',{'mode':'brightness','value':42})['ok']);self.assertEqual(self.c.read_saved_lcd(),old)
    def test_corrupt_and_mismatched_devices_not_replayed(self):
        self.upload();old=self.c.read_saved_lcd();old['device']=LCD_MODEL;self.c.lcd_saved_path.write_text(json.dumps(old));c=PortableController(config=self.tmp.name,demo=True)
        with patch.object(c,'run',wraps=c.run) as run:
            c.action('startup');self.assertFalse(any(x.args[0][:3]==['set','lcd','screen'] for x in run.call_args_list));self.assertIsNone(c.action('lcd_saved')['display'])
        c.lcd_saved_path.write_text('bad');self.assertIsNone(c.read_saved_lcd())
    def test_disabled_initialization_does_not_replay(self):
        self.upload();self.c.action('startup_preferences',{'initialize':False});c=PortableController(config=self.tmp.name,demo=True)
        with patch.object(c,'run',wraps=c.run) as run:c.action('startup');run.assert_not_called()
    def test_repair_gate(self):
        self.upload();old=self.c.read_saved_lcd();old['device']=LCD_MODEL;self.c.lcd_saved_path.write_text(json.dumps(old));self.c.selected['nzxt-kraken']=LCD_MODEL;self.c.lcd_repair_enabled=False;results=[]
        with patch.object(self.c,'kraken_action') as action:self.c.restore_saved_lcd(results);action.assert_not_called()
        self.assertIn('enable',results[0]['output'])
    def test_graph_and_brightness_locations(self):
        p=LayoutParser();p.feed(HTML);self.assertIn('lcdPanel',[a.get('id') for _,a in p.nodes['brightness'][0][2]]);self.assertIn('lcd',[a.get('data-settings-content') for _,a in p.nodes['orientation'][0][2]])
        self.assertIn('coolingGraphMarkup(pts,60)',HTML);self.assertIn('coolingGraphMarkup(points,100,active)',HTML);self.assertIn('coolingGraphMarkup(points,maxTemp===59?60:maxTemp)',HTML)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_graph_consistent_axes_and_active_overlay(self):
        fn=HTML[HTML.index('function coolingGraphMarkup('):HTML.index('function masterCurvePreview(')]
        js=fn+"""const a=require('node:assert/strict');const g=coolingGraphMarkup([[0,15],[100,100]],100),r=coolingGraphMarkup([[0,15],[60,100]],60);for(const s of [g,r]){a.match(s,/stroke=\"#bca2ff\" stroke-width=\"2.5\"/);a.match(s,/r=\"4\"/);a.match(s,/25%/);a.match(s,/75%/);a.match(s,/30,110 310,25/);}a.match(coolingGraphMarkup([[0,15],[100,100]],100,[[0,30],[100,100]]),/stroke-dasharray=\"5 4\"/);a.equal(coolingGraphMarkup([],60),'');"""
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
