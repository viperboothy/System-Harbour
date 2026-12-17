"""Range controls and numeric overview: run the actual JS with hardware action mocks."""
import unittest
import test_master_cooling as master

class CoolingLayoutTests(master.MasterCoolingTests):
    setup = "for(const id of ['masterGPUFloor','masterRadiatorFloor','masterCaseFloor'])$(id).type='range';masterCoolingRefresh();"
    def test_default_and_reset_sliders(self):
        self.run_js(self.setup+"assert.deepEqual(['masterGPUFloor','masterRadiatorFloor','masterCaseFloor'].map(id=>$(id).value),['30','50','65']);$('masterCoolingPreset').value='performance';masterCoolingRefresh();assert.deepEqual(['masterGPUFloor','masterRadiatorFloor','masterCaseFloor'].map(id=>$(id).value),['45','75','85']);assert.equal($('masterGPUFloorValue').textContent,'45%');assert.equal(calls.length,0);")
    def test_edit_retained_and_applied(self):
        self.run_js(self.setup+"$('masterGPUFloor').value='35';$('masterGPUFloor').masterFloorEdited=true;$('masterRadiatorFloor').value='55';$('masterRadiatorFloor').masterFloorEdited=true;masterCoolingRefresh();assert.equal($('masterGPUFloorValue').textContent,'35%');assert.equal(calls.length,0);await masterCoolingApply();assert.equal(calls[1][1].duty,55);assert.equal(calls.find(x=>x[0]==='curve')[1][0][1],35);")
    def test_maximum_and_switch_back(self):
        self.run_js(self.setup+"$('masterCaseFloor').value='88';$('masterCaseFloor').masterFloorEdited=true;$('masterCoolingPreset').value='full';masterCoolingRefresh();for(const id of ['masterGPUFloor','masterRadiatorFloor','masterCaseFloor']){assert.equal($(id).value,'100');assert($(id).disabled);}$('masterCoolingPreset').value='quiet';masterCoolingRefresh();assert.equal($('masterCaseFloor').value,'50');assert(!$('masterCaseFloor').disabled);")
    def test_hardware_change_resets_gpu_slider(self):
        self.run_js(self.setup+"$('masterGPUFloor').masterFloorEdited=true;$('masterGPUFloor').value='35';g={...g,pci:'different',fan_control:{...info,duty_min:40,suggested:[[40,40],[51,48],[62,65],[74,82],[85,100]]}};masterCoolingRefresh();assert.equal($('masterGPUFloor').value,'40');assert.equal($('masterGPUFloor').min,40);g=null;masterCoolingRefresh();assert($('masterGPUFloor').disabled);")
    def test_numeric_overview_missing_and_future(self):
        self.run_js("const now=Date.now()/1000;g.temperatures={edge:40,junction:50};masterCurvePreview.gpuTimestamp=now;masterCurvePreview.cpu={temperature:62.45,timestamp:now};masterCurvePreview.kraken={ok:true,timestamp:now,values:{liquid:31.2}};masterCoolingRefresh();assert.equal($('overviewGPUHotspot').textContent,'50°C');assert.equal($('overviewCPUTemperature').textContent,'62.5°C');assert.equal($('liquidReading').textContent,'31.2°C');masterCurvePreview.gpuTimestamp=now+60;masterCurvePreview.cpu.timestamp=now+60;masterCurvePreview.kraken.timestamp=now+60;masterCoolingRefresh();for(const id of ['overviewGPUHotspot','overviewCPUTemperature','liquidReading'])assert.equal($(id).textContent,'—');")
    def test_markup_is_range_and_overview_numbers(self):
        import re
        for id in ['masterGPUFloor','masterRadiatorFloor','masterCaseFloor']:
            self.assertRegex(master.HTML,rf'id="{id}" type="range"')
        side=master.HTML.split('class="dashboard-side"',1)[1].split('</main>',1)[0]
        for id in ['overviewGPUHotspot','overviewCPUTemperature','liquidReading']:
            self.assertIn(f'id="{id}"',side)
        self.assertNotIn('id="masterCPUReading"',master.HTML)
        self.assertNotIn('id="radiatorCPUReading"',master.HTML)

def load_tests(loader,tests,pattern):
    return unittest.TestSuite(CoolingLayoutTests(n) for n in CoolingLayoutTests.__dict__ if n.startswith('test_'))
