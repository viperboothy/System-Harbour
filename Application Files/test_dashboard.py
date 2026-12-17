import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from portable import PortableController, DASHBOARD_PANELS

class DashboardTests(unittest.TestCase):
    def test_defaults_and_persistence(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            self.assertEqual(c.state()['dashboard_visibility'],dict.fromkeys(DASHBOARD_PANELS,True))
            c.action('dashboard_preferences',{'hubSpeedPanel':False,'previewPanel':False})
            new=PortableController(config=tmp,demo=True)
            self.assertFalse(new.state()['dashboard_visibility']['hubSpeedPanel'])
            self.assertFalse(new.state()['dashboard_visibility']['previewPanel'])
            self.assertTrue(new.state()['dashboard_visibility']['coolingPanel'])
            new.action('dashboard_preferences',dict.fromkeys(DASHBOARD_PANELS,True))
            self.assertTrue(all(PortableController(config=tmp,demo=True).state()['dashboard_visibility'].values()))
    def test_invalid_updates_do_not_change_preferences(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            for settings in ({'unknown':False},{'hubSpeedPanel':0},None,[]):
                with self.assertRaises(ValueError): c.action('dashboard_preferences',settings)
            self.assertTrue(all(c.dashboard_visibility.values()))
            self.assertFalse(c.dashboard_path.exists())
    def test_no_hardware_io_or_monitor_pause(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            with patch.object(c,'run') as run,patch.object(c.external,'action') as ext:
                c.action('dashboard_preferences',{'coolingPanel':False,'externalPanel':False})
                run.assert_not_called();ext.assert_not_called()
                self.assertEqual(c.pending_actions,0)
            self.assertEqual(c.dashboard_path.name,'demo-dashboard.json')
    def test_corrupt_preferences_and_demo_isolation(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'demo-dashboard.json';path.write_text('{"hubSpeedPanel":false,"syncPanel":0,"unknown":false}')
            c=PortableController(config=tmp,demo=True)
            self.assertFalse(c.dashboard_visibility['hubSpeedPanel']);self.assertTrue(c.dashboard_visibility['syncPanel']);self.assertNotIn('unknown',c.dashboard_visibility)
            path.write_text('bad json');self.assertTrue(all(PortableController(config=tmp,demo=True).dashboard_visibility.values()))
    def test_hidden_targets_still_sync(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.action('startup');c.action('external_scan')
            c.action('dashboard_preferences',{'externalPanel':False,'lcdPanel':False,'channelPanel':False})
            r=c.action('sync_rgb',{'color':'8000ff','brightness':40})
            self.assertTrue(r['ok']);self.assertEqual(r['sync_lcd_brightness'],40)
            self.assertIn('330066',str(r['results']))
