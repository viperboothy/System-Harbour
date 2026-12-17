"""Single dashboard Settings entry; retain internal navigation and safety controls."""
import unittest
from pathlib import Path
from html.parser import HTMLParser
from test_v1859 import LayoutParser
HTML=Path(__file__).with_name('interface.html').read_text()
class SingleSettingsEntryTests(unittest.TestCase):
    def test_header_is_only_settings_entry(self):
        class Buttons(HTMLParser):
            def __init__(self): super().__init__();self.entries=[]
            def handle_starttag(self,tag,attrs):
                a=dict(attrs)
                if tag in ('button','a') and ('data-open-settings' in a or a.get('id')=='openSettings' or 'openSettings(' in a.get('onclick','')): self.entries.append(a.get('id'))
        p=Buttons();p.feed(HTML.split('</main>',1)[0]);self.assertEqual(p.entries,['openSettings'])
        self.assertIn("$('openSettings').onclick=()=>openSettings()",HTML)
    def test_internal_navigation_and_immediate_recovery(self):
        p=LayoutParser();p.feed(HTML)
        self.assertIn('data-open-settings="authorisation"',HTML.split('</main>',1)[1])
        for id in ('gpuStaticStop','gpuBackgroundStopQuick','fullSpeed'):
            self.assertIn('main',[tag for tag,_ in p.nodes[id][0][2]])
        for id in ('gpuFactoryAll','masterCoolingConfirm','gpuFanConfirm'):
            self.assertIn('settingsWindow',[a.get('id') for _,a in p.nodes[id][0][2]])
        self.assertIn('function installAuthorisationTooltips(',HTML)
