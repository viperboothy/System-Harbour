"""Centralised diagnostics layout and preservation of normal controls."""
import unittest
from pathlib import Path
from test_v1859 import LayoutParser

class CentralDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.source=Path(__file__).with_name('interface.html').read_text()
        self.p=LayoutParser(); self.p.feed(self.source)
    def inside(self,id,page):
        self.assertEqual(len(self.p.nodes[id]),1,id)
        self.assertTrue(any(a.get('data-settings-content')==page for _,a in self.p.nodes[id][0][2]),id)
    def test_hardware_diagnostics(self):
        for id in ('scan','setupCheck','installCli','updateCli','repairAliases','repairPermissions','krakenInit','krakenStatus','liveToggle','init','check','hubFanInit','hubFanStatus','setupBinary','devices'):
            self.inside(id,'developer')
    def test_rgb_and_lcd_diagnostics(self):
        for id in ('extInventoryPanel','extInventoryCheck','extRamAdmin','extCheck','extDiagnostics','lcdRepairBox','lcdRepairEnable','lcdRepairDisable','lcdIdleRecovery'):
            self.inside(id,'developer')
    def test_gpu_and_console_diagnostics(self):
        for id in ('gpuCapabilities','gpuResponseCopy','gpuFanCopy','gpuBaseline','commandDetails','copyLog','clearLog'):
            self.inside(id,'developer')
    def test_normal_preferences_and_setup_remain(self):
        for page,ids in [('general',('startupInit','desktopLogin','liveInterval','quit')),('hardware',('rgbDevice','krakenDevice','fanDevice')),('rgb',('extAutomatic','extSetup','extConfigure','extStart')),('lcd',('orientationOffset',)),('cooling',('gpuFactoryAll','gpuDriverRestore'))]:
            for id in ids:self.inside(id,page)
    def test_feedback_and_shortcuts(self):
        for id in ('diagnosticsHardwareStatus','diagnosticsRGBStatus','diagnosticsLCDStatus'):
            self.inside(id,'developer');self.assertIn("'"+id+"'",self.source)
        self.assertEqual(self.source.count('data-open-settings="developer">Open Diagnostics'),3)
    def test_no_duplicate_ids(self):
        self.assertEqual([id for id,items in self.p.nodes.items() if len(items)!=1],[])

    def test_duplicate_gpu_card_removed_and_telemetry_preserved(self):
        self.assertNotIn('gpuReadingsPanel',self.p.nodes)
        self.inside('gpuReadings','developer')
        for id in ('overviewGPUHotspot','overviewCPUTemperature','liquidReading'):
            self.assertIn('readingsPanel',[a.get('id') for _,a in self.p.nodes[id][0][2]])
        self.assertIn("const host=$('gpuReadings')",self.source)
    def test_dashboard_preferences_match_visible_panels(self):
        from portable import DASHBOARD_PANELS
        panels={id for id,items in self.p.nodes.items() for tag,attrs,anc in items if tag=='section' and 'panel' in attrs.get('class','').split() and any(t=='main' for t,_ in anc) and not any(a.get('id')=='healthPage' for _,a in anc)}
        self.assertEqual(set(DASHBOARD_PANELS),panels)
