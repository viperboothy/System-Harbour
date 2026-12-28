"""Read-only recommendation checks using synthetic observations and the bundled UI."""
from pathlib import Path
import shutil
import subprocess
import unittest


HTML = Path(__file__).with_name('interface.html').read_text(encoding='utf-8')


def functions(first, end):
    start = HTML.index('function ' + first + '(')
    return HTML[start:HTML.index('function ' + end + '(', start)]


ADVICE = (
    functions('recentReport', 'currentGPURecommendation')
    + functions('ramCoverage', 'renderRamAccess')
    + functions('optionalGPUSafetyObservation', 'lactApprovalState')
    + functions('healthObservations', 'liveHealthRows')
    + functions('activeNotificationItems', 'drawNotificationList')
)

FIXTURES = """
const assert = require('node:assert/strict');
const now=50000, pci='0000:01:00.0';
const diagnostics={zero_rpm_editable:true,zero_rpm_enabled:false,
  hotspot:48,memory_temperature:65,utilization:8,pwm_raw:100,pwm_max:255,fan_rpm:1100};
const card={driver:'amdgpu',pci,fan_control:{},fan_diagnostics:diagnostics};
const background={state:'inactive',active:false,holding:false,detail:{},at:now};
const advise=overrides=>gpuRecommendation({g:card,now,bg:background,fresh:true,mode:'custom',
  valid:true,approved:true,zero:false,conflict:lactConflictAdvice([]),...overrides});
const profile={label:'Balanced',pci,response:'matching'};
const foreground={supervised:true,profile,foregroundAt:now};
const display=(items,options={})=>contextualHealth(items,{live:true,lighting:{},...options});
"""


