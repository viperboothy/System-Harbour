"""Exercise the actual setup event handlers with local controls, no browser or hardware."""
import json
import re
import shutil
import unittest

from test_dashboard20 import HTML,check_js
from test_v1859 import LayoutParser

parser=LayoutParser()
parser.feed(HTML)
PAGES=re.findall(r'data-wizard-page="([a-z]+)"',HTML)
SOURCE=HTML[HTML.index('const setupPages='):HTML.index('function maybeWelcome(')]
READINGS=HTML[HTML.index('function quickReadings('):HTML.index('function quickPeaks(')]
MOCK=r"""
const calls=[],messages=[],controls={},timers=new Map();
let active=null,offline=false,denied=false,badBackup=false,reply=true;
let fail=null,attempt=0,reading=null,cancelling=false,discovery=null;
let methods='Driver methods unavailable',verified=false;
const crypto={getRandomValues(bytes){return bytes.fill(++attempt)}};
let state={platform:{system:'steamos',version:'test',architecture:'x86_64',python:'3.14',managed_setup:true},
 dependencies:{liquidctl:'Not available',smartctl:'Not installed (optional storage health)'},can_prepare:true,can_remove:false,
 job:{active:false,percent:0,phase:'idle'},driver:{managed:false,selection:'test'}};
const fields=new Set(ids);
const $=id=>{
 assert.ok(fields.has(id),'Unknown control '+id);
 return controls[id]??={id,value:'',checked:false,disabled:false,hidden:false,open:false,textContent:'',
  labels:[{textContent:id}],selectedOptions:[{textContent:'Review'}],
  setAttribute(k,v){this[k]=v},querySelectorAll(k){assert.equal(k,'[data-wizard-page]');return panels},
  replaceChildren(...children){this.nodes=children},showModal(){this.open=true},
  close(){this.open=false;this.onclose?.()},addEventListener(k,f){this['on'+k]=f},
  focus(){active=this},onchange(){},oninput(){},dispatchEvent(){}};
};
const settingsWindow=$('settingsWindow'),document={createElement(){return {setAttribute(k,v){this[k]=v}}}};
const panels=pages.map(wizardPage=>({dataset:{wizardPage}}));
const shown=()=>panels.filter(p=>!p.hidden).map(p=>p.dataset.wizardPage);
const flush=()=>new Promise(r=>setImmediate(r));
const setTimeout=(fn,delay)=>{assert.equal(delay,1500);timers.set(fn,delay);return fn;};
const clearTimeout=id=>timers.delete(id);
let demo=false,gameProfileBusy=false,appUpdateBusy=false,busy=false,profilePatchPending=0;
let controlPrefs={},controlPrefsReady=true,controlPrefsWriting=false,controlPrefsLast='',gameProfilesLoaded=true;
let gameState={profile_revision:2,profiles:{Default:{effect:'fixed',color:'aabbcc',brightness:36,off:false,
 cooling:{preset:'quiet',radiatorStop:false},display:{device:'old',brightness:27,kind:'image'},
 individualLighting:{key:'custom'}}},games:{'1':'Default'},enabled:false};
const hardware={capabilities:{kraken:'absent',fan:'absent',rgb:'absent'},devices:[],setup_pending:true};
const external={capability:'absent'},detectedGPUFeatures={gpu_cooling:'absent'};
const lastHostFrame=null,recentReport=()=>false;
let permanentServiceState='inactive',telemetryTransportFailed=false,liveEnabled=true,diagDeps,diagModule,updatePrefs;
const message=v=>messages.push(v),confirm=()=>reply,updateRestartBusy=()=>false,latestMonitoring=()=>reading;
const selectedGPU=()=>null,nativeLightingEffect=id=>$(id).value;
const captureControlPrefs=()=>({setupCompleted:$('setupCompleted').checked});
async function saveControlPrefs(){
 calls.push('controls');
 if(fail==='controls')return;
 controlPrefs=captureControlPrefs();controlPrefsLast=JSON.stringify(controlPrefs);
}
const setTextIfChanged=(id,text)=>$(id).textContent=text,controlValue=(id,v)=>$(id).value=v;
const noop=()=>{},masterCoolingRefresh=noop,refreshCoolingHeadings=noop,refreshProfileSummary=noop,
 gpuButtons=noop,renderGameProfiles=noop,renderDesktop=noop,clearAppOffer=noop;
const action=async name=>{
 assert.equal(name,'scan');calls.push(name);
 if(discovery)Object.assign(hardware,discovery);
 return {ok:!denied};
};
const original=structuredClone(gameState);
let blocked=null;
async function api(path,d){
 const operation=d?.operation||d?.action||path;
 calls.push(operation);
 if(blocked?.op===operation)await blocked.wait;
 if(operation===fail)throw Error('Simulated refusal of '+operation);
 if(offline&&['/api/desktop','/api/updates'].includes(path))throw Error('No preference access');
 if(path==='/api/desktop')return {login:false,tray:true,start_hidden:false,...d};
 if(path==='/api/updates')return {automatic:false,channel:'stable',...d};
 if(path==='/api/action'){assert.equal(d.action,'startup_preferences');return {ok:true}}
 if(path==='/api/profiles'){
  assert.equal(operation,'save');assert.ok(!d.capture_display);
  return {state:{...d.state,profile_revision:d.state.profile_revision+1}};
 }
 assert.equal(path,'/api/reliability');
 switch(operation){
 case 'setup_state':return structuredClone(state);
 case 'dependency_check':
  if(denied)throw Error('Access denied');
  return {dependencies:{...state.dependencies,'USB driver environment':methods},smbus_verified:verified};
 case 'setup_backup':assert.equal(d.confirmed,true);return {saved:!badBackup};
 case 'prepare_driver':
  assert.ok(d.factory_verified&&d.confirmed);state.job={active:true,phase:'starting',attempt:d.attempt};return structuredClone(state);
 case 'cancel_driver':
  assert.ok(d.attempt&&d.attempt===state.job.attempt);
  state.job={attempt:d.attempt,active:cancelling,phase:cancelling?'cancelling':'cancelled',
    message:cancelling?'Cancelling at the next step.':'Cancelled.'};return structuredClone(state);
 default:throw Error('Unknown operation '+operation);
 }
}
function delay(op){let resume;blocked={op,wait:new Promise(r=>resume=r)};return ()=>{blocked=null;resume()}}
$('syncEffect').value='fixed';$('syncBrightness').value='44';$('syncColor').value='#abcdef';
$('brightness').value='20';$('masterCoolingPreset').value='balanced';
function forward(key){
 while(setupPages[wizardStep][0]!==key){
  assert.equal($('wizardNext').disabled,false);assert.ok(wizardStep<10);
  $('wizardNext').onclick();
 }
}
function back(key){
 while(setupPages[wizardStep][0]!==key){
  assert.equal($('wizardBack').disabled,false);assert.ok(wizardStep>0);
  $('wizardBack').onclick();assert.equal(active,$('wizardTitle'));
 }
}
function escape(){
 const dialog=$('setupWizard'),event=new Event('cancel',{cancelable:true});
 dialog.oncancel(event);
 if(!event.defaultPrevented)dialog.close();
}
function begin(){
 $('wizardDriverSafe').checked=true;$('wizardDriverSafe').onchange();
 assert.equal($('wizardDriverStart').disabled,false);$('wizardDriverStart').onclick();
}
"""


