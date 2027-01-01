// Only used by qa/test_demo_ui.py. No browser APIs are forwarded to a real device.
// Support the interface's selectors and control state, without simulating layout.
'use strict';
const assert=require('node:assert/strict');
const vm=require('node:vm');
const input=require('node:readline').createInterface({input:process.stdin});
const camel=name=>name.replace(/-([a-z])/g,(_,c)=>c.toUpperCase());
const flags=['checked','selected','disabled','hidden','open','multiple','readOnly','required'];
let document;

function matches(el,query,scope){
 if(!el||el.tagName==='#TEXT')return false;
 return query.split(',').some(part=>{
  let key=part.trim();
  if(key===':scope')return el===scope;
  if(key===':hover')return false;
  if(key===':focus-visible')return document.activeElement===el&&el.focusVisible!==false;
  if(key.includes(' > ')){
   const i=key.lastIndexOf(' > ');
   return matches(el,key.slice(i+3),scope)&&matches(el.parentElement,key.slice(0,i),scope);
  }
  if(key.includes(' ')){
   const i=key.lastIndexOf(' ');
   return matches(el,key.slice(i+1),scope)&&!!el.parentElement?.closest(key.slice(0,i));
  }
  const tag=key.match(/^[a-z0-9]+/i)?.[0];
  if(tag&&el.tagName!==tag.toUpperCase())return false;
  const id=key.match(/#([a-zA-Z0-9_-]+)/)?.[1];
  if(id&&el.id!==id)return false;
  const cls=key.match(/\.([a-zA-Z0-9_-]+)/)?.[1];
  if(cls&&!el.classList.contains(cls))return false;
  if((key.includes(':enabled')||key.includes(':not(:disabled)'))&&el.disabled)return false;
  if(key.includes(':checked')&&!el.checked)return false;
  for(const [,name,want] of key.matchAll(/\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]/g)){
   const value=el.getAttribute(name);
   if(want===undefined?value===null:String(value)!==want)return false;
  }
  return true;
 });
}

