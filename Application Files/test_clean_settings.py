import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from portable import PortableController
from external_rgb import ExternalRGB
import hardware_inventory as h

class CleanSettingsTests(unittest.TestCase):
    def test_master_preferences_survive_restart_without_writes(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.action('startup');c.action('external_scan')
            c.action('sync_rgb',{'color':'ABCDEF','brightness':40,'off':True})
            with patch.object(PortableController,'run') as run:
                new=PortableController(config=tmp,demo=True)
                self.assertEqual(new.state()['master_lighting'],{'color':'abcdef','brightness':40,'off':True})
                run.assert_not_called()
    def test_master_invalid_cache_ignored(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.master_path.write_text('{"color":"invalid","brightness":50,"off":false}')
            self.assertIsNone(PortableController(config=tmp,demo=True).master_lighting)
    def test_alternative_only_research(self):
        board={'board_vendor':'ASUSTeK COMPUTER INC.','board_name':'TUF GAMING B850I WIFI NEO'};usb=[{'vendor':'0b05','product':'1cd2'}]
        self.assertEqual(h.alternative_backends(board,usb)[0]['status'],'experimental')
        self.assertEqual(h.recommendations([],[],['ASUS Aura Motherboard'],board,usb),[])
        name='ASUS Aura USB Mainboard Device (0B05 1CD2)'
        self.assertEqual(h.recommendations([],[],[name],board,usb)[0]['name'],name)
    def test_version_check_no_detection_and_once(self):
        e=ExternalRGB();p=Mock(returncode=0,stdout='OpenRGB 1.1\n',stderr='')
        with patch.object(e.manager,'binary',return_value='/tmp/OpenRGB.AppImage'),patch('external_rgb.subprocess.run',return_value=p) as run:
            e.check_backend_version();e.check_backend_version();run.assert_called_once();self.assertEqual(e.backend_version,'1.1');self.assertIn('--nodetect',run.call_args.args[0]);self.assertIn('--noautoconnect',run.call_args.args[0])
    def test_startup_loads_inventory_before_scan(self):
        e=ExternalRGB();order=[]
        with patch.object(e,'check_inventory',side_effect=lambda:order.append('inventory') or []),patch.object(e,'startup',side_effect=lambda:order.append('startup') or []),patch.object(e,'check_backend_version',return_value=[]):
            e.action('external_startup',{});self.assertEqual(order,['inventory','startup'])
    def test_clean_settings_layout(self):
        s=Path(__file__).with_name('interface.html').read_text();self.assertNotIn('id="diagnostics"',s);self.assertNotIn('id="backToControls"',s);self.assertIn('Hardware details &amp; repair',s);self.assertIn('s.master_lighting',s)
