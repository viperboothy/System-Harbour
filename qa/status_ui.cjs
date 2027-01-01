// Only the presentation and review handlers are loaded. All observations,
// replies, dialog events and clock ticks are supplied here, without a backend.
'use strict';
const assert=require('node:assert/strict');

module.exports=async function statusUI(env,evaluate,script,scenario){
 const {document}=env,$=document.getElementById;
 const text=id=>$(id).textContent;
 const load=(start,end)=>{
  const i=script.indexOf(start),j=script.indexOf(end,i);
  assert(i>=0&&j>i,start);
  evaluate(script.slice(i,j));
 };
 let now=1800000000000;
 const hardware={sensor_generation:1,selected:{'nzxt-kraken':'Cooler','nzxt-fan-hub':'Hub'}};
 Object.assign(env,{$,hardware,settingsWindow:$('settingsWindow'),settingsPage:'hardware',
  Date:class extends Date{constructor(...args){super(...(args.length?args:[now]));}static now(){return now;}},
  demo:true,busy:false,gameProfileBusy:false,gameState:{enabled:false},staticActive:false,
  systemwideActive:false,activeProfile:null,krakenFound:true,savedLCD:null,
  latestMonitoring:()=>null,overviewNoticeModel:{items:[]},renderHomeDevices(){},
  selectedGPU:()=>null,masterCurvePreview:{},curveUpdate(){}});
 load('function setTextIfChanged(', 'function homeArrangeMode(');

 async function centre(){
  const dialog=$('testReview'),calls=[],notices=[],timers=new Map();
  const flush=()=>new Promise(resolve=>setImmediate(resolve));
  const tick=async ms=>{
   now+=ms;
   for(const [fn,repeat] of [...timers]){
    if(!repeat)timers.delete(fn);
    fn();
   }
   await flush();
  };
  // Model the browser's once-only dialog close listeners across reviews.
  const listen=dialog.addEventListener.bind(dialog);
  dialog.addEventListener=(type,fn,opts)=>{
   if(!opts?.once)return listen(type,fn);
   function once(e){dialog.removeEventListener(type,once);fn(e);}
   listen(type,once);
  };
  const idle={active:false,ok:true,level:0,revision:4,message:'No screen test in progress.'};
  const pending={active:true,ok:true,message:'Test requested.'};
  let reply,running=false,started;
  Object.assign(env,{appUpdateBusy:false,staticTestBatch:false,gpuControlBusy:false,systemwideBusy:false,
   extraCoolingBusy:false,cpuBoostActive:false,betaLightingActive:()=>false,addNotification:s=>notices.push(s),
   setInterval(fn,ms){assert.equal(ms,150);timers.set(fn,true);return fn;},clearInterval:fn=>timers.delete(fn),
   setTimeout(fn,ms){assert.equal(ms,350);timers.set(fn,false);return fn;},
   async api(path,{action,settings}){
    assert.equal(path,'/api/action');
    if(action==='lighting_identify_targets')return {targets:[{id:'sdk:ram1',label:'Memory',generation:7}]};
    if(action==='screen_test_status'&&!running)return idle;
    calls.push(action);
    if(['screen_test','lighting_identify'].includes(action)){
     assert.equal(settings.confirmed,true);
     if(action==='screen_test'){
      assert.equal(settings.device,'Cooler');assert.equal(settings.level,0);assert.equal(settings.revision,4);
     }else{assert.equal(settings.id,'sdk:ram1');assert.equal(settings.generation,7);}
     running=true;started=now;return pending;
    }
    if(action.endsWith('_status')&&now-started<3000)return pending;
    running=false;
    if(reply instanceof Error)throw reply;
    return reply;
   }
  });
  load('let identifyRoster=', '// The picker is authoritative.');
  load('let testStop=null,', "$('testCopy').onclick=");
  env.settingsWindow.open=true;
  async function review(id){
   await evaluate('refreshTestTargets("'+id+'")');
   assert.equal($('testTarget').value,id);assert(!$('reviewTest').disabled);
   $('reviewTest').click();assert(dialog.open);
   $('testBegin').click();assert($('testBegin').disabled);
   assert(document.activeElement===$('testAbort'));
  }
  if(scenario==='countdown'){
   const initial=text('testLog');
   for(const cancel of ['abort','hidden','late','automation']){
    await review('lcd');assert.match(text('testReviewDetail'),/request 0% again/);
    await tick(4000);assert.match(text('testRemaining'),/1 second/);
    if(cancel==='abort')$('testAbort').click();
    if(cancel==='hidden'){document.hidden=true;document.dispatchEvent(new Event('visibilitychange'));}
    env.gameState.enabled=cancel==='automation';
    await tick(cancel==='late'?3000:1000);document.hidden=false;
    assert(!dialog.open&&!evaluate('centreWorking'));assert.equal(timers.size,0);
    assert.match(text('centreResult'),cancel==='automation'?/State changed/:/Cancelled before/);
    assert.equal(text('testLog'),initial);assert.deepEqual(calls,[]);assert.deepEqual(notices,[]);
   }
   return;
  }
  async function finish(id,result,stop){
   reply=result;calls.length=0;
   await review(id);await tick(5000);
   assert(!$('testStopSettings').disabled&&!$('testStopMain').disabled);
   if(stop===true)$('testStopSettings').click();
   await tick(stop==='deadline'?10001:350);
   if(!stop){
    assert(evaluate('centreWorking'));assert(!$('testProgressMain').hidden);
    await tick(2650);
   }
   const start=id==='lcd'?'screen_test':'lighting_identify',poll=start+'_status';
   const cancel=id==='lcd'?'screen_test_stop':'lighting_identify_cancel';
   assert.deepEqual(calls,stop?[start,cancel]:[start,poll,poll]);
   assert(!evaluate('centreWorking'));assert.equal(timers.size,0);
   assert($('testProgressMain').hidden&&$('testProgressSettings').hidden);
   assert.equal(notices.at(-1),text('centreResult'));
   assert.doesNotMatch(text('testLog'),/sdk:|ram1|Cooler/);
   return text('testLog').split('\n')[0];
  }
  for(const id of ['lcd','sdk:ram1']){
   const screen=id==='lcd',message=screen?'Restore to 0% accepted. Check the display.':
    'Restore command accepted. Check the physical light.';
   const line=await finish(id,{active:false,ok:true,message},screen);
   assert.match(line,/Restore command accepted/);if(screen)assert.match(line,/Stopped/);
   assert.match(text('centreResult'),/Restore request accepted. No physical devices changed/);
   for(const stop of [false,true]){
    const reason=stop?'Restore skipped to preserve the newer choice.':'Restore failed. Check manually.';
    const failed=await finish(id,{active:false,ok:false,message:reason},stop);
    assert.match(failed,stop?/Stopped.*Check restoration/:/Test.*Check restoration/);
    assert(text('centreResult').includes(reason));
   }
   for(const unknown of [screen?idle:{active:false,ok:true,message:'No lighting test running.'},
    pending,null,{ok:true},{active:false,ok:'false',message:'Unavailable'},
    {active:false,ok:true,message:'Restore to 60% accepted. Check the display.'}]){
    const log=await finish(id,unknown,true);
    assert.match(log,/Unconfirmed/,'No restore evidence for '+JSON.stringify(unknown));
    assert.doesNotMatch(text('centreResult'),/accepted/i);
    assert.match(log,/Stop requested/);assert.doesNotMatch(text('centreResult'),/Stopped/);
   }
   const timeout=await finish(id,new Error('No reply'),'deadline');
   assert.match(timeout,/Stop requested.*Unconfirmed/);
   assert.doesNotMatch(text('centreResult'),/Stopped|accepted/i);
   assert.equal(text('testLog').split('\n').length,Math.min(10,notices.length));
   // Check the wording outside simulation using just the formatter.
   env.finalReply={active:false,ok:true,message:screen?'Restore to 80% accepted. Check the display.':message};
   const summary=evaluate('testRestoreSummary(finalReply,'+screen+',80,false)');
   assert.equal(summary.detail,env.finalReply.message);
   assert.equal(summary.verdict,'Restore command accepted');
  }
 }

 function home(){
  load('let driverStatus=null,', 'let recordingRecovery=');
  load('function recentReport(', 'function driverRecommendation(');
  load('function homeCoolingEvidence(', 'function homeReorder(');
  load('function renderHomeStatus(', 'function goToPanel(');
 }

 function recovery(){
  const card={pci:'first',fan_diagnostics:{fan_rpm:0,pwm_enable:2},recovery:{time:now/1000,acknowledged:false}};
  Object.assign(env,{demo:false,card,selectedGPU:()=>card,driverConfigured:false});
  home();
  evaluate('noteGPUReading({sampleStarted:Date.now(),gpus:[card],cooling_conflicts:[]});renderHomeStatus()');
  assert.match(text('homeController'),/recovery needs review/);
  assert.match(evaluate('recoveryEvidence(card,true)'),/Review needed.*0 RPM.*unverified/);
  now+=12000;evaluate('renderHomeStatus()');
  assert.match(text('homeController'),/unknown/);
  assert.match(text('homeController'),/recovery needs review/);
  assert.doesNotMatch(evaluate('recoveryEvidence(card,false)'),/ RPM/);
  env.selectedGPU=()=>null;
  evaluate('noteGPUReading({sampleStarted:Date.now(),gpus:[],cooling_conflicts:[]});renderHomeStatus()');
  assert.match(text('homeController'),/readings unavailable.*recovery needs review/);
  env.selectedGPU=()=>({pci:'second'});
  evaluate('renderHomeStatus()');
  assert.doesNotMatch(text('homeController'),/recovery needs review/);
  env.selectedGPU=()=>card;
  evaluate('noteGPUReading({sampleStarted:Date.now(),gpus:[card],cooling_conflicts:["other"]});renderHomeStatus()');
  assert.match(text('homeController'),/Competing/);assert.match(text('homeController'),/recovery needs review/);
  const report={ok:true,holding:true,pci:'second',observation:{fan_rpm:0,hotspot:37}};
  Object.assign(env,{report,staticActive:true,activeProfile:{pci:'first'}});
  hardware.startup_blocked='Startup paused for review';
  const refresh=()=>evaluate(`noteGPUReading({sampleStarted:Date.now(),gpus:[card],cooling_conflicts:[]});
    foregroundAt=reportTime(report,card.pci,Date.now(),Date.now());renderHomeStatus()`);
  refresh();assert.match(text('homeController'),/unconfirmed.*recovery needs review/);
  report.pci=card.pci;refresh();
  assert.match(text('homeController'),/supervised.*recovery needs review/);
  assert.match(text('homeUrgent'),/Startup paused/);
  now+=12000;evaluate('noteGPUReading({sampleStarted:Date.now(),gpus:[card],cooling_conflicts:[]});renderHomeStatus()');
  assert.match(text('homeController'),/unconfirmed.*recovery needs review/);
  env.staticActive=false;
  card.recovery.acknowledged=true;
  evaluate('noteGPUReading({sampleStarted:Date.now(),gpus:[card],cooling_conflicts:[]});renderHomeStatus()');
  assert.match(text('homeController'),/User check recorded.*unknown/);
  env.selectedGPU=()=>null;evaluate('renderHomeStatus()');
  assert.doesNotMatch(text('homeController'),/recovery needs review/);
 }

 function readings(){
  load('function freshCoolingReading(', 'function syncMasterDutySliders(');
  load('function selectedCoolingReading(', 'async function pollLive(');
  const cooler={timestamp:now/1000,device:'Cooler',ok:true,values:{pump:0,fan:840,liquid:29}};
  const hub={timestamp:now/1000,device:'Hub',ok:true,values:{fan1:0,fan2:650}};
  env.frame={sensor_generation:1,readings:{'nzxt-kraken':cooler,'nzxt-fan-hub':hub}};
  const show=()=>evaluate('showLive(frame)');
  show();assert.equal(text('pumpReading'),'0 RPM');assert.match(text('hubLiveValues'),/0 RPM/);
  now+=13000;show();assert.equal(text('pumpReading'),'—');assert.equal(text('hubLiveValues'),'');
  assert.match(text('liveState'),/expired/);
  cooler.timestamp=hub.timestamp=now/1000;
  hardware.sensor_generation++;show();assert.match(text('liveState'),/Selection changed/);
  assert.equal(text('fanReading'),'—');assert.equal(text('liquidReading'),'—');
  env.frame.sensor_generation++;show();assert.equal(text('fanReading'),'840 RPM');
  hub.ok=false;cooler.device='Previous';show();
  assert.equal(text('hubLiveValues'),'');assert.match(text('hubLiveState'),/unavailable/);
  assert.equal(text('pumpReading'),'—');assert.match(text('liveState'),/Selection changed/);
  hub.ok=true;cooler.device='Cooler';
  for(const invalid of [null,-1,'0',NaN]){
   cooler.values.fan=hub.values.fan2=invalid;show();
   assert.equal(text('fanReading'),'—');assert.equal(text('pumpReading'),'0 RPM');
   assert.equal($('hubLiveValues').lastChild.lastChild.textContent,'—');
  }
 }

 function lighting(){
  load('const studioAliases=', 'const defaultRgbLook=');
  load('function trackHealthEdge(', 'function renderEvidenceRows(');
  const ram=key=>({key,type:'DRAM',usable:true,modes:[{name:'Off',color:false}],name:key});
  const devices=[ram('first'),ram('second'),{...ram('gpu'),type:'GPU'}];
  const external={devices,connection_status:'Connected'};
  Object.assign(hardware,{rgb_targets:['led1','led2','led3','led4'],rgb_effects:['fixed','off']});
  hardware.selected['nzxt-rgb']='Ports';
  const keys=['sdk:first','sdk:second','sdk:gpu',...hardware.rgb_targets.map(p=>'nzxt:Ports:'+p)];
  const drafts=Object.fromEntries(keys.map(k=>[k,{policy:'follow'}]));
  drafts['sdk:second'].policy='leave';
  const look={brightness:70,off:true,color:'abcdef',effect:'fixed'};
  const saved=JSON.stringify({drafts,look});
  Object.assign(env,{keys,drafts,look,external});
  const preview=()=>evaluate('studioSelection(studioCandidates(hardware,external,true,drafts),keys,look)');
  const reason=title=>evaluate(`diagnosticReasons({now:Date.now()/1000,readings:{},live:true,edges:[],devices:[],
    lights:studioCandidates(hardware,external,true,{}),profile:{individualLighting:drafts},
    stopped:external.connection_status==='Stopped by user'})`).find(r=>r.title===title)?.detail;
  const initial=preview();assert.equal(initial.accepted.length,6);assert(!initial.rows['sdk:second']);
  external.connection_status='Stopped by user';
  assert.equal(preview().accepted.length,4);
  assert.match(reason('OpenRGB'),/Stopped by the user/);
  assert.match(reason('Active profile lighting'),/^2 included/);
  external.connection_status='Connected';external.devices=[devices[2],devices[1]];
  assert(!preview().rows['sdk:first']);
  assert.match(reason('Active profile lighting'),/^1 included/);
  external.devices=[...devices].reverse().concat(ram('new'));
  assert.equal(reason('Active profile lighting'),undefined);
  assert.equal(reason('OpenRGB'),undefined);
  assert.equal(evaluate("studioCandidates(hardware,external,true,drafts).find(d=>d.key==='sdk:new').policy"),'leave');
  const again=preview();
  assert.deepEqual(again.rows,initial.rows);
  const zero=evaluate('studioSelection(studioCandidates(hardware,external,true,drafts),keys,{...look,brightness:0,off:false})');
  assert.deepEqual(zero.rows,again.rows);
  for(const row of Object.values(again.rows)){
   assert.equal(row.brightness,0);assert.equal((row.mode||row.effect).toLowerCase(),'off');
  }
  assert.equal(JSON.stringify({drafts,look}),saved);
 }

 function compatibility(){
  load('function recentReport(', 'function driverRecommendation(');
  load('function featureRows(', 'function setupVisible(');
  load('function diagnosticReasons(', 'const diagEdges=');
  load('function showBoardReading(', 'async function evidenceDependencies(');
  const board={board_checked:now/1000,
   board_temperatures:[{driver:'nct6799',channel:1,temperature:41},{driver:'nct6799',channel:2,temperature:null}],
   motherboard:[{driver:'nct6799',channel:1,rpm:0,signal:'PWM'},{driver:'nct6799',channel:2,rpm:null}]};
  const gpu={model:'Card',backend:'Driver',available:true,status:'RPM reported'};
  hardware.device_catalogue=[{model:'Memory',backend:'OpenRGB',available:true,status:'Lighting ready'}];
  Object.assign(env,{board,lastHostFrame:{sampleStarted:now,gpu_devices:[gpu]},telemetryTransportFailed:false,
   external:{connection_status:'Connected'}});
  evaluate('showBoardReading(board);showFeatureEvidence("featureRows")');
  assert.match(text('diagBoardWhen'),/Snapshot.*Demo.*Refresh/);
  const rows=$('diagBoardRows').children;
  assert.equal(rows.length,4);assert.match(rows[0].textContent,/41 °C · unmapped input/);
  assert.match(rows[1].textContent,/unavailable/);
  assert.match(rows[2].textContent,/0 RPM · PWM · unmapped/);
  assert.match(rows[3].textContent,/No RPM · unknown · unmapped/);
  assert.match(text('featureRows'),/Lighting ready/);assert.match(text('featureRows'),/RPM reported/);
  env.external.connection_status='Disconnected';now+=12000;
  evaluate('showBoardReading(null);showFeatureEvidence("featureRows")');
  assert.equal(text('diagBoardRows'),'');assert.match(text('diagBoardWhen'),/Snapshot unavailable/);
  assert.match(text('featureRows'),/disconnected/);assert.match(text('featureRows'),/waiting for fresh/);
  assert.doesNotMatch(text('featureRows'),/Lighting ready|RPM reported/);

  env.reports={readings:null,live:true,edges:[],devices:[{usable:false,reason:'Permission denied'}],
   deps:{liquidctl:'Not available'},smbus:false,service:'unavailable'};
  const show=()=>evaluate('renderEvidenceRows("diagReasons",diagnosticReasons(reports))');
  show();
  for(const why of [/stale or missing/,/denied access/,/service unavailable/,/liquidctl unavailable/,/could not confirm/])
   assert.match(text('diagReasons'),why);
  Object.assign(env.reports,{readings:{},devices:[],deps:{liquidctl:'Present'},smbus:true,service:'not_installed'});
  show();assert.doesNotMatch(text('diagReasons'),/stale|denied|unavailable|could not confirm/);
  assert.match(text('diagReasons'),/Individual approval is still required/);
  assert.match(text('diagReasons'),/Verify actual readings/);
 }

 function profiles(){
  home();
  load('function screenDifference(', 'function screenEventLines(');
  load('const triggerLabels=', 'function keepProfileDraft(');
  const s=env.gameState={enabled:true,active:'Game',desktop:'Desk',trigger:'game',games:{1:'Game'},
   profiles:{Desk:{display:{brightness:70}},Game:{display:{brightness:0}}},
   display_matches:true,display_status:{target:'Game',state:'pending',retries:1,
    message:'Kraken brightness 0% accepted. Retrying on the next stable check.'}};
  const render=()=>evaluate('renderHomeStatus();switchSummary(gameState,"Desk")');
  assert.match(evaluate('screenDifference(gameState)'),/Desktop 70% .* 0%/);
  assert.match(render().detail,/0% accepted.*Retrying.*Retries: 1/);
  assert.match(text('homeDisplay'),/0% accepted.*Retrying/);
  s.hold={name:'Game'};assert.match(render().why,/Manual hold/);assert.equal(text('homeAuto'),'On hold');
  s.hold=null;s.active='Desk';s.trigger='desktop';
  assert.doesNotMatch(render().detail,/0% accepted|Retrying/);
  assert.equal(text('homeActive'),'Desk');assert.equal(text('homeAuto'),'On');
  assert.equal(text('homeDisplay'),'Current output unverified');
  s.display_status={target:'Desk',state:'accepted',message:'Kraken brightness 70% accepted.'};
  render();assert.match(text('homeDisplay'),/70% accepted/);
  s.display_matches=false;render();assert.match(text('homeDisplay'),/does not match/);
  assert.doesNotMatch(text('homeDisplay'),/accepted/);
  env.krakenFound=false;render();assert.match(text('homeDisplay'),/No compatible display/);
 }

 await ({countdown:centre,restoration:centre,recovery,readings,lighting,compatibility,profiles})[scenario]();
};