class Element {
 constructor(tag,attrs={}){
  this.tagName=tag.toUpperCase();this.attributes={};this.className='';this.id='';
  this.parentElement=null;this.childNodes=[];this.dataset={};this.listeners={};this.files=[];
  this.style={setProperty(k,v){this[k]=v;},removeProperty(k){delete this[k];}};
  this.classList={
   contains:k=>this.className.split(/\s+/).includes(k),
   add:(...keys)=>{for(const k of keys)this.classList.toggle(k,true);},
   remove:(...keys)=>{for(const k of keys)this.classList.toggle(k,false);},
   toggle:(k,on=!this.classList.contains(k))=>{
    const list=new Set(this.className.split(/\s+/).filter(Boolean));
    if(on)list.add(k);else list.delete(k);
    this.className=[...list].join(' ');return on;
   }
  };
  for(const k of flags)this[k]=false;
  for(const [key,value] of Object.entries(attrs))this.setAttribute(key,value??'');
  this.scrollTop=0;
 }
 setAttribute(key,value){
  this.attributes[key]=String(value);
  if(key.startsWith('data-'))this.dataset[camel(key.slice(5))]=String(value);
  else if(flags.includes(key))this[key]=true;
  else if(key==='class')this.className=String(value);
  else if(['id','min','max','type','value','size','width','height','title'].includes(key))this[key]=String(value);
 }
 getAttribute(key){
  if(key.startsWith('data-'))return this.dataset[camel(key.slice(5))]??null;
  if(flags.includes(key))return this[key]?'':null;
  return this.attributes[key]??null;
 }
 hasAttribute(k){return this.getAttribute(k)!==null;}
 removeAttribute(k){delete this.attributes[k];if(flags.includes(k))this[k]=false;}
 get innerText(){return this.textContent;}
 get textContent(){return this.text??this.childNodes.map(x=>x.textContent).join('');}
 set textContent(value){this.replaceChildren(String(value??''));}
 get children(){return this.childNodes.filter(n=>n.tagName!=='#TEXT');}
 get firstChild(){return this.childNodes[0]||null;}
 get lastChild(){return this.childNodes.at(-1)||null;}
 get firstElementChild(){return this.children[0]||null;}
 get parentNode(){return this.parentElement;}
 get isConnected(){return this===document||!!this.parentElement?.isConnected;}
 get labels(){
  const parent=this.closest('label');
  return parent?[parent]:document.querySelectorAll('label').filter(l=>l.attributes.for===this.id);
 }
 get label(){return this.attributes.label??this.textContent;}
 get options(){return this.querySelectorAll('option');}
 get selectedIndex(){
  const opts=this.options;
  const i=opts.findIndex(el=>el.selected);
  return i<0&&!this.multiple&&!this.noneSelected&&opts.length?0:i;
 }
 set selectedIndex(value){
  this.options.forEach((n,i)=>n.selected=i===Number(value));this.noneSelected=Number(value)<0;
 }
 get selectedOptions(){return this.options.filter((x,i)=>x.selected||!this.multiple&&i===this.selectedIndex);}
 get value(){
  if(this.tagName==='SELECT')return this.options[this.selectedIndex]?.value??'';
  return this.rawValue??(this.tagName==='OPTION'?this.textContent:'');
 }
 set value(value){
  if(this.tagName==='SELECT')this.selectedIndex=this.options.findIndex(el=>el.value===String(value));
  else this.rawValue=String(value);
 }
 get valueAsNumber(){return this.value===''?NaN:Number(this.value);}
 get validity(){
  const n=this.valueAsNumber;
  return {valid:this.value===''?!this.required:
   this.type!=='number'||Number.isFinite(n)&&n>=Number(this.min??-Infinity)&&n<=Number(this.max??Infinity)};
 }
 remove(){
  if(this.parentElement)this.parentElement.childNodes=this.parentElement.childNodes.filter(el=>el!==this);
  this.parentElement=null;
 }
 insertBefore(child,ref){
  if(typeof child!=='object')child=textNode(child);
  if(child.tagName==='#FRAGMENT'){for(const n of child.childNodes.slice())this.insertBefore(n,ref);return;}
  if(child===ref)return;
  child.remove();child.parentElement=this;
  if(ref)this.childNodes.splice(this.childNodes.indexOf(ref),0,child);
  else this.childNodes.push(child);
 }
 before(child){this.parentElement.insertBefore(child,this);}
 append(...items){for(const n of items)this.insertBefore(n,null);}
 appendChild(n){this.append(n);return n;}
 add(n){this.append(n);}
 prepend(...items){for(const child of items.reverse())this.insertBefore(child,this.firstChild);}
 replaceChildren(...items){
  for(const child of this.childNodes)child.parentElement=null;
  this.childNodes=[];this.noneSelected=false;this.append(...items);
 }
 cloneNode(deep){
  const copy=new Element(this.tagName,this.attributes);copy.text=this.text;
  if(deep)for(const item of this.childNodes)copy.append(item.cloneNode(true));
  return copy;
 }
 matches(query){return matches(this,query,this);}
 closest(query){
  for(let el=this;el;el=el.parentElement)if(el.matches(query))return el;
  return null;
 }
 contains(other){for(let node=other;node;node=node.parentElement)if(node===this)return true;return false;}
 querySelectorAll(query){
  const result=[];
  const visit=parent=>{for(const child of parent.children){if(matches(child,query,this))result.push(child);visit(child);}};
  visit(this);return result;
 }
 querySelector(query){return this.querySelectorAll(query)[0]||null;}
 addEventListener(type,callback){(this.listeners[type]??=[]).push(callback);}
 removeEventListener(type,callback){this.listeners[type]=(this.listeners[type]||[]).filter(f=>f!==callback);}
 dispatchEvent(event){
  if(!event.target)Object.defineProperty(event,'target',{value:this});
  for(let el=this;el;el=event.bubbles&&!event.cancelBubble?el.parentElement:null){
   el['on'+event.type]?.(event);
   for(const cb of el.listeners[event.type]||[])cb.call(el,event);
  }
  return !event.defaultPrevented;
 }
 click(){
  if(this.disabled)return;
  this.dispatchEvent(new Event('click',{bubbles:true,cancelable:true}));
 }
 focus(){if(!this.disabled){document.activeElement=this;this.dispatchEvent(new Event('focus'));}}
 blur(){document.activeElement=document.body;}
 showModal(){this.open=true;}
 close(){this.open=false;this.dispatchEvent(new Event('close'));}
 scrollIntoView(){}
 getClientRects(){return this.closest('[hidden]')?[]:[{}];}
 getBoundingClientRect(){return {left:50,top:20,right:340,bottom:50,width:290,height:30};}
 getContext(){return canvas;}
}
const canvas=new Proxy({measureText:s=>({width:s.length*10})},{get:(t,k)=>t[k]??(()=>{})});
function textNode(data){const e=new Element('#text');e.text=String(data);return e;}
function build(node){
 if(typeof node==='string')return textNode(node);
 const e=new Element(node[0],node[1]);
 for(const child of node[2])e.append(build(child));
 return e;
}
class Option extends Element {
 constructor(text,value,defaultSelected,selected){
  super('option');this.textContent=text;
  if(value!==undefined)this.value=value;
  this.selected=!!selected;
 }
}

