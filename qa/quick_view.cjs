// Exercise Quick view, its navigation targets and the session status display.
// DOM events, focus restoration, clock ticks, session hints and pads are synthetic.
'use strict';
const assert=require('node:assert/strict');

module.exports=async function quickViewTest(env,evaluate,script,css,scenario){
 const {document,window,Option}=env,$=document.getElementById;
 const dialog=$('quickView'),opener=$('openQuickView'),filter=$('quickFilter');
 const gameState={active:'Desk',trigger:'desktop',desktop:'Desk',enabled:false,profile_revision:1,
  profiles:{Desk:{},Arcade:{},Night:{}},automation:{gamescope:'Arcade'}};
 const timers=new Map(),closes=[],saves=[];
 let seq=0,focused=true,previous,columns,reads=0;
 const pad={mapping:'standard',index:0,id:'fixture',connected:true,axes:[0,0],
  buttons:Array.from({length:16},()=>({pressed:false}))};
 const active=()=>document.activeElement;
 const at=id=>{
  assert.equal(active().id,id,'Focus expected on '+id+', found '+active().id);
  assert(!active().disabled&&!active().closest('[hidden]'),id+' is unavailable');
  assert(dialog.open||!dialog.contains(active()),id+' is inside the closed dialog');
 };
 const tick=ms=>{for(const t of [...timers.values()])if(t.ms===ms)t.fn();};
 const count=ms=>[...timers.values()].filter(t=>t.ms===ms).length;
 const flush=()=>new Promise(resolve=>setImmediate(resolve));
 class Key extends Event{
  constructor(type,opts){
   super(type,opts);this.key=opts.key;this.isComposing=!!opts.isComposing;this.shiftKey=!!opts.shiftKey;
  }
 }
 Object.assign(env,{$,gameState,KeyboardEvent:Key,dashboardUserChanges:new WeakSet(),
  Date:class extends Date{static now(){return 1800000000000;}},
  setInterval(fn,ms){timers.set(++seq,{fn,ms});return seq;},clearInterval:id=>timers.delete(id),
  getComputedStyle:()=>({gridTemplateColumns:Array(columns).fill('54px').join(' ')}),
  demo:true,gameProfilesLoaded:true,gameProfileBusy:false,profilePatchPending:0,busy:false,
  lcdDraftFields:new Set(),appUpdateBusy:false,centreWorking:false,testStop:null,
  staticActive:false,staticTestBatch:false,coolingReviewActive:false,betaLightingActive:()=>false,
  betaLightingBusy:false,screenRequestBusy:false,lastHostFrame:null,hardware:{selected:{}},krakenReady:false,
  currentRgbLook:()=>({brightness:50}),rgbLibrary:{presets:[],favourites:[]},defaultRgbLook:{brightness:70},
  screenLibrary:{layouts:[{name:'Dim',day:15}]},screenDefaults:{},telemetryTransportFailed:false,
  latestMonitoring:()=>null,monitoringHistory:[],overviewNoticeModel:{items:[],summary:'Demo only'},
  renderDashboard(){evaluate('arrangeControls()');},renderOverviewNotifications(){},renderHealth(){},
  async saveGameState(s){saves.push(s.enabled);gameState.enabled=s.enabled;gameState.profile_revision++;return true;}
 });
 document.hasFocus=()=>focused;
 env.navigator.getGamepads=()=>{reads++;return [null,pad];};
 // HTML dialogs restore focus synchronously but queue the close event.
 dialog.showModal=()=>{
  assert(!dialog.open);previous=active();dialog.open=true;$('quickClose').focus();
 };
 dialog.close=()=>{
  if(!dialog.open)return;
  dialog.open=false;
  if(dialog.contains(active()))previous.focus();
  closes.push(()=>dialog.dispatchEvent(new Event('close')));
 };
 const deliverClose=()=>{assert(closes.length);closes.shift()();};
 $('gameProfileSelect').replaceChildren(...Object.keys(gameState.profiles).map(name=>new Option(name,name)));
 $('gameProfileSelect').value='Desk';
 const load=(start,stop)=>{
  const i=script.indexOf(start),j=script.indexOf(stop,i);
  assert(i>=0&&j>i,start);
  evaluate(script.slice(i,j));
 };
 load('function setTextIfChanged(', 'function homeArrangeMode(');
 load('function drawNotificationList(', 'const OVERVIEW_NOTICE_PAGE_SIZE');
 load('function selectedProfileName(', 'function stageProfileCooling(');
 load('const triggerLabels=', 'async function editAutomation(');
 load('function studioOptions(', 'function rgbRefreshLists(');
 load('function renderAppKind(', "$('switchApp').onchange=");
 load('function savedPresentation(', "$('switchRestore').onclick=");
 load('function arrangeControls(', 'function renderDashboard(');
 load('function switchMainPage(', 'const setupPages=');
 load('function openStudio(', 'function reviewSettings(');
 load('function goToPanel(', "$('homeSelect').onclick=");
 load('function quickReadings(', '// Automatic screen commands');
 load('function appSelectName(', 'function authorisationReason(');

 function key(key,isComposing=false){
  const target=active(),shiftKey=key==='Shift+Tab';
  const e=new Key('keydown',{key:shiftKey?'Tab':key,bubbles:true,cancelable:true,isComposing,shiftKey});
  if(target.dispatchEvent(e)&&!isComposing){
   if(e.key==='Tab'){
    const order=dialog.querySelectorAll('button,input,select').filter(el=>
     !el.disabled&&!el.closest('[hidden]')&&(el.tabIndex??Number(el.getAttribute('tabindex')))>=0);
    const i=order.indexOf(target);
    assert(i>=0,'Missing tab stop '+target.id);
    order[(i+order.length+(shiftKey?-1:1))%order.length].focus();
   }
   if(target.tagName==='BUTTON'&&['Enter',' '].includes(key))target.click();
   if(target.type==='range'&&['Home','End'].includes(key)){
    target.value=key==='Home'?target.min:target.max;
    target.dispatchEvent(new Event('input',{bubbles:true}));
   }
  }
  return e;
 }
 const buttons={A:0,B:1,LB:4,RB:5,up:12,down:13,left:14,right:15};
 function sample(name){
  const index=buttons[name];
  if(name!==undefined)assert(Number.isInteger(index),name);
  pad.buttons.forEach((b,i)=>b.pressed=i===index);
  tick(80);
 }
 const press=name=>{sample();sample(name);};
 const open=()=>{
  opener.focus();key('Enter');tick(250);
  assert(dialog.open);
  at('quickProfile-trigger');
 };
 const type=text=>{filter.value=text;filter.dispatchEvent(new Event('input',{bubbles:true}));tick(250);};
 const hidden=value=>{
  document.hidden=value;document.visibilityState=value?'hidden':'visible';
  document.dispatchEvent(new Event('visibilitychange'));
 };
 const review=()=>{
  $('quickAutomatic').focus();key('Enter');at('quickCancel');
  press('right');at('quickConfirm');
 };

 function navigation(){
  open();
  key('Shift+Tab');at('quickType');key('Shift+Tab');at('quickFilter');
  key('Shift+Tab');at('quickProfilesTab');key('ArrowLeft');at('quickHealthTab');
  key('ArrowRight');at('quickProfilesTab');
  key('Tab');key('Tab');key('Tab');at('quickProfile-trigger');
  key('Enter');key('ArrowDown');
  assert.equal($('quickProfile-trigger').getAttribute('aria-expanded'),'true');
  press('B');at('quickProfile-trigger');
  assert.equal($('quickProfile').value,'Desk');
  assert.equal($('quickProfile-trigger').getAttribute('aria-expanded'),'false');
  key('PageDown');at('quickRGB-trigger');
  key('Enter');press('down');press('A');
  assert.equal($('quickRGB').value,'1');
  press('right');assert.equal($('quickRGBLevel').value,'0');
  press('down');at('quickRGBLevel');press('right');assert.equal($('quickRGBValue').textContent,'5%');
  key('Home');assert.equal($('quickRGBValue').textContent,'0% · Off');
  press('up');at('quickRGB-trigger');press('left');press('left');
  press('down');key('Home');press('up');press('left');
  assert.equal($('quickRGBLevel').value,'0','Left at the first preset reset a deliberate Off draft');
  press('down');press('A');at('quickLights');press('A');at('quickCancel');
  press('B');at('quickLights');
  press('down');at('quickLCD-trigger');press('down');at('quickLCDLevel');
  key('End');press('left');assert.equal($('quickLCDValue').textContent,'95%');
  press('down');at('quickDesign');press('down');at('quickClose'); // Unavailable lamp is skipped.
  press('RB');at('quickHealthOpen');press('LB');at('quickRGB-trigger');
  key('PageDown');key('Enter');deliverClose();at('showHealth');
  assert(!$('healthPage').hidden);
  evaluate("switchMainPage('dashboard')");
  open();press('right');press('A');deliverClose();at('gameProfileSelect-trigger');
  assert.equal($('gameProfileSelect').value,'Night');
  assert.equal($('showProfiles').getAttribute('aria-pressed'),'true');
  assert.deepEqual(saves,[]);
 }

 function typing(){
  const keys=$('quickLetters').children;
  const grid=css.slice(css.indexOf('#quickLetters{'),css.indexOf('#quickView::backdrop'));
  // Arrow movement assumes one grid cell per key. Done can span two
  // columns only when there is room at the end of its row.
  function resize(narrow){
   const rules=narrow?grid:grid.split('@media')[0];
   columns=Number([...rules.matchAll(/grid-template-columns:repeat\((\d+),/g)].at(-1)?.[1]);
   const span=Number(rules.match(/button:last-child\{grid-column:span (\d+)/)?.[1]||1);
   assert((keys.length-1)%columns+span<=columns,'Done would wrap away from its arrow-key position');
   window.dispatchEvent(new Event('resize'));
  }
  resize(false);
  open();press('up');at('quickType');press('A');at('quickKey0');
  key('Enter');key('ArrowRight');key(' ');assert.equal(filter.value,'AB');
  key('ArrowDown');at('quickKey8');key('Escape');at('quickType');
  resize(true);key('Enter');at('quickKey0');
  assert.deepEqual(keys.filter(b=>b.tabIndex===0).map(b=>b.id),['quickKey0']);
  press('down');at('quickKey5');press('A');assert.equal(filter.value,'ABF');
  for(let n=0;n<7;n++)press('down');
  at('quickKey40');press('A');assert.equal(filter.value,'');
  for(let n=0;n<8;n++)press('up');
  press('A');assert.equal(filter.value,'A');
  for(let n=0;n<8;n++)press('down');
  press('left');at('quickKey39');press('A');assert.equal(filter.value,'');
  press('left');press('A');assert.equal(filter.value,' ');
  press('right');press('A');press('right');press('right');at('quickKey41');
  key('ArrowUp');at('quickKey36');key('ArrowDown');tick(250);press('A');
  at('quickProfile-trigger');assert.equal($('quickType').getAttribute('aria-expanded'),'false');
  press('up');press('up');at('quickFilter');
  type('x'.repeat(60));press('A');press('A');assert.equal(filter.value,'x'.repeat(60));
  for(let n=0;n<9;n++)press('down');
  at('quickKey41');press('A');at('quickFilter');assert($('quickSelect').disabled);
  type('Arc🎮');press('A');at('quickKey0');
  resize(false);
  for(let n=0;n<6;n++)key('ArrowDown');
  at('quickKey41');key('ArrowUp');at('quickKey34');key('ArrowDown');
  press('left');press('left');at('quickKey39');press('A');tick(250);press('B');at('quickFilter');
  assert.equal(filter.value,'Arc');
  assert(!key('Enter',true).defaultPrevented);at('quickFilter');
  key('Escape',true);assert(dialog.open);
  key('Enter');at('quickProfile-trigger');assert.equal($('quickProfile').value,'Arcade');
  key('Escape');deliverClose();at('openQuickView');
 }

 async function previews(){
  const previews=[];
  Object.assign(env,{
   rgbSetLook:p=>previews.push(['RGB',p.brightness,p.off]),rgbInfo(){},
   screenLoad:p=>previews.push(['LCD',p.day]),releaseScreenMedia(){},screenNote(){}
  });
  for(const [button,target] of [['quickLights','rgbStudio'],['quickDesign','screenStudio']]){
   open();press('RB');press('down');
   if(button==='quickDesign'){press('down');press('down');press('down');}
   key('Home');press('A');at(button);press('A');at('quickCancel');
   press('right');press('A');await flush();
   assert(!dialog.open);at('viewHeading');
   assert($(target).open&&!$(target).closest('[hidden]'));
   assert.equal(active().textContent,button==='quickLights'?'Lighting':'LCD Display');
   deliverClose();at('viewHeading');
  }
  assert.deepEqual(previews,[['RGB',0,true],['LCD',0]]);
  assert.deepEqual(saves,[]);
 }

 async function focus(){
  open();
  // One movement per stick excursion, including a partial return to centre.
  sample();pad.axes[1]=0.9;sample();at('quickSelect');
  pad.axes[1]=0.4;sample();pad.axes[1]=1;sample();at('quickSelect');
  pad.axes[1]=0;sample();pad.axes[1]=-1;sample();at('quickProfile-trigger');
  pad.axes[1]=0;
  for(const interrupt of [
   ()=>{window.dispatchEvent(new Event('blur'));window.dispatchEvent(new Event('focus'));},
   ()=>{hidden(true);hidden(false);},
   ()=>active().dispatchEvent(Object.assign(new Event('focusout',{bubbles:true}),{relatedTarget:$('openSettings')})),
   ()=>{window.dispatchEvent(new Event('gamepaddisconnected'));window.dispatchEvent(new Event('gamepadconnected'));}
  ]){
   review();sample();interrupt();sample('A');await flush();
   assert.deepEqual(saves,[],'Held A must not confirm across an interruption between polls');
   at('quickConfirm');press('B');at('quickAutomatic');
  }
  sample();focused=false;const before=reads;sample('RB');
  assert.equal(reads,before);focused=true;sample('RB');at('quickAutomatic');
  sample();hidden(true);sample('RB');hidden(false);sample('RB');at('quickAutomatic');
  press('RB');at('quickRGB-trigger');
  sample();$('openSettings').focus();const outside=reads;
  sample('RB');at('openSettings');assert.equal(reads,outside);
  $('quickRGB-trigger').focus();sample('RB');at('quickRGB-trigger');
  sample();pad.connected=false;sample('RB');assert(!$('quickKeyHint').hidden);
  pad.connected=true;sample('RB');at('quickRGB-trigger');
  press('RB');at('quickHealthOpen');
  env.navigator.getGamepads=()=>{throw Error('unavailable');};
  sample();assert(!$('quickKeyHint').hidden&&$('quickPadHint').hidden);
  key('PageDown');at('quickProfile-trigger');key('Escape');deliverClose();
 }

 function refresh(){
  open();key('Enter');
  const profiles=gameState.profiles;
  gameState.profiles={};tick(1000);tick(250);
  at('quickFilter');assert($('quickSelect').disabled);
  assert.equal($('quickProfile-trigger').getAttribute('aria-expanded'),'false');
  type('Arc');gameState.profiles=profiles;tick(1000);tick(250);at('quickFilter');
  key('Enter');at('quickProfile-trigger');assert.equal($('quickProfile').value,'Arcade');
  press('down');at('quickSelect');env.lcdDraftFields.add('brightness');tick(1000);
  at('quickProfilesTab');press('down');at('quickFilter');
  press('down');press('down');press('down');at('quickAutomatic');
  env.busy=true;tick(1000);at('quickProfilesTab');
  press('RB');at('quickRGB-trigger');
  env.busy=false;tick(1000);at('quickRGB-trigger');
  press('B');deliverClose();at('openQuickView');assert.deepEqual(saves,[]);
 }

 async function switching(){
  $('automationStudio').open=true;
  evaluate('renderAutomation()');
  assert.equal($('switchGaming').value,'Arcade');
  assert.equal($('switchBadge').textContent,'Manual');
  open();review();key('Escape');at('quickAutomatic');assert.deepEqual(saves,[]);
  const save=env.saveGameState;
  let finish;
  env.saveGameState=next=>new Promise(resolve=>{finish=()=>resolve(save(next));});
  review();press('A');tick(1000);
  assert($('quickConfirm').disabled&&$('quickAutomatic').disabled);
  press('A');press('B');key('Escape');assert(dialog.open);
  finish();await flush();at('quickAutomatic');env.saveGameState=save;
  assert.deepEqual(saves,[true]);
  assert.match($('quickAutomatic').textContent,/switching off/);
  filter.focus();type('nig');
  for(const [active,trigger,label,hint] of [
   ['Desk','desktop','Desktop',false],['Arcade','gamescope','Gamescope session',true],
   ['Night','game','Steam game',true],['Desk','desktop','Desktop',false]
  ]){
   Object.assign(gameState,{active,trigger,gamescope_session:hint});
   evaluate('renderAutomation()');
   tick(1000);tick(250);
   const status=$('switchSession').textContent;
   assert(status.startsWith(hint?'Gamescope session detected.':'No Gamescope session hint.'));
   assert(status.includes('This cannot confirm Gaming Mode.'));
   assert.equal($('switchBadge').textContent,'Automatic');
   assert($('quickActive').textContent.includes(active+' · '+label));
   assert.equal(filter.value,'nig');at('quickFilter');
  }
  review();gameState.profile_revision++;press('A');await flush();
  assert.deepEqual(saves,[true]);assert.match($('quickNote').textContent,/changed/);
  $('gameProfileStatus').textContent='Save failed';env.saveGameState=async()=>false;
  review();press('A');await flush();at('quickAutomatic');
  assert.equal($('quickNote').textContent,'Save failed');assert(gameState.enabled);
  env.saveGameState=save;
  review();press('A');await flush();at('quickAutomatic');assert.deepEqual(saves,[true,false]);
  evaluate('renderAutomation()');assert.equal($('switchBadge').textContent,'Manual');
  assert.match($('quickAutomatic').textContent,/switching on/);
  review();env.busy=true;tick(1000);press('B');
  at('quickProfilesTab');
  assert.deepEqual(saves,[true,false]);
 }

 function reopen(){
  open();press('B');at('openQuickView');
  open();assert.equal(count(80),1);assert.equal(count(1000),1);
  sample('RB');at('quickProfile-trigger');
  review();deliverClose();at('quickConfirm');
  assert.equal(count(80),1);assert.equal(count(1000),1);
  press('B');at('quickAutomatic');assert.deepEqual(saves,[]);
  press('RB');at('quickRGB-trigger');
  assert.equal(count(80),1,'Old close stopped current pad polling');
  press('B');deliverClose();at('openQuickView');
  assert.equal(count(80),0);assert.equal(count(1000),0);
 }
 await {navigation,typing,previews,focus,refresh,switching,reopen}[scenario]();
};
