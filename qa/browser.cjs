// Run with Node and Playwright. Every request is restricted to this test's demo server.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const fs=require('node:fs'), path=require('node:path'), os=require('node:os');
const {once}=require('node:events');
const {captureWriter,safeMessage}=require('./browser_files.cjs');
const home=fs.mkdtempSync(path.join(os.tmpdir(),'harbour-browser-'));
const root=path.resolve(__dirname,'..','Application Files');
const message=text=>safeMessage(text,home,path.dirname(root),process.env.SH_CAPTURE,os.homedir());
const server=spawn('python3',['-B','controller.py','--demo','--no-auth','--no-browser'],{cwd:root,env:{HOME:home,PATH:'/usr/bin:/bin',LANG:'C.UTF-8'}});
// Avoid forwarding startup links, local paths and raw backend traces to logs.
server.stderr.resume();
let browser;
const errors=[], sent=[];
async function main(){
 const save=captureWriter(process.env.SH_CAPTURE);
 const [data]=await Promise.race([once(server.stdout,'data'),once(server,'exit').then(()=>{throw Error('Demo backend stopped')})]);
 const address=data.toString().match(/http:\/\/127\.0\.0\.1:\d+\/#[-\w]+/)[0];
 browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
 const page=await browser.newPage({viewport:{width:1280,height:800}});
 page.setDefaultTimeout(6500);
 page.on('pageerror',e=>errors.push(message((e.stack||e.message).split('\n').slice(0,3).join(' '))));
 page.on('dialog',d=>d.dismiss());
 page.on('response',r=>{
  if(r.status()<400)return;
  const req=r.request(),payload=req.method()==='POST'?req.postDataJSON():{};
  const operation=payload.action||payload.operation||'';
  const keys=operation==='dashboard_ui_preferences'?Object.keys(payload.settings||{}).join(','):'';
  errors.push([new URL(r.url()).pathname,'HTTP',r.status(),operation,keys].filter(Boolean).join(' '));
 });
 await page.route('**/*',route=>{
   const req=route.request();
   if(new URL(req.url()).origin!==new URL(address).origin)return route.abort();
   if(req.method()==='POST')sent.push(req.postDataJSON());
   return route.continue();
 });
 const click=id=>page.locator('#'+id).click();
 // Exercise the same popup used by Qt and Chromium. The native sources are
 // intentionally off screen and setting their value alone skips user events.
 const choose=async(id,value)=>{
  const source=page.locator('#'+id),trigger=page.locator('#'+id+'-trigger');
  const index=await source.evaluate((el,key)=>[...el.options].findIndex(o=>o.value===key),value);
  assert.ok(index>=0,id+' is missing the requested option');
  await trigger.click();
  assert.equal(await trigger.getAttribute('aria-expanded'),'true');
  await page.locator('#'+id+'-menu-'+index).click();
  assert.equal(await source.inputValue(),value);
  assert.equal(await trigger.getAttribute('aria-expanded'),'false');
 };
 const checkAccessible=async()=>{
  const problems=await page.evaluate(()=>{
   const problems=[],ids=new Set();
   for(const e of document.querySelectorAll('[id]')){
    if(ids.has(e.id))problems.push('Duplicate '+e.id);
    ids.add(e.id);
   }
   for(const el of document.querySelectorAll('button,input,select,textarea,dialog,[role=slider]')){
    if(!el.getClientRects().length||el.getAttribute('aria-hidden')==='true')continue;
    const described=(el.getAttribute('aria-labelledby')||'').split(/\s+/).some(id=>document.getElementById(id)?.textContent.trim());
    if(!el.labels?.length&&!described&&!el.getAttribute('aria-label')?.trim()&&
         !(el.tagName==='BUTTON'&&el.textContent.trim()))problems.push('Name missing '+el.id);
    for(const key of ['aria-controls','aria-labelledby','aria-describedby','aria-activedescendant']){
     for(const id of (el.getAttribute(key)||'').trim().split(/\s+/)){
      if(id&&!ids.has(id))problems.push(el.id+' has a broken '+key);
     }
    }
   }
   return problems;
  });
  assert.deepEqual(problems,[]);
 };
 const pretty=()=>page.evaluate(()=>({buttons:document.querySelectorAll('button').length,
   inputs:document.querySelectorAll('input,select,textarea').length,
   dialogs:Array.from(document.querySelectorAll('dialog[open]'),x=>x.id),theme:document.title,
   error:document.querySelector('#message')?.textContent,device:document.querySelector('#individualLightingDevice')?.value}));
 const capture=async name=>{
  if(save)save(name,await page.screenshot({type:'png'}));
 };
 const start=Date.now();
 await page.goto(address);
 try{
  await page.waitForFunction(()=>window.document.querySelector('#individualLightingDevice').options.length>1 && !busy && demo===true);
  await page.locator('#setupWizard').waitFor({state:'visible'});
  await capture('welcome');
  await click('wizardNext');await click('wizardBack');
  await page.keyboard.press('Escape');
  assert.equal(await page.isVisible('#setupWizard'),false);
  const beforeSetup=sent.length;
  await page.evaluate(()=>openWizard());
  for(let step=1;step<=11;step++){
   assert.equal(await page.textContent('#wizardStepCount'),'Step '+step+' of 11');
   assert.equal(await page.evaluate(()=>document.activeElement.id),'wizardTitle');
   await checkAccessible();
   if(step===5)assert.ok(await page.isDisabled('#wizardDriverStart'));
   if(step===10)assert.ok(await page.isDisabled('#wizardUpdateCheck'));
   if(step===11){
    await page.waitForFunction(()=>!controlPrefsWriting&&!setupBusy&&!!wizardLaunch&&!$('wizardNext').disabled);
    await capture('setup-review');
   }
   await click('wizardNext');
  }
  await page.locator('#setupWizard').waitFor({state:'hidden'});
  assert.equal(await page.isChecked('#setupCompleted'),true);
  assert.equal(sent.slice(beforeSetup).some(r=>['prepare_driver','select_driver','removal_review'].includes(r.operation)||
      ['scan','external_scan','sync_rgb','lcd','apply'].includes(r.action)),false);
  // The everyday dashboard fits a 1280 × 800 display. Extra data is opt-in.
  await page.waitForFunction(()=>homeLoaded&&$('homeFresh').textContent.includes('Demo'));
  assert.equal(await page.locator('#homeMetrics button:visible').count(),4);
  assert.equal(await page.locator('#homeOverview .studio-panel:visible,#dashboardPage:visible').count(),0);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+1),true,'Dashboard should fit');
  assert.equal(await page.locator('.page-nav [aria-pressed="true"]').count(),1);
  const normalWidth=await page.locator('#homeOverview').evaluate(e=>e.clientWidth);
  await page.waitForFunction(()=>freshCoolingReading(masterCurvePreview.kraken)&&Number.isFinite(latestMonitoring()?.pump));
  await capture('dashboard');
  await page.locator('#homeMetrics [data-field=gpu]').click();
  assert.equal(await page.inputValue('#homeMetric'),'gpu');
  assert.equal(await page.getAttribute('#homeCustomize','aria-expanded'),'true');
  assert.ok(await page.isVisible('#homeChart'));
  await click('homeCustomize');
  assert.equal(await page.isVisible('#homeChart'),false);
  await click('railToggle');
  assert.equal(await page.getAttribute('#railToggle','aria-expanded'),'false');
  assert.ok(await page.locator('#homeOverview').evaluate(e=>e.clientWidth)>normalWidth);
  await checkAccessible();await capture('compact-dashboard');
  await click('railToggle');
  console.log('Demo ready in',Date.now()-start,'ms',await pretty());
  const missing=await page.evaluate(()=>Array.from(document.querySelectorAll('input,select,textarea')).filter(x=>!x.labels?.length&&!x.getAttribute('aria-label')&&!x.getAttribute('aria-labelledby')&&!x.title).map(x=>x.id||x.type));
  assert.deepEqual(missing,[], 'Unlabelled inputs '+JSON.stringify(missing));
  await page.waitForFunction(()=>homeLoaded&&$('homeStats').textContent.includes('Average')&&$('homeFresh').textContent.includes('Demo'));
  assert.match(await page.textContent('#homeController'),/Demo/);
  assert.ok(await page.locator('#homeChart polyline').count()>0);
  await click('homeCustomize');
  assert.equal(await page.locator('#homeMetrics button:visible').count(),7);
  await click('homeCompact');await click('homeArrange');
  await page.locator('[data-widget="readings"] .home-down').press('Enter');
  await page.waitForFunction(()=>workspaceState.settings.dashboard.order[0]==='history'&&workspaceState.settings.dashboard.view==='compact');
  await click('homeArrange');
  await choose('homeMinutes','5');
  await choose('homeRefresh','2000');
  await page.waitForFunction(()=>workspaceState.settings.dashboard.refresh===2000&&workspaceState.settings.dashboard.minutes===5);
  await page.evaluate(()=>restoreHome());
  assert.equal(await page.inputValue('#liveInterval'),'2000');
  assert.equal(await page.locator('#homeWidgets > section').first().getAttribute('data-widget'),'history');
  const compact=await page.locator('#homeChart').boundingBox();
  await click('homeCompact');
  assert.ok((await page.locator('#homeChart').boundingBox()).height>compact.height);
  await choose('homeRefresh','1000');
  await click('homeCustomize');
  const previewStart=sent.length;
  await click('homeCooling');
  assert.equal(await page.getAttribute('#showCooling','aria-pressed'),'true');
  assert.ok(await page.isVisible('#masterCoolingPanel'));
  await capture('cooling');
  await click('modeCurve');
  await choose('planPreset','performance');
  const point=page.locator('#planGraph [role=slider]').first();
  const pointTemperature=Number(await point.getAttribute('aria-valuenow'));
  await point.press('ArrowLeft');
  assert.equal(Number(await point.getAttribute('aria-valuenow')),pointTemperature-1);
  await point.press('ArrowRight');await checkAccessible();await capture('curve-preview');
  await click('showDashboard');await click('homeLighting');
  assert.equal(await page.getAttribute('#showLighting','aria-pressed'),'true');
  assert.ok(await page.isVisible('#rgbStudio'));
  assert.equal(await page.isVisible('#extraLighting'),false);
  assert.equal(await page.isVisible('#syncPanel'),false);
  await click('rgbReadyAll');await click('colourSea');
  assert.equal(await page.inputValue('#rgbColour'),'#65e1ce');
  assert.equal(await page.getAttribute('#colourSea','aria-pressed'),'true');
  assert.equal(await page.getAttribute('#rgbReadyAll','aria-pressed'),'true');
  assert.equal(await page.locator('#rgbScene span').count(),6);
  assert.match(await page.textContent('#rgbScene'),/Port 1/);
  assert.match(await page.textContent('#lightSaved'),/Default/);
  assert.match(await page.textContent('#lightEvidence'),/Simulated/);
  assert.ok((await page.locator('.lighting-commit').boundingBox()).y+(await page.locator('.lighting-commit').boundingBox()).height<=800);
  await capture('lighting-overview');
  const confirmations=[];
  const recordReview=dialog=>confirmations.push(dialog.message());
  page.on('dialog',recordReview);
  await click('rgbApply');await click('rgbSaveGame');
  page.off('dialog',recordReview);
  assert.equal(confirmations.length,2);
  assert.match(confirmations[0],/Apply lighting.*devices/);assert.match(confirmations[1],/without applying/);
  await click('modeIndividual');
  assert.ok(await page.isVisible('#extraLighting'));
  await click('modeLights');
  assert.equal(await page.inputValue('#rgbColour'),'#65e1ce');
  assert.equal(await page.getAttribute('#rgbReadyAll','aria-pressed'),'true');
  await click('rgbMemory');
  assert.ok(await page.evaluate(()=>rgbChosen.size>0&&[...rgbChosen].every(k=>rgbDevices.some(d=>d.key===k&&d.ready&&d.kind==='Memory modules'&&d.policy!=='leave'))));
  await click('rgbReadyAll');await click('rgbOff');
  assert.match(await page.textContent('#rgbSummary'),/Off/);
  await checkAccessible();await capture('rgb-preview');
  await click('colourBlue');assert.ok(!await page.isChecked('#rgbOff'));
  await click('rgbNone');
  assert.ok(await page.isDisabled('#rgbApply'));
  assert.ok(await page.isDisabled('#rgbSaveGame'));
  assert.equal(await page.locator('#rgbScene span').count(),0);
  // Previously saved targets may disappear while editing. Display the exclusion without substituting a device.
  await page.evaluate(()=>{rgbChosen=new Set(['missing-in-demo']);renderRgbLook();});
  assert.match(await page.textContent('#lightIssue'),/1 excluded/);
  assert.ok(await page.isDisabled('#rgbApply'));
  await click('rgbNone');
  await click('showDashboard');await click('homeKraken');
  assert.equal(await page.getAttribute('#showDisplay','aria-pressed'),'true');
  assert.ok(await page.isVisible('#lcdPanel'));
  await capture('display');
  await click('modeDesign');await choose('screenTemplate','dual');await click('screenRedraw');
  assert.match(await page.textContent('#screenCaption'),/Demo/);
  assert.equal(await page.locator('#screenCanvas').evaluate(c=>c.width===640&&c.height===640),true);
  await capture('lcd-preview');
  await click('showDashboard');await click('changeProfile');
  assert.equal(await page.getAttribute('#showProfiles','aria-pressed'),'true');
  assert.ok(await page.isVisible('#profilesPanel'));
  await capture('profiles');
  await click('modeAutomation');
  assert.ok(await page.isVisible('#automationStudio'));
  await checkAccessible();await capture('automation');
  assert.deepEqual(sent.slice(previewStart).filter(r=>['apply','sync_rgb','lighting_apply','lcd','cooling','gpu'].includes(r.action)),[]);
  await click('showMonitoring');assert.equal(await page.isVisible('#homeOverview'),false);
  await capture('monitoring');
  await click('showNotifications');
  assert.equal(await page.getAttribute('#showHealth','aria-pressed'),'true');
  assert.ok(await page.isVisible('#notificationPanel'));
  assert.ok(await page.isVisible('#overviewNotificationPanel'));
  await page.waitForFunction(()=>$('notificationPanel').querySelector('details').open);
  assert.equal(await page.evaluate(()=>document.activeElement.id),'notificationPanel');
  await click('showDashboard');
  // A hidden control must stay hidden after following a shortcut. Restore the in-memory fixture afterward.
  await page.evaluate(()=>{dashboardVisibility.lcdPanel=false;renderDashboard();});
  await click('homeKraken');
  assert.ok(await page.isVisible('#viewEmpty'));
  assert.ok(!await page.isVisible('#lcdPanel'));
  await page.evaluate(()=>{dashboardVisibility.lcdPanel=true;renderDashboard();});
  assert.ok(await page.isVisible('#lcdPanel'));
  await click('showHealth');await capture('system-health');
  if(!await page.isVisible('#timelineRange-trigger'))await page.locator('#timelinePanel > details > summary').click();
  await choose('timelineRange','604800');
  await checkAccessible();await capture('health');
  await click('showDashboard');
  assert.equal(await page.isVisible('#homeOverview'),true);
  await click('openSettings');
  const pages=await page.locator('[data-settings-page]:visible').evaluateAll(nodes=>nodes.map(x=>x.dataset.settingsPage));
  for(const name of pages){
   const selector='[data-settings-page="'+name+'"]';
   await page.locator(selector).click();
   assert.equal(await page.locator('[data-settings-content="'+name+'"]').isVisible(),true,name);
  }
  assert.ok(pages.length>=11);
  // On small screens the categories form a horizontal strip. Keep the
  // selected button visible when switching from the wide sidebar.
  await page.setViewportSize({width:320,height:640});
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  const selectedVisible=()=>page.locator('[data-settings-page][aria-pressed="true"]').evaluate(b=>{
   const strip=b.closest('.settings-nav').getBoundingClientRect(),rect=b.getBoundingClientRect();
   return rect.left>=strip.left-1 && rect.right<=strip.right+1;
  });
  assert.ok(await selectedVisible(),'The active Settings category moved outside the narrow strip.');
  await page.evaluate(()=>openSettings('general'));
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  assert.ok(await selectedVisible(),'A Settings shortcut left its category outside the narrow strip.');
  await page.setViewportSize({width:1280,height:800});
  console.log('Opened',pages.length,'settings panes');
  await page.locator('[data-settings-page="developer"]').click();
  await click('dependencyCheck');
  await page.waitForFunction(()=>$('dependencyText').textContent.includes('liquidctl · Simulation'));
  await click('dependencyRepair');
  assert.equal(await page.locator('#updateCli').isVisible(),true);
  assert.equal(await page.evaluate(()=>document.activeElement.id),'hardwareDiagnosticsSettings');
  await page.keyboard.press('Escape');
  await click('showLighting');await click('modeIndividual');
  if(!await page.isVisible('#individualLightingDevice-trigger'))await page.locator('#extraLighting > summary').click();
  const info=()=>page.evaluate(()=>({options:Array.from($('individualLightingDevice').options,x=>x.value),state:$('individualLightingPreview').textContent,policy:$('lightingPolicy').value,disabled:$('individualBrightness').disabled,selected:selectedProfileName(),apply:$('apply')?.disabled}));
  console.log(await info());
  await choose('individualLightingDevice','nzxt:led1');
  await choose('lightingPolicy','custom');
  await page.waitForFunction(()=>!$('individualBrightness').disabled);
  for(const n of [0,10,100]){
   await page.fill('#individualBrightnessNumber',String(n));
   await page.locator('#individualBrightnessNumber').blur();
   assert.equal(await page.inputValue('#individualBrightness'),String(n));
  }
  await page.waitForFunction(()=>!profilePatchPending&&!gameProfileBusy);
  console.log(await info());
  await capture('lighting');
  await page.evaluate(()=>{$('recordStart').click();$('recordStop').click()});
  await page.evaluate(()=>{window.done=protectRecording($('appUpdateStatus'))});
  await click('recordCancel');
  assert.equal(await page.evaluate(()=>window.done),false);
  await page.evaluate(()=>{window.done=protectRecording($('appUpdateStatus'))});
  await click('recordKeep');
  assert.equal(await page.evaluate(()=>window.done),true);
  await click("showProfiles");await click("openQuickView");
  await page.locator('#quickProfilesTab').press('ArrowRight');
  assert.equal(await page.isVisible('#quickStudio'),true);
  await page.locator('#quickRGBLevel').press('Home');
  assert.equal(await page.inputValue('#quickRGBLevel'),'0');
  await page.keyboard.press('PageDown');assert.equal(await page.isVisible('#quickHealth'),true);
  await page.keyboard.press('PageDown');await click('quickType');
  await page.keyboard.press('ArrowRight');assert.equal(await page.evaluate(()=>document.activeElement.id),'quickKey1');
  await page.keyboard.press('Escape');
  assert.equal(await page.isVisible('#quickKeys'),false);
  await checkAccessible();await capture('quick-view');
  await page.evaluate(()=>{const pad={mapping:"standard",buttons:Array.from({length:16},()=>({pressed:false}))};quickPadStep(pad,true);pad.buttons[1].pressed=true;quickPadStep(pad,true)});
  assert.equal(await page.locator("#quickView").isVisible(),false);
  await page.evaluate(()=>api('/api/action',{action:'lcd',settings:{mode:'brightness',value:0}}));
  await page.evaluate(()=>openTestCentre('lcd'));
  await page.waitForFunction(()=>$('testTarget').value==='lcd'&&!$('reviewTest').disabled);
  await click('reviewTest');
  await click('testBegin');
  await click('testAbort');
  await page.waitForFunction(()=>$('centreResult').textContent.includes('Cancelled'));
  assert.equal(sent.filter(r=>r.action==='screen_test').length,0);
  await click('reviewTest');
  await click('testBegin');
  await page.waitForFunction(()=>!$('testStopSettings').disabled);
  await click('testStopSettings');
  await page.waitForFunction(()=>!centreWorking);
  assert.match(await page.textContent('#testLog'),/Simulation.*Stopped.*Restore command accepted/);
  console.log('Screen test',await page.textContent('#testLog'));
  await page.keyboard.press('Escape');
  assert.equal(await page.isDisabled('#checkAppUpdate'),true);
  await page.evaluate(()=>api('/api/action',{action:'sync_rgb',settings:{...lightingMaster(false),rgb_only:true}}));
  await page.evaluate(()=>openTestCentre('sdk:ram1'));
  await page.waitForFunction(()=>$('testTarget').value==='sdk:ram1'&&!$('reviewTest').disabled);
  await click('reviewTest');
  assert.match(await page.textContent('#testReviewDetail'),/Simulation only/);
  await click('testBegin');
  await page.waitForFunction(()=>!$('testStopSettings').disabled);
  await page.waitForFunction(()=>!centreWorking);
  assert.match(await page.textContent('#centreResult'),/Restore request accepted. No physical devices changed/);
  assert.match(await page.textContent('#testLog'),/Individual lighting.*Restore command accepted/);
  assert.doesNotMatch(await page.textContent('#testLog'),/ram1|led2|nzxt:|sdk:/i);
  await page.keyboard.press('Escape');
  for(const width of [1920,1280,800,640,375,320]){
   await page.setViewportSize({width,height:720});
   for(const target of ['showMonitoring','showHealth','showProfiles','modeAutomation','showCooling','modeFans','modeCurve','showLighting',
      'modeSystem','modeIndividual','showDisplay','modeDesign','showDashboard']){
    await click(target);
    if(target.startsWith('show'))assert.equal(await page.getAttribute('#'+target,'aria-pressed'),'true');
    assert.equal(await page.locator('.page-nav [aria-pressed="true"]').count(),1);
    if(width===375&&target==='showDashboard')await capture('narrow-dashboard');
    if(width===375&&target==='showLighting')await capture('narrow-lighting');
    const excess=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    if(excess>1)errors.push(target+' overflow '+excess+' at '+width);
   }
  }
  console.log('User actions',sent.map(r=>r.action||r.operation).filter(Boolean).slice(-20));
 }catch(e){console.log(message(JSON.stringify(await pretty())));throw e}
 finally{if(errors.length)console.error(errors.slice(0,6));}
 assert.deepEqual(errors,[]);
}
main().catch(e=>{console.error(message(e.message));process.exitCode=1}).finally(async()=>{
 try{if(browser)await browser.close()}
 finally{server.kill();fs.rmSync(home,{recursive:true,force:true})}
});
