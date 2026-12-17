"""Master cooling heading follows the selected preset without hardware writes."""
import shutil, subprocess, unittest
from pathlib import Path

HTML=(Path(__file__).parent/'interface.html').read_text()
class CoolingHeadingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_master_and_individual_headings(self):
        js=HTML.split('function refreshCoolingHeadings()',1)[1].split('\nrefreshCoolingHeadings();',1)[0]
        subprocess.run(['node','-e',"""const assert=require('node:assert/strict');
const master={textContent:'System-wide cooling'},gpu={textContent:'GPU fan control'};
const preset={selectedOptions:[{textContent:'Balanced'}]},gpuPreset={selectedOptions:[{textContent:'Quiet'}]};
const elements={masterCoolingPanel:{querySelector:s=>s===':scope > details > summary, :scope > h2'?master:null},gpuControlPanel:{querySelector:s=>s===':scope > details > summary, :scope > h2'?gpu:null},masterCoolingPreset:preset,gpuCoolingChoice:gpuPreset};
const $=id=>elements[id];function refreshCoolingHeadings()"""+js+"""
refreshCoolingHeadings();assert.equal(master.textContent,'System-wide cooling · Balanced');assert.equal(gpu.textContent,'GPU fan control · Quiet');
for(const name of ['Zero RPM','Quiet','Performance','Maximum cooling']){preset.selectedOptions=[{textContent:name}];refreshCoolingHeadings();assert.equal(master.textContent,'System-wide cooling · '+name);}
preset.selectedOptions=[];refreshCoolingHeadings();assert.equal(master.textContent,'System-wide cooling');
"""],check=True)

class UnifiedLightingAndWizardTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_lighting_choices_and_absent_hardware(self):
        js=HTML.split('function individualLightingChoices(',1)[1].split('function refreshIndividualLighting(',1)[0]
        subprocess.run(['node','-e',"const assert=require('node:assert/strict');function individualLightingChoices("+js+"""
const channels=[['sync','All fans'],['led1','Port 1']];const devices=[['gpu','GPU'],['ram0','RAM 1'],['ram1','RAM 2']];
assert.deepEqual(individualLightingChoices(true,true,channels,devices),[['nzxt:sync','NZXT · All fans'],['nzxt:led1','NZXT · Port 1'],['external:gpu','GPU'],['external:ram0','RAM 1'],['external:ram1','RAM 2']]);
assert.deepEqual(individualLightingChoices(false,false,channels,devices),[]);
assert.deepEqual(individualLightingChoices(false,true,[],[]),[['external:','Other lighting · unavailable']]);
assert.deepEqual(individualLightingChoices(true,false,channels,devices).map(x=>x[0]),['nzxt:sync','nzxt:led1']);
"""],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_individual_selection_routes_to_existing_controls(self):
        js=HTML.split('function showIndividualLighting(',1)[1].split("$('individualLightingDevice').onchange",1)[0]
        subprocess.run(['node','-e',"""const assert=require('node:assert/strict');let target='sync',calls=[];const els={};const $=id=>els[id]??=( {value:'',classList:{add(){},toggle(k,on){this.inactive=on}}});const selectTarget=v=>{target=v;calls.push('nzxt:'+v)};const externalModes=()=>calls.push('external:'+$('extDevice').value);const queueControlPrefs=()=>calls.push('saved');function showIndividualLighting("""+js+"""
$('individualLightingDevice').value='nzxt:led1';showIndividualLighting(true);assert.deepEqual(calls,['nzxt:led1','saved']);assert.equal($('externalPanel').classList.inactive,true);assert.equal($('customPanel').classList.inactive,false);
$('individualLightingDevice').value='external:gpu';showIndividualLighting(true);assert.deepEqual(calls.slice(-2),['external:gpu','saved']);assert.equal($('externalPanel').classList.inactive,false);assert.equal($('customPanel').classList.inactive,true);showIndividualLighting(false);assert.equal(calls.length,4);
"""],check=True)
    def test_wizard_standalone_and_no_automatic_hardware_apply(self):
        from test_v1859 import LayoutParser
        parser=LayoutParser();parser.feed(HTML)
        self.assertFalse([k for k,v in parser.nodes.items() if len(v)>1]);
        for id in ['wizardScan','wizardCooling','wizardEffect','wizardColour','wizardLightBrightness','wizardLCDBrightness','wizardSummary','wizardSaveDefault','wizardBack','wizardNext','wizardLater']:
            self.assertIn('setupWizard',[a.get('id') for _,a in parser.nodes[id][0][2]],id)
        self.assertNotIn('wizardConfigure',parser.nodes)
        wizard=HTML.split('let wizardStep=0,',1)[1].split('function maybeWelcome',1)[0]
        self.assertNotIn('openSettings(',wizard);self.assertNotIn('masterCoolingApply(',wizard);self.assertNotIn("operation:'apply'",wizard);self.assertIn("operation:'save'",wizard);self.assertIn('confirm(',wizard);self.assertIn("action('scan')",wizard)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_wizard_draft_only_commits_supported_visited_steps(self):
        js=HTML.split('function commitWizardSelections(',1)[1].split('async function finishWizard(',1)[0]
        subprocess.run(['node','-e',"""const assert=require('node:assert/strict');const wizardVisited=new Set(['cooling','rgb','lcd']);const calls=[];const els={wizardCooling:'zero',wizardEffect:'rainbow',wizardColour:'#123456',wizardLightBrightness:'45',wizardLCDBrightness:'32'};const $=id=>({value:els[id],oninput(){},onchange(){}});const controlValue=(k,v)=>calls.push([k,v]);const masterCoolingRefresh=()=>{},refreshCoolingHeadings=()=>{},refreshProfileSummary=()=>{};function commitWizardSelections("""+js+"""
commitWizardSelections([['','','hardware'],['','','cooling'],['','','lcd'],['','','profiles']]);assert.deepEqual(calls,[['masterCoolingPreset','zero'],['brightness','32']]);calls.length=0;wizardVisited.delete('cooling');commitWizardSelections([['','','cooling'],['','','rgb']]);assert.deepEqual(calls,[['syncEffect','rainbow'],['syncColor','#123456'],['syncBrightness','45']]);
"""],check=True)
