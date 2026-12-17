import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from portable import PortableController, DASHBOARD_PANELS

class FanPanelTests(unittest.TestCase):
    def test_quick_colours_removed_and_custom_controls_preserved(self):
        s=Path(__file__).with_name('interface.html').read_text()
        for text in ('id="quickPanel"','id="swatches"','id="off"',"$('off')",'Quick colours'):
            self.assertNotIn(text,s)
        for text in ('id="customPanel"','id="channelPanel"','id="savedPanel"','value="fixed">Solid colour','value="off">Lights off','id="apply"','id="restore"'):
            self.assertIn(text,s)
        self.assertNotIn('quickPanel',DASHBOARD_PANELS)
    def test_old_dashboard_preferences_still_load(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'demo-dashboard.json'
            path.write_text('{"quickPanel":false,"customPanel":false,"channelPanel":true}')
            c=PortableController(config=tmp,demo=True)
            self.assertNotIn('quickPanel',c.dashboard_visibility)
            self.assertFalse(c.dashboard_visibility['customPanel'])
            self.assertTrue(c.dashboard_visibility['channelPanel'])
