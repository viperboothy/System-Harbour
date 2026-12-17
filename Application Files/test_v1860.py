"""Settings relocation: stable action IDs, modal visibility and immediate stop access."""
import unittest
from pathlib import Path
from test_v1859 import LayoutParser

class GPUSettingsLayoutTests(unittest.TestCase):
    def setUp(self):
        self.source=Path(__file__).with_name('interface.html').read_text()
        self.p=LayoutParser();self.p.feed(self.source)
    def ancestors(self,id):
        self.assertEqual(len(self.p.nodes[id]),1,id)
        return self.p.nodes[id][0][2]
    def test_advanced_and_factory_in_cooling_settings(self):
        for id in ['gpuAdvancedOptions','gpuFactoryAll','gpuProfileSave','gpuSystemwideStart','gpuDriverRestore']:
            attrs=[a for _,a in self.ancestors(id)]
            self.assertTrue(any(a.get('data-settings-content')=='cooling' for a in attrs),id)
            self.assertNotIn('gpuControlPanel',[a.get('id') for a in attrs])
        self.assertNotIn('details',[t for t,_ in self.ancestors('gpuFactoryAll')])
    def test_diagnostics_in_diagnostics_settings(self):
        for id in ['gpuTroubleshooting','gpuResponseCopy','gpuFanReport','gpuBaseline','commandDetails']:
            self.assertTrue(any(a.get('data-settings-content')=='developer' for _,a in self.ancestors(id)),id)
    def test_immediate_stop_routes_remain_on_dashboard(self):
        for id in ['gpuStaticStop','gpuBackgroundStopQuick']:
            self.assertIn('gpuControlPanel',[a.get('id') for _,a in self.ancestors(id)])
        self.assertIn("$('gpuBackgroundStopQuick').onclick=()=>systemwideAction('systemwide_stop')",self.source)
    def test_settings_feedback_and_navigation(self):
        for id in ['gpuSettingsFeedback','gpuSettingsResult','gpuSettingsState','gpuSettingsResponse','gpuSettingsDevice']:
            self.assertIn('settingsWindow',[a.get('id') for _,a in self.ancestors(id)])
        self.assertIn('data-settings-page="cooling"',self.source)
        self.assertNotIn('data-open-settings="cooling"',self.source.split('</main>',1)[0])
        self.assertIn("gpuButtons();$('gpuMinimumPanel').scrollIntoView",self.source)
