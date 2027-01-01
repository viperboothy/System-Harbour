// Real dashboard markup and handlers, with Tab and layout modelled here.
// No startup code, timers, backend or browser. Geometry is in CSS pixels.
'use strict';
const assert=require('node:assert/strict');

module.exports=function dashboardKeyboard(env,evaluate,script){
 const {document,window}=env,$=document.getElementById;
 const section=(start,stop)=>{
  const a=script.indexOf(start),b=script.indexOf(stop,a);
  assert(a>=0&&b>a,start);
  return script.slice(a,b);
 };
 const frames=[],samples=[];
 const fixedTime=1800000000;
 Object.assign(env,{$,requestAnimationFrame:f=>frames.push(f),dashboardUserChanges:new WeakSet(),
  Date:class extends Date{static now(){return fixedTime*1000;}},
  loadReliabilitySettings(){},syncSettingsProfileSelect(){},loadVersionChanges(){},
  renderHealth(){},renderDashboard(){},renderMonitoring(){},renderOverviewNotifications(){},
  demo:true,telemetryTransportFailed:false,latestMonitoring:()=>samples.at(-1),monitoringHistory:samples,
  liveEnabled:false,krakenFound:false,viewRefresh:()=>1000});
 evaluate(section('const settingsWindow=', 'function returnToGPUControls('));
 evaluate(section('function switchMainPage(', 'const setupPages='));
 evaluate(section('function appSelectName(', 'function authorisationReason('));
 evaluate(section('/* Begin overview */','/* End overview */'));
 evaluate('renderHomeReadings()');
 // The fixture has no MutationObserver. Refresh the newly populated metric list.
 document.dispatchEvent(new Event('visibilitychange'));
 // The fixture has no native Tab, Enter or Space defaults. Compute stops
 // from the current DOM so reordering, filtering and disabled states matter.
 const flush=()=>{for(const f of frames.splice(0))f();};
 const active=()=>document.activeElement;
 const stops=root=>root.querySelectorAll('button,select,input,textarea,summary,a[href],[tabindex]').filter(el=>{
  if(el.disabled||el.type==='hidden'||el.closest('[hidden],.adaptive-hidden'))return false;
  if(el.tabIndex<0||Number(el.getAttribute('tabindex'))<0)return false;
  for(let p=el.parentElement;p&&p!==root;p=p.parentElement){
   if(p.tagName==='DETAILS'&&!p.open&&p.firstElementChild!==el)return false;
   if(p.tagName==='DIALOG'&&!p.open)return false;
  }
  return true;
 });
 const press=(key,root)=>{
  const el=active(),e=new Event('keydown',{bubbles:true,cancelable:true});
  Object.assign(e,{key:key==='Shift+Tab'?'Tab':key,shiftKey:key==='Shift+Tab'});
  if(el.dispatchEvent(e)){
   if(e.key==='Tab'){
    const order=stops(root),index=order.indexOf(el);
    assert(index>=0,'Unexpected focus on '+(el.id||el.textContent));
    const next=order[index+(e.shiftKey?-1:1)];
    assert(next,'No next stop after '+el.id);
    next.focus();
   }else if(key==='Enter'||key===' ')el.click();
  }
  flush();
  return active();
 };
 const resize=(width,height)=>{
  env.innerWidth=width;env.innerHeight=height;
  window.dispatchEvent(new Event('resize'));flush();
 };
 const overview=$('homeOverview'),widgets=$('homeWidgets');
 const tab=()=>press('Tab',overview),back=()=>press('Shift+Tab',overview);
 const trigger=id=>$(id+'-trigger');
 const cards=[...$('homeMetrics').children];

 function checkPageNavigation(){
  const combos=[['homeRefresh','Dashboard refresh'],['homeProfile','Profile to review'],
   ['homeMetric','Reading to chart'],['homeMinutes','Dashboard history range']];
  for(const [id,name] of combos){
   assert.equal(trigger(id).getAttribute('aria-label'),name);
   assert.equal($(id).getAttribute('aria-hidden'),'true');
   assert.equal($(id).tabIndex,-1);
  }
  assert.deepEqual(cards.map(card=>card.firstChild.textContent),
   ['CPU','GPU','Coolant','Pump','RAM','GPU fan','Radiator']);
  assert.equal($('homeChart').getAttribute('aria-labelledby'),'homeStats');
  assert.match($('homeStats').textContent,/CPU.*No samples/);
  const healthName=()=>{
   const ids=$('homeHealth').getAttribute('aria-labelledby');
   return ids?ids.split(' ').map(id=>$(id).textContent).join(' '):$('homeHealth').textContent;
  };
  for(const status of ['Waiting for readings','Demo · 2 require attention · 0 not verified']){
   $('homeStatus').textContent=status;
   assert(healthName().includes(status)&&healthName().includes('System health'),
    'Health shortcut must name the destination and the current status');
  }
  const main=document.querySelector('main');
  const nav=['showMonitoring','showCooling','showLighting','showDisplay','showProfiles','showHealth',
   'openSettings','railToggle','openQuickView','showNotifications','homeHealth'];
  $('showDashboard').focus();
  for(const id of nav)assert.equal(press('Tab',main).id,id);
  press('Enter');assert(active()===$('showHealth'));
  assert(overview.hidden&&!$('healthPage').hidden);
  resize(320,640);
  for(const id of nav.slice(0,5).reverse())assert.equal(press('Shift+Tab',main).id,id);
  press(' ');
  assert(overview.hidden&&!$('monitorPage').hidden);
  assert(press('Shift+Tab',main)===$('showDashboard'));press('Enter');
  assert(!overview.hidden&&$('monitorPage').hidden&&$('healthPage').hidden);
  for(const id of nav)assert.equal(press('Tab',main).id,id);
  resize(1280,800);
  assert.equal(press('Tab',main).id,'homeCustomize');
  assert.equal(cards.filter(c=>!c.hidden).length,4);
  press('Enter',main);
  assert.equal(cards.filter(c=>!c.hidden).length,7);
  for(const next of [trigger('homeRefresh'),$('homeCompact'),$('homeArrange'),trigger('homeProfile'),
    ...cards,trigger('homeMetric')])assert.equal(press('Tab',main)===next,true,'Unexpected stop before '+(next.id||next.textContent));
 }

 function checkChartSelector(){
  // The last option must stay visible as the open list loses height.
  const combo=active();
  samples.push({t:fixedTime,cpu:42,gpu:53.25,gpuSensor:'Core'});
  evaluate('renderHomeReadings()');
  assert(active()===combo);
  assert.equal(cards[0].lastChild.textContent,'42.0 °C');
  assert.equal(cards[1].firstChild.textContent,'GPU · Core');
  assert.match($('homeStats').textContent,/CPU.*1 sample.*Average 42.0.*°C/);
  let top=125;
  combo.getBoundingClientRect=()=>({left:120.5,top,bottom:top+44,width:193.25});
  combo.scrollIntoView=({block})=>{
   assert.equal(block,'nearest');
   top=Math.max(0,Math.min(top,env.innerHeight-44));
  };
  press('End');
  const menu=$(combo.getAttribute('aria-controls'));
  assert.equal(menu.getAttribute('aria-label'),'Reading to chart');
  const rows=menu.querySelectorAll('[role=option]');
  function sizeRows(height){
   for(const [i,row] of rows.entries()){row.offsetTop=4+i*height;row.offsetHeight=height;}
   menu.scrollHeight=rows.length*height+8;
  }
  sizeRows(40);
  Object.defineProperty(menu,'clientHeight',{get:()=>parseFloat(menu.style.maxHeight)-2});
  press('Home');press('End');
  const last=rows.at(-1);
  const visible=()=>last.offsetTop>=menu.scrollTop&&last.offsetTop+last.offsetHeight<=menu.scrollTop+menu.clientHeight;
  assert(visible());
  // Effective viewports for a 1280 × 800 window at 125–400% zoom,
  // plus taller options and a trigger pushed down by wrapping content.
  const sizes=[1.25,1.5,2,4,1].map(s=>[Math.floor(1280/s),Math.floor(800/s)]);
  for(const [w,h] of [...sizes,[375,640],[320,280]]){
   if(w===375)sizeRows(64);
   if(w===320&&h===280)top=500;
   resize(w,h);
   assert(active()===combo);
   assert(top>=0&&top+44<=h,'Focused selector moved outside the viewport');
   assert.equal(combo.getAttribute('aria-activedescendant'),last.id);
   assert(visible(),'Keyboard highlight scrolled out of the resized list at '+w+'×'+h);
   assert(parseFloat(menu.style.left)>=6&&parseFloat(menu.style.left)+parseFloat(menu.style.width)<=w-6);
   assert(parseFloat(menu.style.top)>=6&&parseFloat(menu.style.top)+parseFloat(menu.style.maxHeight)<=h-6);
  }
  press('Escape');
  assert.equal($('homeMetric').value,'cpu');
  assert.equal(combo.hasAttribute('aria-activedescendant'),false);
  press('ArrowDown');press('Enter');
  assert.equal($('homeMetric').value,'gpu');
  assert.equal(cards[1].getAttribute('aria-pressed'),'true');
  assert.match($('homeStats').textContent,/GPU.*1 sample.*Average 53.3.*°C/);
  press('End');assert(tab()===trigger('homeMinutes'));assert(back()===combo);
  assert.equal(combo.getAttribute('aria-expanded'),'false');
  assert.equal($('homeMetric').value,'gpu');
  press('End');
  overview.hidden=true;resize(375,640);
  assert.equal(combo.getAttribute('aria-expanded'),'false');
  assert(!combo.hasAttribute('aria-controls')&&!combo.hasAttribute('aria-activedescendant'));
  assert.equal($('homeMetric').value,'gpu');
  overview.hidden=false;combo.focus();
  for(const id of ['homeMinutes-trigger','homeCooling','homeLighting','homeKraken','homeHardware','homeCount']){
   assert.equal(tab().id,id);
  }
 }

 function checkWidgetMoves(){
  // Arrange by keyboard. A second Enter should keep moving the same widget
  // down, unless the first move reached the end and disabled that direction.
  $('homeCompact').focus();press(' ');
  assert(overview.classList.contains('compact'));
  assert(tab()===$('homeArrange'));press('Enter');resize(320,640);
  assert(tab()===trigger('homeProfile'));
  const reading=widgets.firstElementChild;
  const down=reading.querySelector('.home-down'),up=reading.querySelector('.home-up');
  assert(tab()===down);assert.equal(down.getAttribute('aria-label'),'Move Live readings down');
  // Moving a sibling before the focused button changes its position without
  // blurring it. Focusing that same button again does not reveal it.
  let scroll=0;
  const buttonTop=()=>widgets.children.indexOf(reading)*360-scroll;
  for(const button of [up,down])button.scrollIntoView=({block})=>{
   assert.equal(block,'nearest');
   if(buttonTop()<0)scroll+=buttonTop();
   else if(buttonTop()+38>env.innerHeight)scroll+=buttonTop()+38-env.innerHeight;
  };
  resize(320,280);
  for(const index of [1,2,3]){
   press('Enter');
   assert(widgets.children[index]===reading);
   assert(active()===(index===3?up:down),'Reorder reversed keyboard direction');
   assert(buttonTop()>=0&&buttonTop()+38<=env.innerHeight,'Move button outside viewport');
  }
  assert.equal(up.getAttribute('aria-label'),'Move Live readings up');
  assert.match($('homeSave').textContent,/Live readings moved to position 4/);
  for(const index of [2,1,0]){
   press(' ');
   assert(widgets.children[index]===reading&&active()===(index===0?down:up));
   assert(buttonTop()>=0&&buttonTop()+38<=env.innerHeight);
  }
  assert(back()===trigger('homeProfile'));assert(back()===$('homeArrange'));press(' ');
  assert(tab()===trigger('homeProfile')&&tab()===cards[0]);
 }

 function checkSettingsFocus(){
  // Resize with focus and selection on opposite ends of Settings. Use
  // fractional positions and enlarged text, including a short wide sidebar.
  const dialog=$('settingsWindow'),nav=dialog.querySelector('.settings-nav');
  const sidebar=dialog.querySelector('.settings-sidebar'),pane=$('settingsBody');
  const buttons=nav.querySelectorAll('[data-settings-page]');
  assert.deepEqual(buttons.map(b=>b.textContent),['General','Profiles','Dashboard','Hardware',
   'Hardware simulation','Lighting','Cooling','Display','Authorisation','Diagnostics','Updates']);
  const general=buttons[0],updates=buttons.at(-1),search=$('settingsSearch');
  const selected=()=>buttons.find(b=>b.getAttribute('aria-pressed')==='true');
  const narrow=()=>env.innerWidth<=680;
  nav.scrollLeft=0;
  nav.getBoundingClientRect=()=>({left:21,right:env.innerWidth-21});
  sidebar.getBoundingClientRect=()=>({top:64,bottom:env.innerHeight-16});
  Object.defineProperties(nav,{
   clientWidth:{get:()=>narrow()?env.innerWidth-42:180},
   scrollWidth:{get:()=>narrow()?buttons.length*136:180}
  });
  for(const [i,b] of buttons.entries()){
   b.getBoundingClientRect=()=>{
    const left=21+i*135.5-nav.scrollLeft,top=140+i*47.5-sidebar.scrollTop;
    return narrow()?{left,right:left+129.25}:{top,bottom:top+41.5};
   };
  }
  const inNav=button=>{
   const r=button.getBoundingClientRect();
   return narrow()?r.left>=21&&r.right<=env.innerWidth-21:r.top>=64&&r.bottom<=env.innerHeight-16;
  };
  resize(1280,800);
  $('openSettings').focus();press('Enter');
  assert(dialog.open);
  // Emulate the dialog's autofocus, then traverse actual markup in both directions.
  const close=$('closeSettings');assert(close.hasAttribute('autofocus'));close.focus();
  const step=(target,key='Tab')=>assert(press(key,dialog)===target,'Unexpected focus before '+target.textContent);
  step(search);
  for(const button of buttons)step(button);
  assert(selected()===general);
  pane.scrollTop=87;
  for(const [w,h] of [[320,640],[375,600],[680,480],[681,480],[1280,800],[320,640]]){
   resize(w,h);
   assert(active()===updates&&selected()===general);
   assert(inNav(updates),'Focused Updates outside Settings at '+w+'×'+h);
   assert.equal(pane.scrollTop,87);
  }
  press('Enter');assert(selected()===updates);
  for(const button of buttons.slice(0,-1).reverse()){
   step(button,'Shift+Tab');assert(inNav(button),'Focus outside strip at '+button.textContent);
  }
  resize(640,360);assert(inNav(general)&&active()===general&&selected()===updates);
  step(search,'Shift+Tab');resize(320,640);
  assert(active()===search&&inNav(updates));
  search.value='zzzzz';search.dispatchEvent(new Event('input'));flush();
  assert.match($('settingsSearchStatus').textContent,/No matching categories/);
  assert(active()===search&&buttons.every(b=>b.hidden));
  search.value='Initialize detected NZXT devices';search.dispatchEvent(new Event('input'));flush();
  assert(active()===search&&selected()===general&&inNav(general));
  step(general);
  const field=$('startupInit');
  const original=field.checked;
  step(field);
  let fieldTop=300;
  field.getBoundingClientRect=()=>({top:fieldTop,bottom:fieldTop+20});
  field.scrollIntoView=({block})=>{
   assert.equal(block,'nearest');
   fieldTop=Math.min(fieldTop,env.innerHeight-30);
  };
  resize(320,200);
  assert(field.getBoundingClientRect().bottom<=200,'Keyboard focus left below the short window');
  assert(active()===field&&field.checked===original);
  step(general,'Shift+Tab');step(search,'Shift+Tab');step(close,'Shift+Tab');press('Enter');
  assert(!dialog.open);

  // The existing shortcut path still reveals the selected category when
  // the last focus came from a pointer, without stealing focus.
  evaluate("openSettings('versions')");flush();
  updates.focusVisible=false;updates.focus();
  assert(inNav(updates));
  evaluate("openSettings('general')");flush();
  assert(active()===updates&&selected()===general&&inNav(general));
 }

 checkPageNavigation();
 checkChartSelector();
 checkWidgetMoves();
 checkSettingsFocus();
};