@unittest.skipUnless(shutil.which('node'),'Node required')
class Wizard(unittest.TestCase):
    def run_wizard(self,body):
        controls='const ids='+json.dumps(list(parser.nodes))+',pages='+json.dumps(PAGES)+';\n'
        # Node can exit with an unresolved promise when all timers are synthetic.
        check_js('\nprocess.exitCode=1;\n(async()=>{\n'+body+'\n})().then(()=>{process.exitCode=0},console.error);',
                 controls+MOCK+READINGS+SOURCE)

    def test_pages_and_offline_completion_with_no_hardware(self):
        self.run_wizard("""
offline=true;openWizard();await flush();
const order=['welcome','compatibility','hardware','dependencies','driver','authorisation',
 'sensors','appearance','profiles','launch','summary'];
for(const [i,k] of order.entries()){
 forward(k);assert.deepEqual(shown(),[k]);
 assert.equal($('wizardSteps').nodes[i]['aria-current'],'step');
 assert.equal($('wizardProgress').value,i+1);assert.equal(active,$('wizardTitle'));
}
assert.ok($('wizardLogin').disabled&&$('wizardChannel').disabled);
assert.match($('wizardReadings').textContent,/Waiting/);
$('wizardBack').onclick();assert.deepEqual(shown(),['launch']);forward('summary');
$('wizardNext').onclick();await flush();
assert.deepEqual(calls,['/api/desktop','preferences','setup_state','setup_backup','controls']);
assert.equal($('setupWizard').open,false);assert.equal($('setupCompleted').checked,true);
assert.deepEqual(gameState,original);
""")

    def test_late_dialog_close_does_not_cancel_a_reopened_wizard(self):
        self.run_wizard("""
openWizard();await flush();
const wizard=$('setupWizard');
wizard.open=false; // Native dialog queues its close event.
openWizard();const opened=wizardGeneration;
wizard.onclose();await flush();
assert.equal(wizardGeneration,opened);
forward('summary');assert.ok(wizardLaunch);
assert.equal($('wizardNext').disabled,false);
$('wizardNext').onclick();await flush();
assert.equal(wizard.open,false);
assert.equal($('setupCompleted').checked,true);
""")

    def test_profile_and_startup_require_review_and_snapshot(self):
        self.run_wizard("""
hardware.capabilities={kraken:'available',rgb:'available',fan:'available'};
openWizard();await flush();forward('appearance');
assert.deepEqual(shown(),['appearance','cooling','rgb','lcd']);
$('wizardLightBrightness').value='0';$('wizardSaveDefault').checked=true;
$('wizardInitialize').checked=true;$('wizardUpdateCheck').checked=true;forward('summary');
reply=false;$('wizardNext').onclick();await flush();assert.equal(calls.length,3);
reply=true;badBackup=true;$('wizardNext').onclick();await flush();
assert.equal(calls.at(-1),'setup_backup');assert.equal($('setupWizard').open,true);assert.deepEqual(gameState,original);
badBackup=false;$('wizardNext').onclick();await flush();
assert.deepEqual(calls.slice(-5),['setup_backup','save_preferences','startup_preferences','save','controls']);
const p=gameState.profiles.Default;
assert.ok(p.off);assert.equal(p.brightness,0);assert.deepEqual(p.display,original.profiles.Default.display);
assert.deepEqual(p.individualLighting,original.profiles.Default.individualLighting);
assert.equal(p.presentation,undefined);assert.deepEqual(gameState.games,original.games);
""")

    def test_new_profile_is_unassigned_approvals_stay_off_and_stale_saves_fail(self):
        self.run_wizard("""
openWizard();await flush();forward('profiles');$('wizardCreate').checked=true;$('wizardCreate').onchange();
$('wizardNewName').value='default';forward('summary');$('wizardNext').onclick();
assert.match($('wizardStatus').textContent,/distinct/);
$('wizardNewName').value='My profile';gameState.profile_revision++;$('wizardNext').onclick();
assert.match($('wizardStatus').textContent,/changed/);
$('wizardLater').onclick();assert.equal(calls.length,3);openWizard();await flush();
forward('profiles');$('wizardCreate').checked=true;$('wizardCreate').onchange();
$('wizardNewName').value='My profile';forward('summary');$('wizardNext').onclick();await flush();
const p=gameState.profiles['My profile'];
assert.equal(p.lightingEnabled,false);assert.equal(p.brightnessEnabled,false);assert.equal(p.displayEnabled,false);
assert.equal(p.cooling.gpu||p.cooling.radiator||p.cooling.caseFans,false);
assert.deepEqual(gameState.games,original.games);assert.deepEqual(gameState.profiles.Default,original.profiles.Default);
""")

    def test_denied_discovery_and_cancel(self):
        self.run_wizard("""
denied=true;hardware.binary='fixture';openWizard();await flush();
forward('hardware');await $('wizardScan').onclick();
assert.match($('wizardScanStatus').textContent,/unavailable/);
forward('dependencies');await $('wizardModules').onclick();assert.match($('wizardModuleResult').textContent,/denied/);
$('wizardLater').onclick();assert.equal($('setupWizard').open,false);
assert.deepEqual(calls.slice(3),['scan','dependency_check']);assert.deepEqual(gameState,original);
""")

    def test_close_during_prepare_or_poll_cancels_owned_job(self):
        self.run_wizard("""
for(const phase of ['prepare_driver','setup_state']){
 openWizard();await flush();forward('driver');let resume;
 if(phase==='prepare_driver'){resume=delay(phase);begin();}
 else{begin();await flush();resume=delay(phase);setupRequest();}
 assert.equal(setupBusy,true);$('wizardLater').onclick();resume();await flush();
 assert.equal(calls.at(-1),'cancel_driver');assert.equal(state.job.active,false);
 assert.equal(timers.size,0);assert.equal($('setupWizard').open,false);
}
""")

    def test_cancel_must_not_stop_another_job(self):
        self.run_wizard("""
state.job={active:true,attempt:'existing',phase:'download'};
openWizard();await flush();forward('driver');$('wizardLater').onclick();await flush();
assert.ok(!calls.includes('cancel_driver'));assert.ok(state.job.active);
""")

    def test_queued_close_distinguishes_old_and_new_preparations(self):
        self.run_wizard("""
const wizard=$('setupWizard');
for(const startBeforeClose of [false,true]){
 openWizard();await flush();forward('driver');
 if(startBeforeClose){begin();await flush();}
 wizard.open=false; // Native close event has not yet arrived.
 openWizard();await flush();forward('driver');
 if(!startBeforeClose){begin();await flush();}
 const before=calls.length;
 wizard.onclose();await flush();
 assert.equal(state.job.active,!startBeforeClose,'Delayed close cancelled the wrong attempt');
 assert.deepEqual(calls.slice(before),startBeforeClose?['cancel_driver']:[]);
 assert(wizard.open);escape();await flush();
 assert(!state.job.active);assert.equal(timers.size,0);
}
assert.equal(calls.filter(x=>x==='cancel_driver').length,2);
assert(!calls.includes('select_driver'));
""")

    def test_dependency_check_stays_busy_after_back_and_rejects_stale_results(self):
        self.run_wizard("""
hardware.binary='fixture';state.dependencies.liquidctl='Detected';
openWizard();await flush();forward('dependencies');
const check=$('wizardModules'),out=$('wizardModuleResult');
const resume=delay('dependency_check'),pending=check.onclick();
back('hardware');forward('dependencies');
assert(check.disabled,'Back and Next exposed a duplicate dependency check');
escape();assert(!$('setupWizard').open);
openWizard();await flush();forward('dependencies');
assert(!check.disabled);assert.doesNotMatch(out.textContent,/Checking/);
resume();denied=true;await pending;
assert.doesNotMatch(out.textContent,/denied/);
await check.onclick();assert.match(out.textContent,/denied/);
denied=false;methods='Driver methods verified';verified=true;
await check.onclick();assert.match(out.textContent,/verified/);
back('hardware');discovery={binary:null};await $('wizardScan').onclick();forward('dependencies');
assert(check.disabled);assert.doesNotMatch(out.textContent,/verified/);
assert.match($('wizardDependencies').textContent,/liquidctl · Not available/);
assert.match($('wizardDependencies').textContent,/smartctl · Not installed/);
assert.equal(diagDeps.liquidctl,'Not available');
assert.equal(calls.filter(x=>x==='dependency_check').length,3);
escape();assert.deepEqual(gameState,original);
""")

    def test_cancel_and_reopen_clears_pending_dependency_message(self):
        self.run_wizard("""
hardware.binary='fixture';
openWizard();await flush();forward('dependencies');
const resume=delay('dependency_check'),pending=$('wizardModules').onclick();
$('wizardLater').onclick();resume();await pending;
hardware.binary=null;openWizard();await flush();forward('dependencies');
assert($('wizardModules').disabled);
assert.doesNotMatch($('wizardModuleResult').textContent,/Checking/);
escape();assert(hardware.setup_pending);assert.deepEqual(gameState,original);
""")

    def test_failed_preparation_refresh_and_independent_retry(self):
        self.run_wizard("""
openWizard();await flush();forward('driver');
reply=false;begin();assert(!calls.includes('prepare_driver'));
reply=true;fail='prepare_driver';begin();await flush();
assert.match($('wizardDriverResult').textContent,/could not be confirmed/);
assert($('wizardDriverStart').disabled);assert.equal(timers.size,0);
const first=setupDriverOwner.attempt;
forward('summary');assert($('wizardNext').disabled);
assert.match($('wizardSummary').textContent,/refresh driver status/i);
back('driver');fail=null;$('wizardDriverRefresh').onclick();await flush();
assert.equal(setupDriverOwner,null);
assert(!$('wizardDriverSafe').checked&&$('wizardDriverStart').disabled,
 'A failed preparation must not reuse its factory-cooling confirmation');
begin();await flush();assert.notEqual(state.job.attempt,first);
assert.equal(timers.size,1);
state.job={...state.job,active:false,phase:'failed',message:'Offline. Active driver kept.'};
await timers.keys().next().value();
assert.match($('wizardDriverStatus').textContent,/Offline/);
assert.equal(timers.size,0);assert.equal(state.driver.selection,'test');
begin();await flush();assert(state.job.active);
$('wizardDriverCancel').onclick();await flush();
assert.equal(state.job.phase,'cancelled');assert.equal(timers.size,0);
assert(!calls.includes('select_driver'));assert.deepEqual(gameState,original);
forward('summary');assert(!$('wizardNext').disabled);escape();assert(hardware.setup_pending);
""")

    def test_escape_during_cancel_waits_for_terminal_state_without_resending(self):
        self.run_wizard("""
openWizard();await flush();forward('driver');begin();await flush();
cancelling=true;
const resume=delay('cancel_driver');
$('wizardDriverCancel').onclick();
const disabled=$('wizardDriverCancel').disabled;
escape();resume();await flush();
assert.equal(calls.filter(x=>x==='cancel_driver').length,1,'Escape repeated pending cancellation');
assert(disabled);assert.equal(state.job.phase,'cancelling');assert.equal(timers.size,1);
openWizard();await flush();forward('driver');
assert($('wizardDriverCancel').disabled&&$('wizardDriverStart').disabled);
forward('summary');assert($('wizardNext').disabled);
state.job={...state.job,phase:'cancelled',active:false};
await timers.keys().next().value();
assert(!setupDriverOwner);assert.equal(timers.size,0);assert(!$('wizardNext').disabled);
escape();assert(hardware.setup_pending);assert(!calls.includes('select_driver'));
""")

    def test_denial_or_rescan_invalidates_previous_module_evidence(self):
        self.run_wizard("""
hardware.binary='driver-a';openWizard();await flush();forward('dependencies');
const check=$('wizardModules'),out=$('wizardModuleResult');
state.dependencies.liquidctl='Detected';methods='Driver methods verified';verified=true;
await check.onclick();assert.equal(diagModule,true);
assert.match($('wizardDependencies').textContent,/liquidctl · Detected/);
denied=true;await check.onclick();assert.match(out.textContent,/denied/);
assert.equal(diagModule,null,'Denied recheck kept an earlier success');
denied=false;await check.onclick();assert.equal(diagModule,true);
const resume=delay('dependency_check'),pending=check.onclick();
back('hardware');discovery={binary:'driver-b'};await $('wizardScan').onclick();
forward('dependencies');assert(!check.disabled);
assert.doesNotMatch($('wizardDependencies').textContent,/liquidctl · Detected/);
resume();await pending;
assert.doesNotMatch(out.textContent,/verified/);assert.equal(diagModule,null);
verified=false;methods='Missing module';await check.onclick();
assert.match(out.textContent,/Missing module/);assert.equal(diagModule,false);
assert.match($('wizardDependencies').textContent,/liquidctl · Detected/);
escape();assert(!calls.includes('prepare_driver'));
""")

    def test_offline_missing_devices_and_denied_access_still_allow_local_finish(self):
        self.run_wizard("""
offline=true;fail='setup_state';
openWizard();await flush();forward('compatibility');
assert.match($('wizardPlatform').textContent,/unavailable/);
fail=null;await $('wizardRecheck').onclick();
assert.match($('wizardPlatform').textContent,/SteamOS/);
assert.doesNotMatch($('wizardDriverResult').textContent,/could not be confirmed/);
forward('hardware');denied=true;
hardware.devices=[{usable:false}];external.inventory={ram_diagnostics:{access:false}};
await $('wizardScan').onclick();assert.match($('wizardScanStatus').textContent,/unavailable/);
forward('dependencies');assert($('wizardModules').disabled);
assert.match($('wizardDependencies').textContent,/liquidctl · Not available/);
forward('authorisation');
assert.match($('wizardPermissionState').textContent,/0 of 1.*RAM access · unavailable/);
for(const [draft] of wizardApprovalPairs)assert($(draft).disabled);
reading={cpu:43};forward('sensors');assert.match($('wizardReadings').textContent,/43 °C/);
forward('appearance');assert.deepEqual(shown(),['appearance']);
forward('profiles');$('wizardCreate').checked=true;$('wizardCreate').onchange();
$('wizardNewName').value='Offline';forward('summary');back('welcome');forward('summary');
assert.match($('wizardSummary').textContent,/Create · Offline/);
assert.match($('wizardSummary').textContent,/Desktop login unchanged/);
assert.match($('wizardSummary').textContent,/Updates unchanged/);
assert(!calls.includes('setup_backup'));$('wizardNext').onclick();await flush();
assert.deepEqual(calls.slice(3),['setup_state','scan','setup_backup','save','controls']);
assert(!$('setupWizard').open&&!hardware.setup_pending);
assert.equal(gameState.profiles.Offline.lightingEnabled,false);
assert.deepEqual(gameState.profiles.Default,original.profiles.Default);
assert.deepEqual(gameState.games,original.games);
""")

    def test_partial_save_retry_does_not_duplicate_the_profile(self):
        self.run_wizard("""
openWizard();await flush();forward('profiles');$('wizardCreate').checked=true;$('wizardCreate').onchange();
$('wizardNewName').value='Local';forward('summary');
const resume=delay('setup_backup');
fail='controls';$('wizardNext').onclick();escape();
assert($('setupWizard').open&&$('wizardBack').disabled&&$('wizardLater').disabled);
assert.deepEqual(calls.slice(3),['setup_backup']);resume();await flush();
assert.match($('wizardStatus').textContent,/Profile saved.*could not be saved/);
assert(hardware.setup_pending&&!$('setupCompleted').checked&&!$('wizardCreate').checked);
const saved=structuredClone(gameState);
back('profiles');forward('summary');fail=null;$('wizardNext').onclick();await flush();
assert.deepEqual(calls.slice(3),['setup_backup','save','controls','setup_backup','controls']);
assert.deepEqual(gameState,saved);assert.equal(gameState.profile_revision,3);
assert(!hardware.setup_pending&&$('setupCompleted').checked&&!$('setupWizard').open);
""")

    def test_terminal_or_replaced_job_drops_queued_cancellation_and_status(self):
        self.run_wizard("""
for(const replaced of [false,true]){
 openWizard();await flush();forward('driver');begin();await flush();
 const resume=delay('setup_state'),poll=setupRequest();
 $('wizardDriverCancel').onclick();assert($('wizardDriverCancel').disabled);
 assert.match($('wizardDriverStatus').textContent,/cancellation/);
 state.job=replaced?{active:true,phase:'starting',attempt:'different',message:'Another job'}:
  {...state.job,active:false,phase:'complete',message:'Prepared only'};
 resume();await poll;
 assert(!calls.includes('cancel_driver'));assert(!setupDriverOwner);
 assert.doesNotMatch($('wizardDriverResult').textContent,/Cancelling/);
 assert.equal($('wizardDriverStatus').textContent,state.job.message);
 escape();assert.equal(state.job.active,replaced);
}
assert(!calls.includes('select_driver'));assert(!calls.includes('cancel_driver'));
""")

    def test_cancelled_poll_does_not_keep_a_cancelling_message(self):
        self.run_wizard("""
openWizard();await flush();forward('driver');begin();await flush();
cancelling=true;$('wizardDriverCancel').onclick();await flush();
assert($('wizardDriverCancel').disabled);
assert.match($('wizardDriverStatus').textContent,/Cancelling/);
state.job={...state.job,active:false,phase:'cancelled',message:'Cancelled. Active driver unchanged.'};
await timers.keys().next().value();
assert.equal($('wizardDriverStatus').textContent,state.job.message);
assert.doesNotMatch($('wizardDriverResult').textContent,/Cancellation requested|Cancelling/);
assert(!setupDriverOwner);assert.equal(timers.size,0);
escape();assert.equal(calls.filter(x=>x==='cancel_driver').length,1);
""")

    def test_denied_selection_keeps_the_previous_driver_and_can_be_skipped(self):
        self.run_wizard("""
state.driver={managed:true,using_managed:true,prepared:true,selection:'existing'};
openWizard();await flush();forward('driver');
const safe=$('wizardDriverSafe'),use=$('wizardDriverUse');
safe.checked=true;safe.onchange();assert(!use.disabled);
reply=false;use.onclick();assert(!calls.includes('select_driver'));
reply=true;fail='select_driver';use.onclick();await flush();
assert(!safe.checked&&use.disabled);assert.equal(state.driver.selection,'existing');
assert.match($('wizardDriverResult').textContent,/could not be confirmed/);
fail=null;await $('wizardDriverRefresh').onclick();
assert(!safe.checked&&use.disabled);
forward('summary');assert.match($('wizardSummary').textContent,/Managed driver selected/);
$('wizardNext').onclick();await flush();
assert.deepEqual(calls.slice(3),['select_driver','setup_state','setup_backup','controls']);
assert.deepEqual(gameState,original);assert.equal(state.driver.selection,'existing');
""")
