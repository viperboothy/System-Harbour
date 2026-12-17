import unittest, subprocess, shutil
from pathlib import Path
from test_v1859 import LayoutParser
HTML=Path(__file__).with_name('interface.html').read_text()
class RefinementTests(unittest.TestCase):
    def test_relocated_controls(self):
        p=LayoutParser();p.feed(HTML)
        for page,ids in [('cooling',['gpuMinimumPanel','gpuZeroPanel','gpuOverdriveHelp','gpuFanRead','gpuFanReset']),('lcd',['orientation','applyOrientation']),('profiles',['restore'])]:
            for id in ids:
                self.assertIn(page,[a.get('data-settings-content') for _,a in p.nodes[id][0][2]],id)
        for id in ['brightness','applyBrightness']:
            self.assertIn('lcdPanel',[a.get('id') for _,a in p.nodes[id][0][2]])
        self.assertFalse(any(len(v)!=1 for v in p.nodes.values()))
    def test_dashboard_essentials(self):
        p=LayoutParser();p.feed(HTML)
        for id in ['gpuDutyFloor','gpuDutyFloorValue','gpuFanApply','gpuStaticStop','gpuBackgroundStopQuick']:
            self.assertIn('gpuControlPanel',[a.get('id') for _,a in p.nodes[id][0][2]])
        for id in ['overviewGPUFanRPM','overviewGPUHotspot','overviewCPUTemperature','liquidReading']:
            self.assertIn('readingsPanel',[a.get('id') for _,a in p.nodes[id][0][2]])
        self.assertIn('settingsSearch',p.nodes)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_curve_floor_preserves_temperatures_and_high_duty(self):
        fn=HTML[HTML.index('function gpuFloorPoints('):HTML.index('function syncGPUFloor(')]
        js=fn+"\nconst a=require('node:assert/strict');const p=[[40,30],[51,48],[62,65],[74,82],[85,100]];a.deepEqual(gpuFloorPoints(p,15),[[40,15],[51,48],[62,65],[74,82],[85,100]]);a.deepEqual(gpuFloorPoints(p,60),[[40,60],[51,60],[62,65],[74,82],[85,100]]);"
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
    def test_custom_only_and_legacy_modes(self):
        self.assertIn("$('gpuCurveEdit').hidden=preset!=='custom'",HTML)
        self.assertIn("if(option.value==='auto'||option.value==='static')option.hidden=true",HTML)
        self.assertIn('id="settingsSearch"',HTML)
