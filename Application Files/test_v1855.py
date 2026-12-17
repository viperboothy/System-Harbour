"""Dedicated Zero RPM preset, simulated master UI and existing hardware commands."""
import unittest
import test_master_cooling as master
import controller

class ZeroPresetTests(master.MasterCoolingTests):
    def test_zero_separate_from_quiet(self):
        self.run_js("const z=masterCoolingPlan('zero',info,{zeroSupported:true});assert.equal(z.zero,true);assert.equal(z.caseDuty,40);assert.equal(z.radiatorStop,true);for(const mode of ['quiet','balanced','performance','full'])assert.equal(masterCoolingPlan(mode,info,{zeroSupported:true,radiatorStop:true}).zero,false);assert.equal(masterCoolingPlan('quiet',info,{radiatorStop:true}).radiatorStop,false);")
    def test_linked_preset_and_radiator_curve(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;$('masterStopTemp').value='28';$('masterCaseFloor').value='45';const p=masterCoolingState().p;assert.deepEqual(p.radiatorPoints,[[0,0],[28,0],[29,40],[40,80],[45,100],[59,100]]);await masterCoolingApply();assert.deepEqual(calls[1][1],{mode:'stop',duty:40,stop:28,confirmed:true});assert.equal(calls[2][1].duty,45);assert.equal($('gpuCurveZero').checked,true);assert.match($('masterCoolingStatus').textContent,/physical restart is not verified/);")
    def test_radiator_stop_curve_matches_backend(self):
        self.assertEqual(controller.cooling_curve({'mode':'stop','duty':40,'stop':28,'confirmed':True}),[(0,0),(28,0),(29,40),(40,80),(45,100),(59,100)])
    def test_invalid_threshold_blocks_writes(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;$('masterStopTemp').value='33';await masterCoolingApply();assert.equal(calls.length,0);assert.match($('masterCurveError').textContent,/25–30/);")
    def test_stop_when_cool_is_not_failure(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;const original=action;action=async(name,settings)=>{const j=await original(name,settings);return name==='cooling'?{ok:true,telemetry:{liquid:27,pump:2100,fan:0}}:j;};await masterCoolingApply();assert(!calls.some(x=>x[0]==='cooling'&&x[1].mode==='full'));assert(calls.some(x=>x[0]==='curve_hold'));")
    def test_warm_stopped_fan_requests_full_recovery(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;const original=action;action=async(name,settings)=>{const j=await original(name,settings);return name==='cooling'?{ok:true,telemetry:{liquid:34,pump:2100,fan:0}}:j;};await masterCoolingApply();assert(calls.some(x=>x[0]==='cooling'&&x[1].mode==='full'));assert(!calls.some(x=>x[0]==='curve_hold'));")
    def test_stop_requires_running_radiator_preflight(self):
        self.run_js("$('masterCoolingPreset').value='zero';$('masterRadiatorStop').checked=true;telemetry.fan=0;await masterCoolingApply();assert(!calls.some(x=>x[0]==='cooling'));assert(!calls.some(x=>x[0]==='curve_hold'));")
    def test_unsupported_gpu_and_hub_minimum(self):
        self.run_js("$('masterCoolingPreset').value='zero';g.fan_diagnostics={zero_control_absent:true};$('masterCaseFloor').value='0';await masterCoolingApply();assert.equal(calls.length,0);$('masterCaseFloor').value='40';await masterCoolingApply();assert.equal($('gpuCurveZero').checked,false);assert.equal(calls.find(x=>x[0]==='hub_fan_speed')[1].duty,40);")

def load_tests(loader,tests,pattern):
    return unittest.TestSuite(ZeroPresetTests(n) for n in ZeroPresetTests.__dict__ if n.startswith('test_'))