const requests=[],replies=[],intervals=[];
function fetch(path,{headers,body}){
 const data=body?JSON.parse(body):undefined;
 const request={path,headers,data};
 requests.push(request);
 return new Promise(resolve=>{
  replies.push(j=>resolve({ok:true,json:async()=>j}));
  process.stdout.write(JSON.stringify(request)+'\n');
 });
}
function quit(error){
 if(error){console.error(String(error.stack||error).split('\n').map(l=>l.slice(0,240)).slice(0,10).join('\n'));process.exitCode=1;}
 input.close();process.stdin.destroy();
}
process.on('unhandledRejection',quit);
async function run({tree,script,css,dashboardOnly,quickViewTest,statusTest}){
 document=build(['#root',{},tree]);
 document.body=document.querySelector('body');document.activeElement=document.body;
 document.visibilityState='visible';document.hidden=false;document.hasFocus=()=>true;
 document.createTextNode=textNode;document.createElement=t=>new Element(t);
 document.createElementNS=(_,t)=>new Element(t);document.createDocumentFragment=()=>new Element('#fragment');
 let cache=new Map();
 document.getElementById=id=>{
  if(!cache.get(id)?.isConnected){
   const find=el=>{if(el.id===id)return el;for(const child of el.childNodes){const found=find(child);if(found)return found;}};
   cache.set(id,find(document));
  }
  return cache.get(id)||null;
 };
 const env=vm.createContext({
  fetch,document,window:new Element('window'),location:{hash:'#fixture'},navigator:{},crypto,Option,Event,
  AbortController,URL,Blob,TextEncoder,TextDecoder,btoa,atob,performance,console:{log:console.error,warn:console.error,error:console.error},
  confirm:()=>false,innerWidth:1280,innerHeight:800,
  setTimeout:()=>1,clearTimeout(){},clearInterval(){},setInterval:fn=>intervals.push(fn),
  MutationObserver:class{observe(){}disconnect(){}},requestAnimationFrame:f=>f(),
  getComputedStyle:el=>({display:el.hidden?'none':'block',gridTemplateColumns:'10px 10px 10px'})
 });
 const evaluate=code=>vm.runInContext(code,env,{filename:'interface.html',timeout:3000});
 if(dashboardOnly||quickViewTest||statusTest){
  env.fetch=()=>assert.fail('Unexpected request from DOM fixture');
  if(statusTest)return require('./status_ui.cjs')(env,evaluate,script,statusTest);
  if(quickViewTest)return require('./quick_view.cjs')(env,evaluate,script,css,quickViewTest);
  return require('./dashboard_keyboard.cjs')(env,evaluate,script);
 }
 const until=async (code,reason)=>{
  const deadline=Date.now()+7000;
  while(!evaluate(code)){
   if(Date.now()>deadline)throw Error(reason+' · '+evaluate("[$('message').textContent,$('wizardStatus').textContent,$('status').textContent]"));
   await new Promise(resolve=>setTimeout(resolve,12));
  }
 };
 evaluate(script);
 await until("$('setupWizard').open&&wizardLaunch&&!setupBusy&&!busy",'Welcome did not open');
 assert.equal(evaluate('demo&&homeLoaded&&gameProfilesLoaded&&controlPrefsReady'),true);
 const $=document.getElementById;
 const click=id=>{assert(!$(id).disabled,id+' disabled');$(id).click();};
 const change=(id,value)=>{$(id).value=value;$(id).dispatchEvent(new Event('change',{bubbles:true}));};
 const toggle=(id,checked)=>{$(id).checked=checked;$(id).dispatchEvent(new Event('change',{bubbles:true}));};
 assert.equal($('wizardProgress').value,'1');
 for(let i=1;i<=11;i++){
  assert.equal($('wizardStepCount').textContent,'Step '+i+' of 11');
  if(i===9){toggle('wizardCreate',true);$('wizardNewName').value='Desk';}
  click('wizardNext');
 }
 await until("!$('setupWizard').open&&!wizardWorking",'Setup did not finish');
 assert.equal($('setupCompleted').checked,true);
 assert.equal(evaluate("Object.hasOwn(gameState.profiles,'Desk')&&!gameState.enabled"),true);
 await evaluate('pollExtras()');
 evaluate('renderHomeReadings();renderHomeStatus()');
 assert.match($('homeFresh').textContent,/Demo/);
 assert.match($('homeStats').textContent,/Average/);
 assert.equal(evaluate('!!latestMonitoring()'),true);
 assert($('dashboardPage').hidden);
 assert($('homeTools').hidden);
 click('homeCustomize');
 assert(!$('homeTools').hidden);
 click('homeCompact');click('homeArrange');
 $('homeWidgets').querySelector('.home-down').click();
 change('homeRefresh','2000');
 await evaluate('workspaceSaving');
 assert.equal(evaluate('workspaceState.settings.dashboard.view'),'compact');
 assert.equal(evaluate('workspaceState.settings.dashboard.order[0]'),'history');
 click('homeArrange');
 for(const id of ['showHealth','showMonitoring','showDashboard'])click(id);
 const before=requests.length;
 click('homeCooling');
 assert($('homeOverview').hidden&&!$('dashboardPage').hidden);
 assert.equal($('showCooling').getAttribute('aria-pressed'),'true');
 click('modeCurve');
 assert($('curveStudio').open&&!$('curveStudio').hidden&&$('rgbStudio').hidden);
 change('planPreset','performance');
 assert.equal($('planGraph').querySelectorAll('[role=slider]').length,4);
 $('planName').value='Case preview';
 await $('planSave').onclick();
 assert.match($('planStatus').textContent,/Preview saved/);
 click('planNew');change('planSelect','0');
 assert.equal($('planName').value,'Case preview');
 click('showDashboard');click('homeLighting');
 assert($('rgbStudio').open&&$('curveStudio').hidden&&$('dashboardPage').hidden);
 click('rgbReadyAll');assert($('rgbNodes').children.length);
 assert(evaluate('rgbChosen.size')>0);
 $('rgbGroupName').value='Desk lights';
 await $('rgbGroupSave').onclick();assert.match($('rgbStatus').textContent,/saved/);
 click('rgbNone');change('rgbGroup','Desk lights');
 assert(evaluate('rgbChosen.size')>0);
 $('rgbName').value='Reading';toggle('rgbStar',true);
 $('rgbColour').value='#33dd88';click('rgbAddColour');
 await $('rgbPresetSave').onclick();assert.match($('rgbStatus').textContent,/saved/);
 assert.equal(evaluate("rgbLibrary.favourites.includes('Reading')"),true);
 const refused=[];
 env.confirm=message=>{refused.push(message);return false;};
 await $('rgbApply').onclick();
 assert.match(refused.at(-1)||'',/Apply lighting/);
 click('showDashboard');click('homeKraken');click('modeDesign');
 assert($('screenStudio').open&&$('rgbStudio').hidden);
 change('screenTemplate','dual');click('screenRedraw');
 assert.match($('screenCaption').textContent,/Demo/);
 $('screenName').value='Pair';await $('screenSave').onclick();
 assert.equal($('screenLibrary').value,'Pair');
 change('screenProfile','Desk');await $('screenLink').onclick();
 assert.equal(evaluate('screenLibrary.links.Desk'),'Pair');
 evaluate("openStudio('automationStudio');renderAutomation(true)");
 change('switchExample','Cinema');await $('switchCreate').onclick();
 assert.equal(evaluate('!!gameState.profiles.Cinema&&!gameState.enabled'),true);
 change('switchGaming','Desk');change('switchResume','Cinema');
 await $('switchSave').onclick();
 assert.equal(evaluate('gameState.automation.gamescope'),'Desk');
 assert.equal(evaluate('gameState.automation.resume'),'Cinema');
 click('showHealth');await until('!minuteState.busy','History busy');
 await $('timelineReload').onclick();change('timelineDays','1');click('timelineSave');
 assert.equal(evaluate('minuteState.days'),0);
 env.confirm=message=>/Keep local minute averages/.test(message);
 click('timelineSave');await until('!minuteState.busy','Could not enable timeline');
 assert.equal(evaluate('minuteState.days'),1);
 const samples=()=>requests.filter(q=>q.data?.operation==='health_timeline'&&q.data.action==='sample').length;
 const sampleCount=samples();
 evaluate(`{
  const row=healthTrends.window.at(-1);
  if(!row)throw Error('Missing demo sensor window');
  const since=minuteState.since;
  healthTrends.window=Array.from({length:21},(_,i)=>({...row,t:since-60+3*i,cpu:40}));
  observeTimeline(healthTrends.window.at(-1));
 }`);
 assert.equal(samples(),sampleCount);
 evaluate(`{
  const row=healthTrends.window.at(-1);
  healthTrends.window=Array.from({length:21},(_,i)=>({...row,t:minuteState.since+3*i}));
  observeTimeline(healthTrends.window.at(-1));
 }`);
 await until('!minuteState.busy','Could not record a consented minute');
 assert.equal(samples(),sampleCount+1);
 assert.equal(evaluate('minuteState.rows.length'),1);
 env.confirm=message=>/Delete saved minute averages/.test(message);
 click('timelineClear');await until('!minuteState.busy','Could not clear timeline');
 assert.equal(evaluate('minuteState.days'),0);
 env.confirm=()=>false;
 click('openQuickView');click('quickStudioTab');click('quickHealthTab');click('quickProfilesTab');
 evaluate("quickNav('next');quickNav('previous')");
 assert.equal(evaluate('quickTabIndex'),0);
 click('quickType');click('quickKey0');assert.equal($('quickFilter').value,'A');
 evaluate('quickBack();quickBack()');
 assert.equal($('quickView').open,false);
 for(const fn of intervals.slice())await fn();
 await until('!gameProfileBusy&&!profilePatchPending&&!controlPrefsWriting','Unfinished edit');
 const changes=requests.slice(before).filter(q=>q.data);
 for(const {path,data} of changes){
  if(path==='/api/action')assert(['control_preferences','dashboard_ui_preferences'].includes(data.action),data.action);
  else if(path==='/api/reliability'&&data.operation==='thermal_lighting')assert.equal(data.settings.operation,'status');
  else if(path==='/api/reliability')assert(['settings_save','health_timeline'].includes(data.operation),data.operation);
  else if(path==='/api/profiles')assert(['add_example','edit_rules'].includes(data.operation),data.operation);
  else assert.fail('Unexpected request during preview '+path);
 }
 // Full inventory supersedes an in-flight limited preview. A fresh preview can be saved.
 await Promise.all([$('diagnosticRead').onclick(),$('inventoryRead').onclick()]);
 assert.equal($('diagnosticSave').disabled,true);
 assert.equal(evaluate('latestDiagnostic'),null);
 assert.match($('diagnosticStatus').textContent,/Full local inventory/);
 await $('diagnosticRead').onclick();
 assert.equal($('diagnosticSave').disabled,false);
 const reviewed=JSON.parse($('inventoryText').textContent);
 await $('diagnosticSave').onclick();
 const saves=requests.filter(q=>q.data?.operation==='diagnostic_save');
 assert.equal(saves.length,1);
 assert.deepEqual(JSON.parse(JSON.stringify(saves[0].data.reviewed)),reviewed);
 assert.match($('diagnosticStatus').textContent,/Saved locally/);
 // The profile form and the display preference can both retain older values
 // across a poll. A second window saves directly through the same handler.
 evaluate("openStudio('automationStudio');renderAutomation(true)");
 change('switchProfile','Cinema');
 change('switchLevel','12');
 evaluate("openSettings('profiles');openProfileEditor('Cinema')");
 assert.equal($('profileEditor').hidden,false);
 await evaluate("api('/api/profiles',{operation:'edit_presentation',revision:gameState.profile_revision,name:'Cinema',presentation:{template:'classic',brightness:32,monitoring:'normal'}})");
 await evaluate('refreshGameProfiles()');
 assert.equal(evaluate('gameState.profiles.Cinema.presentation.brightness'),32);
 const afterEdit=requests.length;
 await $('gameProfileSave').onclick();
 assert.equal($('profileEditor').hidden,false);
 assert.match($('profileEditStatus').textContent,/changed/i);
 click('profileEditCancel');
 evaluate("openStudio('automationStudio');renderAutomation(false)");
 assert.equal($('switchLevel').value,'12');
 await $('switchPresentation').onclick();
 assert.match($('switchEditStatus').textContent,/changed/i);
 assert.equal($('switchRestore').hidden,false);
 for(const {path,data} of requests.slice(afterEdit)){
  if(path==='/api/profiles')assert(!data,'A stale editor submitted an edit');
  if(path==='/api/action')assert(['control_preferences','dashboard_ui_preferences'].includes(data.action),data.action);
 }
 env.confirm=()=>true;
 click('switchRestore');
 assert.equal($('switchLevel').value,'32');
 assert.equal($('switchRestore').hidden,true);
 change('switchLevel','18');
 await $('switchPresentation').onclick();
 assert.equal(evaluate('gameState.profiles.Cinema.presentation.brightness'),18);
 evaluate("openSettings('profiles');openProfileEditor('Cinema')");
 change('profileEditBrightness','27');
 await $('gameProfileSave').onclick();
 assert.equal($('profileEditor').hidden,true,$('profileEditStatus').textContent);
 const saved=await evaluate("api('/api/profile-status')");
 assert.equal(saved.profiles.Cinema.presentation.brightness,18);
 assert.equal(saved.profiles.Cinema.brightness,27);
 for(const {path,data} of requests.slice(afterEdit))if(path==='/api/action'){
  assert(['control_preferences','dashboard_ui_preferences'].includes(data.action),data.action);
 }
 await until('!busy','Pending controller request');
 while(replies.length)await new Promise(resolve=>setTimeout(resolve,8));
}
let started=false;
input.on('line',line=>{
 if(started)replies.shift()(JSON.parse(line));
 else{started=true;run(JSON.parse(line)).then(()=>quit(),quit);}
});
