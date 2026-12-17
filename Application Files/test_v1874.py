"""Linked Zero RPM selection, old draft migration, and integrated GPU exclusion."""
import unittest, subprocess, shutil
from pathlib import Path
from game_profiles import cooling_settings, default_cooling
from test_v1859 import LayoutParser
from test_master_cooling import MasterCoolingTests
from test_gpu_multivendor import MultiVendorGPU
from gpu_cooling import gpus
HTML=Path(__file__).with_name('interface.html').read_text()
class LinkedZeroTests(unittest.TestCase):
    def test_no_extra_stop_checkbox_or_fallback_option(self):
        p=LayoutParser();p.feed(HTML)
        self.assertIn('hidden',p.nodes['masterRadiatorStop'][0][1]);self.assertIn('disabled',p.nodes['masterRadiatorStop'][0][1]);self.assertNotIn('Zero RPM (running fallback)',HTML)
    def test_zero_automatically_uses_stop_without_checkbox(self):
        MasterCoolingTests().run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=false;await masterCoolingApply();assert.equal(calls.find(x=>x[0]==='cooling')[1].mode,'stop');assert.equal($('radiatorCoolingChoice').value,'zero');assert.equal($('hubCoolingChoice').value,'zero');assert.equal($('gpuCoolingChoice').value,'zero');assert(calls.find(x=>x[0]==='hub_fan_speed')[1].duty>=15);")
    def test_old_saved_profile(self):
        self.assertTrue(cooling_settings({**default_cooling(),'preset':'zero','radiatorStop':False})['radiatorStop'])
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_old_saved_radiator_choice(self):
        fn=HTML[HTML.index('function radiatorChoiceMode('):HTML.index("$('radiatorCoolingChoice').onchange=")]
        js="const assert=require('node:assert/strict');const n={};function $(id){return n[id]??={value:'normal',options:[{value:'zero'},{value:'quiet'}]}};"+fn+"restoreRadiatorChoice('zero_running');assert.equal($('coolMode').value,'stop');assert.equal($('radiatorCoolingChoice').value,'zero');$('coolMode').value='normal';restoreRadiatorChoice('quiet');assert.equal($('radiatorCoolingChoice').value,'quiet');"
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
    def test_granite_ridge_excluded_other_gpus_preserved(self):
        h=MultiVendorGPU();h.setUp();self.addCleanup(h.doCleanups)
        a=h.device('0000:0e:00.0','0x1002','amdgpu',0);(a/'device').write_text('0x13c0')
        b=h.device('0000:03:00.0','0x1002','amdgpu',1);(b/'device').write_text('0x7550')
        h.device('0000:04:00.0','0x8086','xe',2)
        self.assertEqual([x['pci'] for x in gpus(h.drm,h.pci)],['0000:03:00.0','0000:04:00.0'])
    def test_startup_restore_does_not_apply_cooling(self):
        code=HTML.split('function restoreControlPrefs(saved){',1)[1].split('// Event saves',1)[0]
        self.assertNotIn('masterCoolingApply()',code);self.assertNotIn('gpuFanAction(',code);self.assertIn("controlPrefs.masterCoolingPreset==='zero'",code);self.assertIn("controlPrefs[id]==='zero_running'?'zero'",code)

def load_tests(loader,tests,pattern):
    return loader.loadTestsFromTestCase(LinkedZeroTests)
