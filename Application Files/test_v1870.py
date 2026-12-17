import unittest
from pathlib import Path
from test_v1859 import LayoutParser
import test_master_cooling as master
from portable import PortableController

HTML=Path(__file__).with_name('interface.html').read_text()
class CoolingControlSyncTests(unittest.TestCase):
    def run_js(self,code):
        master.MasterCoolingTests().run_js(code)
    def test_shared_selects(self):
        parser=LayoutParser();parser.feed(HTML)
        for name in ['gpuCoolingChoice','radiatorCoolingChoice','hubCoolingChoice']:
            self.assertEqual(len(parser.nodes[name]),1)
            self.assertNotIn('hidden',parser.nodes[name][0][1])
            fragment=HTML.split(f'id="{name}"',1)[1].split('</select>',1)[0]
            for label in ['Quiet','Balanced','Performance','Maximum cooling']:
                self.assertIn(label,fragment)
    def test_master_performance_updates_individual_controls(self):
        self.run_js("$('masterCoolingPreset').value='performance';$('masterRadiatorFloor').value='72';$('masterCaseFloor').value='80';await masterCoolingApply();assert.equal($('gpuCoolingChoice').value,'performance');assert.equal($('radiatorCoolingChoice').value,'performance');assert.equal($('hubCoolingChoice').value,'performance');assert.equal(Number($('duty').value),72);assert.equal(Number($('hubDuty').value),80);assert.equal($('coolMode').value,'normal');")
    def test_zero_with_running_fallback(self):
        self.run_js("$('masterCoolingPreset').value='zero';g.fan_diagnostics={zero_control_absent:true};await masterCoolingApply();assert.equal($('gpuCoolingChoice').value,'zero');assert.equal($('radiatorCoolingChoice').value,'zero');assert.equal($('hubCoolingChoice').value,'zero');assert.equal($('gpuCurveZero').checked,false);")
    def test_zero_with_radiator_stop(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;$('masterStopTemp').value='29';await masterCoolingApply();assert.equal($('gpuCoolingChoice').value,'zero');assert.equal($('radiatorCoolingChoice').value,'zero');assert.equal(Number($('stopTemp').value),29);assert.equal($('hubCoolingChoice').value,'zero');")
    def test_failed_and_skipped_groups_not_relabelled(self):
        self.run_js("$('radiatorCoolingChoice').value='quiet';$('gpuCoolingChoice').value='quiet';$('hubCoolingChoice').value='quiet';failed='cooling';fanFound=false;await masterCoolingApply();for(const id of ['radiatorCoolingChoice','gpuCoolingChoice','hubCoolingChoice'])assert.equal($(id).value,'quiet');")
    def test_gpu_failure_restores_previous_draft(self):
        self.run_js("$('gpuCoolingMethod').value='custom';$('gpuFanPreset').value='quiet';$('gpuCurveZero').checked=true;gpuFanAction=async()=>({ok:false,holding:false});await masterCoolingApply();assert.equal($('gpuFanPreset').value,'quiet');assert.equal($('gpuCurveZero').checked,true);assert.match($('masterCoolingSummary').textContent,/1 failed/);")
    def test_saved_choices(self):
        saved={'radiatorCoolingChoice':'balanced','hubCoolingChoice':'zero_running','coolMode':'normal','hubDuty':'15'}
        self.assertEqual(PortableController.validate_control_preferences(saved),saved)
