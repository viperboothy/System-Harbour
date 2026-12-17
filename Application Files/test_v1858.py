"""Radiator stop threshold range and preview tests (no hardware writes)."""
import unittest
import controller
import test_master_cooling as master

class StopSliderTests(master.MasterCoolingTests):
    def test_markup(self):
        for id in ('masterStopTemp','stopTemp'):
            self.assertRegex(master.HTML,rf'id="{id}" type="range" min="25" max="30" step="1" value="28"')
        self.assertIn('id="masterStopTempValue"',master.HTML)
    def test_preview_and_apply_at_limits(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;for(const t of [25,30]){$('masterStopTemp').value=String(t);masterCoolingRefresh();assert.equal($('masterStopTempValue').textContent,t+'°C');assert.deepEqual(masterCoolingState().p.radiatorPoints.slice(0,3),[[0,0],[t,0],[t+1,40]]);assert.equal(calls.length,0);}await masterCoolingApply();assert.equal(calls.find(x=>x[0]==='cooling')[1].stop,30);")
    def test_ui_rejects_outside_range(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;for(const t of [24,31,25.5]){$('masterStopTemp').value=String(t);await masterCoolingApply();assert.equal(calls.length,0);assert.match($('masterCurveError').textContent,/25–30/);}")
    def test_disabled_when_not_available(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;masterCoolingRefresh();assert(!$('masterStopTemp').disabled);krakenReady=false;masterCoolingRefresh();assert($('masterStopTemp').disabled);krakenReady=true;$('masterRadiator').checked=false;masterCoolingRefresh();assert($('masterStopTemp').disabled);")
    def test_backend_bounds_and_safety(self):
        for t in range(25,31):
            self.assertEqual(controller.cooling_curve(dict(mode='stop',duty=40,stop=t,confirmed=True)),[(0,0),(t,0),(t+1,40),(40,80),(45,100),(59,100)])
        for t in (20,24,31,32,25.5,True,'28'):
            with self.assertRaises(ValueError):
                controller.cooling_curve(dict(mode='stop',duty=40,stop=t,confirmed=True))

def load_tests(loader,tests,pattern):
    return unittest.TestSuite(StopSliderTests(n) for n in StopSliderTests.__dict__ if n.startswith('test_'))
