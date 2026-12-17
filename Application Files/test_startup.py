import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from portable import PortableController, LCD_MODEL
from managed_rgb import ManagedRGB
from external_rgb import ExternalRGB

class StartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.c=PortableController(config=self.tmp.name,demo=True)
    def test_startup_initializes_once_and_never_sets_speeds_or_colors(self):
        with patch.object(self.c,'run',wraps=self.c.run) as run:
            r=self.c.action('startup');self.assertTrue(r['ok'])
            self.assertTrue(all(r[k] for k in ('initialized','kraken_initialized','hub_fan_initialized')))
            self.assertEqual(sum(call.args[0]==['initialize'] for call in run.call_args_list),3)
            self.assertTrue(all(call.args[0] in (['initialize'],['status']) for call in run.call_args_list))
            count=run.call_count;self.c.action('startup');self.assertEqual(run.call_count,count)
    def test_preferences_persist_and_disable_initialization(self):
        self.c.action('startup_preferences',{'initialize':False,'openrgb':False})
        c=PortableController(config=self.tmp.name,demo=True)
        with patch.object(c,'run') as run,patch.object(c.external,'action') as ext:
            self.assertTrue(c.action('startup')['ok']);run.assert_not_called()
            self.assertFalse(c.kraken_initialized);c.action('external_startup');ext.assert_not_called()
    def test_failed_pump_readback_blocks_controls(self):
        def run(args,role):
            return dict(ok=True,command='mock',output='Liquid temperature 25.0 °C\nPump speed 0 rpm' if args==['status'] else 'OK')
        with patch.object(self.c,'run',side_effect=run):
            r=self.c.action('startup');self.assertFalse(r['ok']);self.assertFalse(r['kraken_initialized']);self.assertTrue(r['initialized']);self.assertFalse(self.c.action('startup')['ok'])
    def test_shared_hub_initializes_only_once(self):
        def scan():
            self.c.selected={'nzxt-rgb':'shared','nzxt-kraken':None,'nzxt-fan-hub':'shared'}
            return []
        with patch.object(self.c,'scan',side_effect=scan),patch.object(self.c,'run',return_value=dict(ok=True,command='mock',output='OK')) as run:
            r=self.c.action('startup');run.assert_called_once_with(['initialize'],'nzxt-rgb');self.assertTrue(r['initialized'] and r['hub_fan_initialized'])
    def test_remember_lcd_only_after_success(self):
        self.c.selected['nzxt-kraken']=LCD_MODEL;self.c.kraken_initialized=True
        with patch.object(self.c,'lcd_repair_action',return_value=[dict(ok=False,command='mock',output='error')]):
            self.c.action('lcd_repair_enable',{'approved':True,'remember':True});self.assertFalse(self.c.startup_options['lcd_repair'])
        with patch.object(self.c,'lcd_repair_action',return_value=[dict(ok=True,command='mock',output='ok')]):
            self.c.action('lcd_repair_enable',{'approved':True,'remember':True});self.assertTrue(self.c.startup_options['lcd_repair'])
            self.c.action('lcd_repair_disable',{});self.assertFalse(self.c.startup_options['lcd_repair'])
        with self.assertRaises(ValueError):self.c.action('startup_preferences',{'lcd_repair':True})
    def test_remembered_lcd_checks_actual_firmware(self):
        self.c.save_startup({'lcd_repair':True})
        def scan():
            self.c.selected={'nzxt-rgb':None,'nzxt-kraken':LCD_MODEL,'nzxt-fan-hub':None};return []
        def run(args,role):
            return dict(ok=True,command='mock',output='Firmware version 2.0.0' if args==['initialize'] else 'Liquid temperature 25.0 °C\nPump speed 1200 rpm')
        with patch.object(self.c,'scan',side_effect=scan),patch.object(self.c,'run',side_effect=run),patch.object(self.c,'lcd_repair_action') as repair:
            r=self.c.action('startup');self.assertFalse(r['ok']);repair.assert_not_called();self.assertTrue(r['kraken_initialized'])
    def test_remembered_lcd_restores_on_approved_firmware(self):
        self.c.save_startup({'lcd_repair':True})
        def scan():
            self.c.selected={'nzxt-rgb':None,'nzxt-kraken':LCD_MODEL,'nzxt-fan-hub':None};return []
        def run(args,role):
            return dict(ok=True,command='mock',output='├── Firmware version   1.1.0' if args==['initialize'] else 'Liquid temperature 25.0 °C\nPump speed 1200 rpm')
        with patch.object(self.c,'scan',side_effect=scan),patch.object(self.c,'run',side_effect=run),patch.object(self.c,'lcd_repair_action',return_value=[dict(ok=True,command='mock',output='ok')]) as repair:
            self.assertTrue(self.c.action('startup')['ok']);repair.assert_called_once_with('lcd_repair_enable',{'approved':True})
    def test_external_startup_once_and_demo_scan(self):
        with patch.object(self.c.external,'action',wraps=self.c.external.action) as action:
            r=self.c.action('external_startup');self.assertEqual(len(r['external']['devices']),3)
            count=action.call_count;self.c.action('external_startup');self.assertEqual(action.call_count,count)

class OpenRGBStartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.e=ExternalRGB();self.e.venv=Path(self.tmp.name);p=self.e.venv/'bin/python';p.parent.mkdir();p.touch()
        self.m=Mock(spec=ManagedRGB);self.e.manager=self.m
        self.m.binary.return_value='/tmp/OpenRGB.AppImage';self.m.running.return_value=False;self.m.listening.return_value=False;self.m.other_running.return_value=False;self.m.gui=None
        self.m.detector_config.return_value=({}, {'NZXT':False,'GPU A':True,'Other':False});self.m.approved_detectors.return_value=['GPU A'];self.m.verified_detectors.return_value=['GPU A'];self.m.is_nzxt_detector.side_effect=lambda k:k=='NZXT';self.m.start.return_value='started'
    def test_only_approved_configuration_starts(self):
        with patch.object(self.e,'action',return_value=[dict(ok=True,command='scan',output='ok')]) as scan:
            self.assertTrue(self.e.startup()[0]['ok']);self.m.start.assert_called_once_with(True);scan.assert_called_once_with('external_scan',{})
            self.m.auto_configure.assert_not_called();self.m.stop_all.assert_not_called()
    def test_changed_or_missing_approval_blocks_start(self):
        for enabled in ([],['Other'],['GPU A','Other'],['GPU A','NZXT']):
            self.m.detector_config.return_value=({}, {k:k in enabled for k in ('NZXT','GPU A','Other')})
            self.assertFalse(self.e.startup()[0]['ok'])
        self.m.start.assert_not_called()
    def test_existing_process_not_closed(self):
        self.m.listening.return_value=True
        self.assertFalse(self.e.startup()[0]['ok']);self.m.start.assert_not_called();self.m.stop_all.assert_not_called()
    def test_failed_scan_stops_owned_backend(self):
        with patch.object(self.e,'action',return_value=[dict(ok=False,command='scan',output='failure')]):
            self.assertFalse(self.e.startup()[0]['ok']);self.m.stop.assert_called_once()
    def test_browser_polls_before_openrgb_startup(self):
        s=Path(__file__).with_name('interface.html').read_text()
        self.assertIn("await action('startup');await refreshGameProfiles();restoreControlPrefs(controlPrefs);await loadSavedLCD();pollLive();",s)
        self.assertIn("await action('external_startup')",s)
