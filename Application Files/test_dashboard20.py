"""The launch dashboard is a client of existing observations and user preferences."""
from pathlib import Path
import shutil
import subprocess
import unittest

HTML = Path(__file__).with_name('interface.html').read_text()
JS = HTML.split('/* Begin overview */')[-1].split('/* End overview */')[0]
PURE = JS.split('const homeWidgetKeys=')[0]


def check_js(code, source=PURE):
    subprocess.run(['node'], input='const assert=require("node:assert/strict");\n'+source+code,
                   text=True, check=True, timeout=10)


class Dashboard(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_profile_updates_require_matching_library_and_monotonic_revisions(self):
        helper=HTML[HTML.index('function usableProfileFrame('):HTML.index('async function pollExtras(')]
        check_js("""
const delta={library_revision:'3.10',profile_revision:3,switch_revision:6,display_revision:4};
const current={...delta,profiles:{Default:{}}};
assert(usableProfileFrame({},current));
assert(usableProfileFrame(current,delta));
assert(usableProfileFrame(current,{...current,library_revision:'4.10',profile_revision:4}));
assert(usableProfileFrame(current,{...current,library_revision:'3.11'}));
for(const bad of [null,{},delta])assert.equal(usableProfileFrame({},bad),false);
for(const stale of [{...delta,library_revision:'3.11'},{...current,library_revision:'3.9'},
  {...current,profile_revision:2},{...current,switch_revision:5},{...current,display_revision:3},
  {...current,library_revision:null},{...delta,switch_revision:undefined}])
 assert.equal(usableProfileFrame(current,stale),false);
""",helper)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_late_response_different_identity_and_recording_boundaries(self):
        checks=HTML[HTML.index('function selectedCoolingReading('):HTML.index('function showLive(')]
        history=HTML[HTML.index('const monitoringHistory=[]'):HTML.index('function monitorWindow(')]
        freshness=HTML[HTML.index('function freshCoolingReading('):].splitlines()[0]
        check_js("""
let liveEpoch=0,cleared=0,sessionRecording=true,finished=0,fanLast={};
const healthTrends={window:[1]},clearLive=()=>cleared++,finishSession=()=>{finished++;sessionRecording=false};
const role='nzxt-kraken',selection={sensor_generation:2,selected:{[role]:'Chosen'}};
const row={ok:true,device:'Chosen',timestamp:Date.now()/1000,values:{pump:0}};
const frame={readings:{[role]:row},sensor_generation:2};
assert.equal(selectedCoolingReading(frame,role,selection).values.pump,0);
for(const bad of [{device:'Other'},{ok:false},{timestamp:row.timestamp-14},{timestamp:row.timestamp+5}]){
 const sample=selectedCoolingReading({...frame,readings:{[role]:{...row,...bad}}},role,selection);
 assert.equal(sample.ok,false);assert.deepEqual(sample.values,{});
}
const next={...selection,sensor_generation:4};
assert.equal(selectedCoolingReading(frame,role,next).ok,false);
monitoringHistory.push({cpu:65,liquid:25,pump:700,rad:350,gpuCore:65,rpm:1000,vramPercent:56});
checkSensorSelection(selection,selection);assert.equal(liveEpoch,0);
checkSensorSelection(selection,next);
assert.equal(cleared,1);assert.equal(finished,1);assert.equal(fanLast,null);
assert.equal(healthTrends.window.length,0);
const sample=monitoringHistory[0];assert.equal(sample.cpu,65);assert.equal(sample.gpuCore,65);
assert.equal(sample.liquid,null);assert.equal(sample.rad,null);assert.equal(sample.pump,null);
checkMonitorGPU({pci:'slot',driver:'first'});assert.equal(sample.gpuCore,65);
checkMonitorGPU({pci:'slot',driver:'second'});assert.equal(sample.gpuCore,null);
assert.equal(sample.rpm,null);assert.equal(sample.vramPercent,null);assert.equal(sample.cpu,65);
""",freshness+'\n'+checks+history)

    def test_workspace_cannot_send_hardware_commands(self):
        for word in ('api(', 'action(', 'fetch(', '.apply(', 'setInterval(', 'setTimeout(', 'innerHTML'):
            self.assertNotIn(word,JS)
        self.assertIn("saveWorkspace('dashboard',next)",JS)
        self.assertIn("$('homeOverview').hidden=page!=='dashboard'",HTML)
        self.assertIn('monitoringHistory.length>3602',HTML)
        self.assertIn("Math.min(5000,viewRefresh())",HTML)
        self.assertIn("Number($('liveInterval').value)||1000",HTML)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_recent_history_sample_label(self):
        check_js("""
assert.equal(homeSampleLabel(null),'No samples');
assert.equal(homeSampleLabel({count:1}),'1 sample');
assert.equal(homeSampleLabel({count:12}),'12 samples');
""")

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_no_interpolation_across_gaps_or_averaging_missing_values(self):
        check_js("""
const rows=[{t:8,cpu:111},{t:10,cpu:0},{t:15,cpu:null},{t:16,cpu:40},{t:17,cpu:50},
 {t:29,cpu:80},{t:31,cpu:Infinity},{t:35,cpu:50},{t:80,cpu:155}];
const data=homeSamples(rows,'cpu',70,1,'°C');
assert.equal(data.paths.length,4);
assert.equal(data.count,5);assert.equal(data.min,0);
assert.equal(data.max,80);assert.equal(data.avg,44);
assert.equal(homeSamples(rows,'liquid',80,60,'°C'),null);
assert.equal(usedPercent(0,0),null);assert.equal(usedPercent(null,200),null);
assert.equal(usedPercent(0,100),0);assert.equal(usedPercent(2,1),null);
assert.equal(usedPercent(1,4),25);
""")

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_hour_memory_and_extrema(self):
        check_js("""
const rows=Array.from({length:3601},(_,t)=>({t,v:t===1400?100:0}));
const full=homeSamples(rows,'v',3600,60,'%');
assert.equal(full.max,100);assert.equal(full.count,3601);
assert.ok(full.paths[0].includes(',6 '));assert.ok(full.paths[0].length<8000);
assert.equal(homeSamples(rows,'v',3600,15,'%').max,0);
""")

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_unknown_controller_and_unverified_factory(self):
        check_js("""
const ctx={card:{fan_diagnostics:{pwm_enable:2}},fresh:true};
assert.match(homeCoolingEvidence(ctx),/factory settings unverified/);
assert.match(homeCoolingEvidence({...ctx,fresh:false}),/unknown/);
assert.match(homeCoolingEvidence({...ctx,active:true}),/unconfirmed/);
assert.match(homeCoolingEvidence({...ctx,active:true,foregroundMatch:true}),/supervised/);
assert.match(homeCoolingEvidence({...ctx,service:true,backgroundMatch:true,active:true}),/unconfirmed/);
ctx.card.recovery={acknowledged:true};
assert.match(homeCoolingEvidence(ctx),/unknown/);
assert.match(homeCoolingEvidence({...ctx,warning:true}),/review/);
assert.match(homeCoolingEvidence({...ctx,demo:true}),/Demo/);
""")

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_keyboard_and_pointer_move_are_bounded(self):
        check_js("""
const a=['history','readings','controls','devices'];
assert.deepEqual(homeReorder(a,'history',3),['readings','controls','devices','history']);
for(const i of [-1,4,2.1,'1',NaN])assert.deepEqual(homeReorder(a,'controls',i),a);
assert.deepEqual(homeReorder(a,'unknown',1),a);assert.equal(a[0],'history');
""")
