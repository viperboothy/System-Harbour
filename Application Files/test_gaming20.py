"""Focused browser logic on in-memory controls. No controller or desktop qualification."""
import shutil
import unittest
from test_dashboard20 import HTML,check_js


JS=HTML[HTML.index('function quickReadings(r)'):HTML.index('// Automatic screen commands')]
PURE=JS.split('const quickPages=')[0]


class Surface(unittest.TestCase):
    def test_review_boundaries(self):
        for denied in ['action(', 'commitRgb(', 'runLighting(', 'api(', 'applyProfileCooling(',
                       'queueProfilePatch(', 'set_hold', "click('apply", 'innerHTML']:
            self.assertNotIn(denied,JS)
        self.assertEqual(JS.count('saveGameState('),1)
        self.assertIn('quickReview(text,enabled?',JS)
        self.assertIn('revision!==gameState.profile_revision',JS)
        self.assertIn("device!==hardware.selected?.['nzxt-kraken']",JS)
        self.assertIn("if(!$('quickView').open||document.hidden||!document.hasFocus())",JS)
        self.assertIn("clearInterval(quickTimer);clearInterval(padTimer)",JS)
        for tab in ['quickProfiles','quickStudio','quickHealth']:
            self.assertIn('role="tab" id="'+tab+'Tab" aria-controls="'+tab+'"',HTML)
            self.assertIn('role="tabpanel" id="'+tab+'" aria-labelledby="'+tab+'Tab"',HTML)


@unittest.skipUnless(shutil.which('node'),'Node required')
class Controller(unittest.TestCase):
    def test_press_release_focus_disconnect_and_analog_deadzone(self):
        read=JS[JS.index('function quickPadStep('):JS.index('function pollQuickPad(')]
        check_js("""
let padNeutral=false,lastPad=null;
const actions=[];function quickNav(action){actions.push(action);}
const pad={index:0,id:'sample',mapping:'standard',buttons:Array.from({length:16},()=>({pressed:false})),axes:[0,0]};
function step(ix,focus=true){
 pad.buttons.forEach((b,i)=>b.pressed=Array.isArray(ix)?ix.includes(i):i===ix);quickPadStep(pad,focus);
}
step(0);step(0);assert.deepEqual(actions,[]);
step();step(0);step(0);step(0,false);step(0);step(0);
assert.deepEqual(actions,['accept']);
step();step([0,5]);step(0);assert.equal(actions.length,1);
step();step(5);step();pad.id='new';step(4);step();step(4);
step();pad.axes=[.75,0];step();step();pad.axes=[.5,0];step();pad.axes=[.9,0];step();
pad.axes=[0,0];step();step(1);
assert.deepEqual(actions,['accept','next','previous','right','back']);
quickPadStep(null,true);step(1);assert.equal(actions.length,5);
pad.mapping='';step();step(0);assert.equal(actions.length,5);
assert.equal(quickStep(99,5),100);assert.equal(quickStep(1,-5),0);
""",PURE+read)

    def test_current_peak_missing_and_search(self):
        check_js("""
assert.match(quickReadings(null),/fresh/);
const row={t:3700,liquid:35,gpuCore:50,cpu:55,pump:0,rpm:null};
assert.match(quickReadings(row),/GPU Fan —/);
assert.match(quickReadings(row),/Pump 0 RPM/);
const peak=quickPeaks([{t:1,cpu:90},row,{t:3699,cpu:68},{t:3900,cpu:89},{t:3500,cpu:240}],3700);
assert.match(peak,/CPU 68/);assert.match(peak,/GPU 50/);assert.match(peak,/Pump 0/);
assert.ok(quickPeaks([{t:3700,case1:0,case2:700,case3:230000}],3700).includes('Case fans 0 / 700 / — RPM'));
assert.deepEqual(quickFilterNames({One:1,'Second GAME':2,Other:3},' game '),['Second GAME']);
""",PURE)

    def test_focus_and_slider_navigation_on_standard_controls(self):
        code=JS[JS.index('function quickNav(command)'):JS.index("$('quickView').addEventListener('keydown'")]
        check_js("""
let quickWorking=false,quickPending=null,quickTabIndex=0,tab=0,pressed=0;
const quickPages=['quickProfiles','quickStudio','quickHealth'],document={activeElement:null};
function quickPage(i){tab=i;}
function quickFocus(id){document.activeElement=$(id);}
function quickBack(){throw Error('unexpected back');}
function refreshQuickView(){}
const items={},$=id=>items[id]??={id,tagName:'BUTTON',classList:{contains:()=>false},getAttribute:()=>null,closest:()=>null,click(){pressed++},dispatchEvent(){}};
$('quickKeys').hidden=true;$('quickView').open=true;$('quickView').contains=()=>true;
const combo=$('quickProfile-trigger'),level=$('quickLevel'),next=$('quickNext');
$('quickProfiles').querySelectorAll=()=>[combo,level,next];
combo.classList.contains=name=>name==='app-select-trigger';
$('quickProfile').options=[1,2];$('quickProfile').selectedIndex=0;
level.type='range';level.value='4';
document.activeElement=combo;
quickNav('right');assert.equal($('quickProfile').selectedIndex,1);
quickNav('down');assert.equal(document.activeElement,level);
quickNav('left');assert.equal(level.value,'0');quickNav('right');assert.equal(level.value,'5');
quickNav('accept');assert.equal(document.activeElement,next);
quickNav('accept');assert.equal(pressed,1);
quickNav('next');assert.equal(tab,1);
quickWorking=true;quickNav('accept');assert.equal(pressed,1);
""",PURE+code)

    def test_review_requires_second_press_and_current_revision(self):
        code=JS[JS.index('function quickReview('):JS.index('function quickEditLevel(')]
        controls="""
const items={},$=id=>items[id]??={id,hidden:false,value:'',textContent:''};
const setTextIfChanged=(id,value)=>$(id).textContent=value;
let quickPending=null,quickWorking=false,focus='',calls=0;
function quickFocus(id){focus=id;}
function quickBlocked(){return false;}
function refreshQuickView(){}
const gameState={profile_revision:4,enabled:false,desktop:'Default',auto_brightness:true,auto_display:false};
async function saveGameState(s){calls++;assert.equal(s.enabled,true);return true;}
"""
        check_js("""
(async()=>{
 $('quickAutomatic').onclick();assert.equal(calls,0);assert.equal(focus,'quickCancel');
 assert.match($('quickQuestion').textContent,/approved brightness/);assert.doesNotMatch($('quickQuestion').textContent,/approved screen modes/);
 $('quickCancel').onclick();assert.equal(calls,0);assert.equal(quickPending,null);
 $('quickAutomatic').onclick();gameState.profile_revision++;await $('quickConfirm').onclick();
 assert.equal(calls,0);assert.match($('quickNote').textContent,/changed/);
 $('quickAutomatic').onclick();await Promise.all([$('quickConfirm').onclick(),$('quickConfirm').onclick()]);
 assert.equal(calls,1);
})().catch(e=>{console.error(e);process.exitCode=1;});
""",controls+code)
