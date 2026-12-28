// Run with Node and Playwright. Every request is restricted to this test's demo server.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const fs=require('node:fs'), path=require('node:path'), os=require('node:os');
const {once}=require('node:events');
const home=fs.mkdtempSync(path.join(os.tmpdir(),'harbour-browser-'));
const root=path.resolve(__dirname,'..','Application Files');
const server=spawn('python3',['-B','controller.py','--demo','--no-auth','--no-browser'],{cwd:root,env:{HOME:home,PATH:'/usr/bin:/bin',LANG:'C.UTF-8'}});
server.stderr.pipe(process.stderr);
let browser;
const errors=[], sent=[];
async function main(){
 const [data]=await Promise.race([once(server.stdout,'data'),once(server,'exit').then(()=>{throw Error('Demo backend stopped')})]);
 const address=data.toString().match(/http:\/\/127\.0\.0\.1:\d+\/#[-\w]+/)[0];
 browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
 const page=await browser.newPage({viewport:{width:1280,height:800}});
 page.setDefaultTimeout(6500);
 page.on('pageerror',e=>errors.push(e.stack.split('\n').slice(0,3).join(' ')));
 page.on('dialog',d=>d.dismiss());
 page.on('response',r=>{if(r.status()>=400)errors.push(new URL(r.url()).pathname+' HTTP '+r.status())});
 await page.route('**/*',route=>{
   const req=route.request();
   if(new URL(req.url()).origin!==new URL(address).origin)return route.abort();
   if(req.method()==='POST')sent.push(req.postDataJSON());
   return route.continue();
 });
 const click=id=>page.locator('#'+id).click();
 const pretty=()=>page.evaluate(()=>({buttons:document.querySelectorAll('button').length,
   inputs:document.querySelectorAll('input,select,textarea').length,
   dialogs:Array.from(document.querySelectorAll('dialog[open]'),x=>x.id),theme:document.title,
   error:document.querySelector('#message')?.textContent,device:document.querySelector('#individualLightingDevice')?.value}));
 const start=Date.now();
 await page.goto(address);
 try{
  await page.waitForFunction(()=>window.document.querySelector('#individualLightingDevice').options.length>1 && !busy && demo===true);
  await page.locator('#setupWizard').waitFor({state:'visible'});await page.keyboard.press('Escape');
  console.log('Demo ready in',Date.now()-start,'ms',await pretty());
  const missing=await page.evaluate(()=>Array.from(document.querySelectorAll('input,select,textarea')).filter(x=>!x.labels?.length&&!x.getAttribute('aria-label')&&!x.getAttribute('aria-labelledby')&&!x.title).map(x=>x.id||x.type));
  assert.deepEqual(missing,[], 'Unlabelled inputs '+JSON.stringify(missing));
  await click('showMonitoring');await click('showHealth');await click('showDashboard');
  await click('openSettings');
  const pages=await page.locator('[data-settings-page]:visible').evaluateAll(nodes=>nodes.map(x=>x.dataset.settingsPage));
  for(const name of pages){
   const selector='[data-settings-page="'+name+'"]';
   await page.locator(selector).click();
   assert.equal(await page.locator('[data-settings-content="'+name+'"]').isVisible(),true,name);
  }
  assert.ok(pages.length>=11);
  console.log('Opened',pages.length,'settings panes');
  await page.locator('[data-settings-page="developer"]').click();
  await click('dependencyCheck');
  await page.waitForFunction(()=>$('dependencyText').textContent.includes('liquidctl · Simulation'));
  await click('dependencyRepair');
  assert.equal(await page.locator('#updateCli').isVisible(),true);
  assert.equal(await page.evaluate(()=>document.activeElement.id),'hardwareDiagnosticsSettings');
  await page.keyboard.press('Escape');
  await page.locator('#extraLighting > summary').click();
  const info=()=>page.evaluate(()=>({options:Array.from($('individualLightingDevice').options,x=>x.value),state:$('individualLightingPreview').textContent,policy:$('lightingPolicy').value,disabled:$('individualBrightness').disabled,selected:selectedProfileName(),apply:$('apply')?.disabled}));
  console.log(await info());
  await page.selectOption('#individualLightingDevice','nzxt:led1');
  await page.selectOption('#lightingPolicy','custom');
  await page.waitForFunction(()=>!$('individualBrightness').disabled);
  for(const n of [0,10,100]){
   await page.fill('#individualBrightnessNumber',String(n));
   await page.locator('#individualBrightnessNumber').blur();
   assert.equal(await page.inputValue('#individualBrightness'),String(n));
  }
  await page.waitForFunction(()=>!profilePatchPending&&!gameProfileBusy);
  console.log(await info());
  if(process.env.SH_CAPTURE)await page.screenshot({path:'../lights.png'});
  await page.evaluate(()=>{$('recordStart').click();$('recordStop').click()});
  await page.evaluate(()=>{window.done=protectRecording($('appUpdateStatus'))});
  await click('recordCancel');
  assert.equal(await page.evaluate(()=>window.done),false);
  await page.evaluate(()=>{window.done=protectRecording($('appUpdateStatus'))});
  await click('recordKeep');
  assert.equal(await page.evaluate(()=>window.done),true);
  await click("openQuickView");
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
  for(const width of [1280,800,640,375]){
   await page.setViewportSize({width,height:720});
   for(const target of ['showMonitoring','showHealth','showDashboard']){
    await click(target);
    const excess=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    if(excess>1)errors.push(target+' overflow '+excess+' at '+width);
   }
  }
  console.log('User actions',sent.map(r=>r.action||r.operation).filter(Boolean).slice(-20));
 }catch(e){console.log(await pretty());throw e}
 finally{if(errors.length)console.error(errors.slice(0,6));}
 assert.deepEqual(errors,[]);
}
main().catch(e=>{console.error(e.message.slice(0,480));process.exitCode=1}).finally(async()=>{
 if(browser)await browser.close();
 server.kill();fs.rmSync(home,{recursive:true,force:true});
});