@unittest.skipUnless(shutil.which('node'), 'Node required for UI recommendation checks')
class RecommendationTests(unittest.TestCase):
    def js(self, case):
        result = subprocess.run(['node'], input=ADVICE + FIXTURES + case,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_pending_and_ineffective_driver_options(self):
        self.js("""
        const g={...card,fan_control:null,fan_diagnostics:{overdrive:false,overdrive_boot_parameter:'example'}};
        const driver={state:'restart_required',overdrive:false,managed:true};
        const forState=state=>advise({g,driver:{...driver,state}});
        const pending=advise({g,driver});
        assert.match(pending.recommendation,/restart SteamOS once/i);
        assert.equal(pending.state,'unknown');
        assert.equal(forState('not_applied').action,'gpuDiagnostics');
        for(const state of ['unknown','conflict','not_applied']){
          assert.doesNotMatch(forState(state).recommendation,/restart SteamOS/i);
        }
        assert.equal(forState('unconfigured').action,'gpuSetup');
        const enabled=advise({g:{...g,fan_diagnostics:{overdrive:true}},driver:{state:'enabled',overdrive:true}});
        assert.equal(enabled.action,'gpuDiagnostics');
        assert.doesNotMatch(enabled.recommendation,/restart/i);
        for(const item of [advise({g:null,driver}),advise({g,driver,fresh:false}),
            advise({g:{...g,driver:'nvidia'},driver}),advise({driver})]){
          assert.doesNotMatch(item.recommendation,/restart SteamOS|OverDrive/i);
        }
        """)

    def test_untouched_selection_and_actual_recovery(self):
        self.js("""
        const untouched=advise({mode:'factory'});
        assert.equal(untouched.state,'observed');
        assert.match(untouched.detail,/Factory automatic selected/);
        assert.doesNotMatch(untouched.detail,/stopped|reset|confirmed/i);
        const recovery='The supervised GPU session ended.';
        for(const fresh of [false,true]){
          const stopped=advise({mode:'factory',recovery,fresh});
          assert.equal(stopped.state,'attention');
          assert.equal(stopped.detail,recovery);
          assert.match(stopped.recommendation,/verify factory cooling/i);
        }
        assert.doesNotMatch(advise({busy:true}).recommendation,/Choose Apply/i);
        """)

    def test_supervised_idle_response_requires_current_card_and_fresh_watchdog(self):
        self.js("""
        assert(recentReport(now-11999,now));
        for(const at of [now-12000,now+1,null,NaN])assert(!recentReport(at,now));
        const edited=advise({...foreground,edited:true,bg:{...background,state:'failed'}});
        assert.match(edited.detail,/Balanced.*Edits not applied/);
        assert.equal(edited.state,'observed');
        for(const changed of [{foregroundAt:now-12000},{foregroundAt:now+1},{fresh:false},
            {profile:null},{profile:{...profile,pci:'other'}}]){
          const item=advise({...foreground,...changed});
          assert.equal(item.state,'attention');
          assert.doesNotMatch(item.detail,/matches the idle check/);
        }
        for(const response of ['checking','zero_rpm_idle_unverified']){
          const item=advise({...foreground,profile:{...profile,response}});
          assert.equal(item.state,'unknown');
          if(response.startsWith('zero'))assert.match(item.recommendation,/fan restart is unverified/i);
        }
        """)

    def test_background_holding_alone_does_not_confirm_response(self):
        self.js("""
        const bg={state:'active',active:true,holding:true,detail:{pci,response_state:'matching'},at:now};
        assert.match(advise({bg}).detail,/Background GPU cooling active/);
        for(const changed of [{state:'activating'},{state:'unknown'},{holding:false},{at:now-12000},
            {detail:{}},{detail:{pci:'other',response_state:'matching'}},{detail:{pci,response_state:'checking'}}]){
          const item=advise({bg:{...bg,...changed}});
          assert.notEqual(item.state,'observed');
          assert.doesNotMatch(item.detail,/Background GPU cooling active/);
        }
        const failed=advise({bg:{...background,state:'failed'}});
        assert.equal(failed.state,'attention');
        assert.match(failed.recommendation,/verify factory cooling/i);
        """)

    def test_idle_test_eligibility(self):
        self.js("""
        assert.match(advise({}).recommendation,/Choose Apply/);
        assert.equal(advise({approved:false}).action,'authorisation');
        assert.match(advise({valid:false}).detail,/limits/);
        for(const change of [{hotspot:70},{hotspot:0},{memory_temperature:90},{utilization:70},
            {pwm_raw:null},{pwm_max:0},{fan_rpm:null},{zero_rpm_editable:false}]){
          const item=advise({g:{...card,fan_diagnostics:{...diagnostics,...change}}});
          assert.doesNotMatch(item.recommendation,/Choose Apply/);
        }
        for(const raw of [null,['lactd.service'],['other']]){
          const item=advise({conflict:lactConflictAdvice(raw)});
          assert.doesNotMatch(item.recommendation,/Choose Apply/);
        }
        """)

    def test_zero_rpm_needs_positive_duty_and_explicitly_disabled_zero_mode(self):
        self.js("""
        const row={gpuPCI:pci,rpm:0,gpuDuty:42}, issue=fanObservation(row,card);
        assert.equal(issue.state,'attention');
        assert(optionalGPUSafetyObservation(issue.name));
        assert.match(issue.detail,/42%/);
        for(const delta of [{gpuDuty:null},{gpuDuty:0},{rpm:null},{rpm:1000},{gpuPCI:'other'}]){
          assert.equal(fanObservation({...row,...delta},card),null);
        }
        for(const zero_rpm_enabled of [true,null,undefined]){
          assert.equal(fanObservation(row,{...card,fan_diagnostics:{zero_rpm_enabled}}),null);
        }
        """)

    def test_ram_support_partial_detection_and_stopped_lighting(self):
        self.js("""
        const device={type:'DRAM',usable:true};
        const ram=(access={},devices=[device],connection_status='Connected')=>display([],{
          lighting:{connection_status,devices,inventory:{ram:[{},{}],
            ram_diagnostics:{access:{supported:true,rule:'absent',accessible:false,...access}}}}});
        const [item]=ram();
        assert.equal(item.action,'ram');
        assert.match(item.detail,/1 of 2/);
        assert.match(item.recommendation,/Repair RAM RGB/);
        assert.doesNotMatch(ram({rule:'conflict'})[0].recommendation,/Repair RAM RGB/);
        assert.deepEqual(ram({supported:false}),[]);
        assert.deepEqual(ram({},[device,device]),[]);
        assert.deepEqual(ram({},[],'Stopped by user'),[]);
        const [stopped]=display([{name:'OpenRGB connection',state:'unknown'}],{
          lighting:{connection_status:'Stopped by user'}});
        assert.equal(stopped.state,'observed');
        assert.equal(stopped.recommendation,'');
        """)

    def test_storage_unknown_is_not_always_an_access_problem(self):
        self.js("""
        const advice=(storage,state='unknown')=>display([{
          name:'Storage health',state,recommendation:'Back up data'}],{storage})[0].recommendation;
        assert.match(advice({available:false,drives:[{access_denied:true}]}),/smartmontools/);
        assert.match(advice({drives:[{access_denied:true}]}),/authorised check/);
        assert.match(advice({drives:[{full_check_available:true,state:'unknown'}]}),/cached/i);
        assert.doesNotMatch(advice({drives:[]}),/authoris/i);
        assert.doesNotMatch(advice({drives:[{state:'unknown'}]}),/authoris/i);
        assert.equal(advice({available:false},'attention'),'Back up data');
        """)

    def test_paused_readings_and_urgent_advice_order(self):
        self.js("""
        const row={cpu:93,gpuHotspot:84,driverLimits:{junction:{crit:82}},conflicts:['lactd.service']};
        const storage={checked:0,drives:[{state:'attention'}]};
        const rows=healthObservations(row,{},'Connected',storage);
        const gpu={name:'GPU fan control',state:'unknown'};
        const paused=display(rows,{live:false,gpu,storage});
        assert.equal(paused.filter(r=>r.action==='live').length,1);
        assert(!paused.some(r=>['Radiator fans','Coolant','AIO pump'].includes(r.name)));
        assert.equal(paused[0].name,'GPU hotspot');
        assert.equal(notificationModel(paused,true).items[0].name,'GPU hotspot');
        const resumed=display(healthObservations({...row,pump:0,gpuHotspot:45},{},'Connected',storage),{gpu,storage});
        assert.equal(resumed[0].name,'AIO pump');
        assert(!resumed.some(r=>r.action==='live'));
        assert(!display([],{live:false}).length);
        """)
