"""Execute the actual system-wide cooling profile logic with mocked existing hardware actions."""
import shutil
import subprocess
import unittest
from pathlib import Path

HTML=Path(__file__).with_name('interface.html').read_text()
VALID=HTML[HTML.index('function gpuCurveValid('):HTML.index('function syncCoolingMethod(')]
MASTER=HTML[HTML.index('function masterCoolingPlan('):HTML.index("$('masterCoolingProgress').addEventListener")]
HARNESS=r'''
const assert=require('node:assert/strict');
const nodes={};
function $(id){return nodes[id]??=( {value:'',checked:false,disabled:false,open:false,textContent:'',dispatchEvent(){},showModal(){this.open=true;}} );}
const info={suggested:[[40,30],[51,48],[62,65],[74,82],[85,100]],points:[[40,30],[51,48],[62,65],[74,82],[85,100]],duty_min:15,temp_min:25,temp_max:100};
let g={pci:'0000:03:00.0',name:'AMD GPU',fan_control:info,fan_diagnostics:{zero_rpm_editable:true}};
let krakenFound=true,krakenReady=true,fanFound=true,hubReady=true,busy=false,gpuControlBusy=false,staticPolling=false,systemwideBusy=false,systemwideActive=false,staticActive=false,activeMode='custom';
function selectedGPU(){return g;}
const hardware={selected:{}},document={hidden:false};
let coolingReviewActive=false,centreWorking=false,testStop=null,gameProfileBusy=false,extraCoolingBusy=false;
async function confirmHardwareTest(){return true;}
let calls=[],failed='',telemetry={fan:900,pump:2100,liquid:32};
async function action(name,settings){calls.push([name,settings]);return {ok:name!==failed,telemetry};}
function gpuCurveValues(){return info.points;}
function renderGPUCurve(points){calls.push(['curve',points]);}
function gpuButtons(){}
async function gpuFanAction(op){calls.push([op]);return {ok:true,holding:true};}
$('masterCoolingPreset').value='balanced';
for(const id of ['masterGPU','masterRadiator','masterCase','masterCoolingConfirm','gpuRememberAdmin'])$(id).checked=true;
'''
@unittest.skipUnless(shutil.which('node'),'Node required for JavaScript tests')
class MasterCoolingTests(unittest.TestCase):
    def run_js(self,code):
        p=subprocess.run(['node','-e',HARNESS+VALID+MASTER+'\n(async()=>{'+code+'})().catch(e=>{console.error(e);process.exit(1)});'],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
    def test_presets_distinct_and_safe(self):
        self.run_js("const p=['quiet','balanced','performance','full'].map(x=>masterCoolingPlan(x,info));assert.deepEqual(p.map(x=>x.radiator),[40,50,75,100]);assert.deepEqual(p.map(x=>x.caseDuty),[50,65,85,100]);assert.equal(new Set(p.map(x=>JSON.stringify(x.points))).size,4);assert(p.every(x=>gpuCurveValid(info,x.points)));assert.equal(masterCoolingPlan('balanced',null).points,null);assert.throws(()=>masterCoolingPlan('bad',info));")
    def test_all_three_groups(self):
        self.run_js("await masterCoolingApply();assert.deepEqual(calls.map(x=>x[0]),['kraken_status','cooling','hub_fan_speed','hub_fan_status','curve','curve_hold']);assert.equal(calls[1][1].duty,50);assert.deepEqual(calls[2][1],{channel:'sync',duty:65,confirmed:true});assert.equal($('gpuCurveZero').checked,false);assert.match($('masterCoolingStatus').textContent,/3 selected device group/);")
    def test_missing_devices_skipped(self):
        self.run_js("fanFound=false;krakenReady=false;await masterCoolingApply();assert.deepEqual(calls.map(x=>x[0]),['curve','curve_hold']);assert.match($('masterCoolingStatus').textContent,/Case fans: unavailable/);assert.match($('masterCoolingStatus').textContent,/Radiator: unavailable/);")
    def test_failed_radiator_skips_gpu(self):
        self.run_js("failed='cooling';await masterCoolingApply();assert(!calls.some(x=>x[0]==='curve_hold'));assert.match($('masterCoolingStatus').textContent,/Radiator: FAILED/);")
    def test_missing_rpm_requests_full(self):
        self.run_js("telemetry.fan=0;await masterCoolingApply();assert(calls.some(x=>x[0]==='cooling'&&x[1].mode==='full'));assert(!calls.some(x=>x[0]==='curve_hold'));")
    def test_bad_pump_no_radiator_write(self):
        self.run_js("telemetry.pump=0;await masterCoolingApply();assert(!calls.some(x=>x[0]==='cooling'));assert(!calls.some(x=>x[0]==='curve_hold'));")
    def test_confirmation_and_conflict_block(self):
        self.run_js("$('masterCoolingConfirm').checked=false;await masterCoolingApply();assert.equal(calls.length,0);$('masterCoolingConfirm').checked=true;systemwideActive=true;await masterCoolingApply();assert.equal(calls.length,0);")
    def test_unselected_device_never_written(self):
        self.run_js("$('masterGPU').checked=false;$('masterRadiator').checked=false;await masterCoolingApply();assert.deepEqual(calls.map(x=>x[0]),['hub_fan_speed','hub_fan_status']);")
