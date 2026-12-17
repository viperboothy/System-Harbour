"""Read-only health advice and setup approval regression tests."""
import shutil, subprocess, unittest
from pathlib import Path
HTML=Path(__file__).with_name('interface.html').read_text()
@unittest.skipUnless(shutil.which('node'),'Node required')
class HealthAdviceTests(unittest.TestCase):
    def run_js(self, js):
        subprocess.run(['node','-e',"const assert=require('node:assert/strict');\n"+js],check=True)
    def test_advisory_limits_are_separate_and_honour_lower_driver_limits(self):
        js=HTML.split('function healthObservations(',1)[1].split('function renderHealth(',1)[0]
        self.run_js('function healthObservations('+js+r'''
const cap={gpu_monitoring:'available',gpu_cooling:'available',kraken:'absent'};
const h=(row,name)=>healthObservations(row,cap,'absent').find(x=>x.name===name);
const row={gpuCore:81,gpuHotspot:92,gpuMemory:101,driverLimits:{edge:{crit:105,emergency:115},junction:{crit:110,emergency:120},mem:{crit:105}}};
assert.equal(h(row,'GPU core').state,'attention');assert.match(h(row,'GPU core').limits,/critical 105°C/);assert.match(h(row,'GPU core').detail,/App warning 80°C \/ high 90°C/);
assert.match(h(row,'GPU hotspot').detail,/Early warning/);assert.match(h(row,'GPU memory').recommendation,/Stop demanding workloads/);
assert.equal(h({gpuCore:65,driverLimits:{edge:{crit:65}}},'GPU core').state,'attention');assert.equal(h({gpuCore:65},'GPU core').state,'observed');assert.equal(h({gpuCore:-1},'GPU core').state,'unknown');
''')
    def test_conflict_grouping_and_service_recommendations(self):
        js=HTML.split('function healthObservations(',1)[1].split('function renderHealth(',1)[0]
        self.run_js('function healthObservations('+js+'''
const cap={gpu_cooling:'available',gpu_monitoring:'absent',kraken:'absent'};
const rows=healthObservations({conflicts:['lact','lactd.service','other']},cap,'Disconnected',null,{state:'inactive',active:false,holding:false});
const conflict=rows.find(x=>x.name==='Competing GPU software');assert.equal(conflict.detail,'LACT, other');assert.equal(conflict.action,'authorisation');
assert.equal(rows.find(x=>x.name==='Background GPU cooling').state,'observed');assert.match(rows.find(x=>x.name==='Background GPU cooling').recommendation,/Optional/);
for(const [state,active,holding,expected] of [['failed',false,false,'attention'],['active',true,false,'unknown'],['active',true,true,'observed'],['unknown',false,false,'unknown']])assert.equal(healthObservations({},cap,'absent',null,{state,active,holding}).find(x=>x.name==='Background GPU cooling').state,expected);
assert(!healthObservations({},cap,'absent',null,{state:'unsupported'}).some(x=>x.name==='Background GPU cooling'));
''')
    def test_wizard_approval_draft_does_not_start_service_or_grant_privileges(self):
        js=HTML.split('const wizardApprovalPairs=',1)[1].split('function wizardSteps(',1)[0]
        self.run_js('const wizardApprovalPairs='+js+'''
const wizardVisited=new Set();const steps=[['','','authorisation']];const els={};const changes=[];const $=id=>els[id]??=( {checked:false,dispatchEvent(){changes.push(id)}} );const gpuButtons=()=>{},masterCoolingRefresh=()=>{};const selectedGPU=()=>({fan_control:{}});const detectedGPUFeatures={gpu_cooling:'available'};
$('wizardAuthGPUConfirm').checked=true;$('wizardAuthBackground').checked=true;$('wizardAuthAdmin').checked=true;
commitWizardApprovals(steps);assert.equal(changes.length,0);wizardVisited.add('authorisation');detectedGPUFeatures.gpu_cooling='absent';commitWizardApprovals(steps);assert.equal(changes.length,0);detectedGPUFeatures.gpu_cooling='available';commitWizardApprovals(steps);assert.deepEqual(changes,['gpuFanConfirm','gpuRememberAdmin','gpuSystemwideConfirm']);assert.equal($('gpuStopLact').checked,false);
''')
