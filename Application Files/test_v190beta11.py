import re
import shutil
import subprocess
import unittest
from pathlib import Path

HTML = Path(__file__).with_name('interface.html').read_text()


@unittest.skipUnless(shutil.which('node'), 'Node.js needed for UI logic tests')
class IntegratedTemperatureTests(unittest.TestCase):
    def run_js(self, code):
        subprocess.run(['node', '-e', code], check=True, capture_output=True, text=True)

    def test_scope_and_native_fallback(self):
        # Test the actual JS helpers with a small device inventory, without accessing hardware.
        scope = HTML[HTML.index('function thermalTargetsFor('):HTML.index('function refreshThermalNotice(')]
        native = re.search(r'function nativeLightingEffect\(id\)\{[^\n]+\}', HTML).group()
        chosen = re.search(r'function chosenThermalRules\(scoped=false\)\{[^\n]+\}', HTML).group()
        self.run_js('''const assert=require('node:assert/strict');
const TEMP_EFFECT='__temperature__';let target='led1',thermalOwner='effect';
const els={extDevice:{value:'gpu'},syncEffect:{value:TEMP_EFFECT,dataset:{nativeEffect:'rainbow'}}};const $=id=>els[id];
const thermalTargets=[{id:'nzxt:hub:led1',kind:'nzxt',channel:'led1'},{id:'nzxt:hub:led2',kind:'nzxt',channel:'led2'},{id:'sdk:gpu',kind:'sdk',key:'gpu'},{id:'sdk:ram',kind:'sdk',key:'ram'}];
const thermalRules=new Map([...thermalTargets.map(t=>[t.id,{enabled:true,sensor:'cpu',brightness:70,transition:'step',stops:[{temperature:30,colour:'0000ff'},{temperature:80,colour:'ff0000'}]}]),['sdk:absent',{enabled:true,sensor:'cpu',brightness:70,transition:'step',stops:[]}]]);
''' + scope + native + chosen + '''
assert.deepEqual(chosenThermalRules(true).map(r=>r.target),['nzxt:hub:led1']);
target='sync';assert.deepEqual(chosenThermalRules(true).map(r=>r.target),['nzxt:hub:led1','nzxt:hub:led2']);
thermalOwner='extMode';assert.deepEqual(chosenThermalRules(true).map(r=>r.target),['sdk:gpu']);
els.extDevice.value='missing';assert.deepEqual(chosenThermalRules(true),[]);
thermalOwner='syncEffect';assert.equal(chosenThermalRules(true).length,5);assert.equal(chosenThermalRules().length,5);
assert.equal(nativeLightingEffect('syncEffect'),'rainbow');
els.syncEffect.value='fixed';assert.equal(nativeLightingEffect('syncEffect'),'fixed');
''')

    def test_one_editor_and_native_write_guards(self):
        self.assertEqual(HTML.count('id="thermalLightingPanel"'),1)
        for host in ('syncThermalHost','externalThermalHost','nzxtThermalHost'):
            self.assertIn(f'id="{host}"',HTML)
        self.assertNotIn('id="individualThermalOpen"',HTML)
        self.assertNotIn('id="individualThermalProfile"',HTML)
        # Exercise the callbacks rather than relying on a particular API name.
        callbacks=[re.search(r"\$\('"+name+r"'\)\.onclick=\(\)=>[^\n]*?\};",HTML).group()
                   for name in ('apply','extApply')]
        master=HTML[HTML.index("function applyLinkedLighting("):HTML.index("$('syncLinkLCD').onchange")]
        self.run_js("""
const assert=require('node:assert/strict'), els={}, $=id=>els[id]??={}, TEMP_EFFECT='__temperature__';
const profile={}, deviceDrafts={}, busy=false;
let writes=0;
function action(){writes++}
function individualApply(){writes++}
function lightingMaster(){return {}}
""" + master + '\n'.join(callbacks) + """
for (const effect of [TEMP_EFFECT,'fixed']){
 for (const id of ['effect','extMode','syncEffect'])$(id).value=effect;
 $('apply').onclick();$('extApply').onclick();applyLinkedLighting(false);applyLinkedLighting(true);
 assert.equal(writes,effect===TEMP_EFFECT?0:4);
}
""")
        self.assertIn("rules=chosenThermalRules(true)",HTML)
        self.assertIn("rules.some(r=>!thermalKeys.includes(r.sensor)||!thermalTargets.some(t=>t.id===r.target))",HTML)
        self.assertIn("operation:'start',confirmed:true,rules",HTML)
        self.assertIn('el.value===TEMP_EFFECT?nativeLightingEffect(id):el.value',HTML)

    def test_options_only_for_supported_targets(self):
        scope=HTML[HTML.index('function thermalTargetsFor('):HTML.index('function thermalScopeIncludes(')]
        self.run_js('''const assert=require('node:assert/strict');let target='led1';let thermalTargets=[];const $=id=>({value:'gpu'});''' + scope + '''
for(const owner of ['syncEffect','effect','extMode'])assert.equal(thermalTargetsFor(owner).length,0);
thermalTargets=[{id:'sdk:gpu',kind:'sdk',key:'gpu'}];assert.equal(thermalTargetsFor('effect').length,0);assert.equal(thermalTargetsFor('extMode').length,1);assert.equal(thermalTargetsFor('syncEffect').length,1);
''')
