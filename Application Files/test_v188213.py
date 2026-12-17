"""Hardware-adaptive profile authoring and optional lighting, without hardware writes."""
import shutil, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles, default_profile
HTML=Path(__file__).with_name('interface.html').read_text()

class AdaptiveProfileTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_capabilities_and_new_profile(self):
        js=HTML[HTML.index('function buildProfileDraft('):HTML.index('function refreshProfileEditor(')]
        subprocess.run(['node','-e',js+'''
const assert=require('node:assert/strict');
const none={rgb:'absent',kraken:'absent',fan:'absent'};
const v=profileEditorCapabilities(none,'unavailable','absent');assert.deepEqual(v,{lighting:false,gpu:false,radiator:false,caseFans:false,display:false});
assert.deepEqual(profileEditorCapabilities(none,'available','available'),{lighting:true,gpu:true,radiator:false,caseFans:false,display:false});
assert.deepEqual(profileEditorCapabilities({rgb:'available',kraken:'available',fan:'available'},'available','absent'),{lighting:true,gpu:true,radiator:true,caseFans:true,display:true});
assert(Object.values(profileEditorCapabilities({},'unknown','unknown')).every(Boolean));assert(Object.values(profileEditorCapabilities(none,'absent','absent',false)).every(Boolean));
const f={name:'Gaming',effect:'fixed',color:'#abcdef',brightness:50,off:false,preset:'zero',gpu:true,radiator:true,caseFans:true,gpuFloor:'30',radiatorFloor:'20',caseFloor:'25',stop:'29',capture:true,lcd:'30',games:['123'],manual:''};
const d=buildProfileDraft(profileDraftForHardware(f,v,null));assert.deepEqual(d.ids,['123']);assert.equal(d.capture,null);assert.equal(d.profile.lightingEnabled,false);assert.equal(d.profile.cooling.gpu,false);assert.equal(d.profile.cooling.radiator,false);assert.equal(d.profile.cooling.caseFans,false);assert.equal(d.profile.cooling.radiatorFloor,null);
const gpu=buildProfileDraft(profileDraftForHardware(f,profileEditorCapabilities(none,'available','available'),null));assert.equal(gpu.profile.cooling.gpu,true);assert.equal(gpu.profile.cooling.gpuFloor,30);assert.equal(gpu.profile.cooling.radiator,false);
'''],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_hidden_existing_configuration_preserved(self):
        js=HTML[HTML.index('function buildProfileDraft('):HTML.index('function refreshProfileEditor(')]
        subprocess.run(['node','-e',js+'''
const assert=require('node:assert/strict');
const f={name:'Gaming',effect:'fixed',color:'#abcdef',brightness:50,off:false,preset:'full',gpu:false,radiator:false,caseFans:false,gpuFloor:'',radiatorFloor:'',caseFloor:'',stop:'25',capture:true,lcd:'30',games:[],manual:''};
const old={effect:'breathing',color:'123456',brightness:30,off:false,cooling:{preset:'zero',gpu:true,radiator:true,caseFans:true,gpuFloor:0,radiatorFloor:25,caseFloor:35,stopTemp:29,radiatorStop:true},display:{brightness:70,mode:'gif'}};
const v=profileEditorCapabilities({rgb:'absent',kraken:'absent',fan:'absent'},'absent','absent');const d=buildProfileDraft(profileDraftForHardware(f,v,old));assert.deepEqual(d.profile.cooling,old.cooling);assert.equal(d.profile.effect,old.effect);assert.equal(d.profile.color,old.color);assert.equal(d.capture,null);assert.equal(old.display.brightness,70);
'''],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_apply_mask_independent_of_visibility_preference(self):
        helper=HTML[HTML.index('function profileEditorCapabilities('):HTML.index('function profileEditorHardware(')]
        mask=HTML[HTML.index('function profileApplicableCooling('):HTML.index('function profileApprovalReason(')]
        subprocess.run(['node','-e',helper+mask+'''
const assert=require('node:assert/strict');const hardware={portable:true,capabilities:{kraken:'absent',fan:'unavailable'}};const detectedGPUFeatures={gpu_cooling:'available'};const saved={preset:'zero',gpu:true,radiator:true,caseFans:true};const current=profileApplicableCooling(saved);assert.deepEqual(current,{preset:'zero',gpu:true,radiator:false,caseFans:false});assert.equal(saved.radiator,true);hardware.capabilities.kraken='unknown';assert.equal(profileApplicableCooling(saved).radiator,true);
'''],check=True)
    def test_opt_out_does_not_issue_lighting_or_lcd_brightness(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=SimpleNamespace(config=Path(tmp),demo=True,action=Mock(return_value={'ok':True}));p=GameProfiles(c);s=p.state();d=default_profile();d['lightingEnabled']=False;s['profiles']['No RGB']=d;p.save(s)
            p=GameProfiles(c);r=p.apply('No RGB');self.assertTrue(r['lighting_skipped']);self.assertIsNone(r['lighting']);self.assertEqual(r['cooling'],d['cooling']);self.assertIn('Lighting unchanged',r['state']['status']);self.assertIsNone(p.apply('No RGB',automatic=True)['cooling']);c.action.assert_not_called()
            p.apply('Default');c.action.assert_called_once()
    def test_sections_and_visibility_hooks(self):
        from test_v1859 import LayoutParser
        p=LayoutParser();p.feed(HTML);self.assertFalse([k for k,v in p.nodes.items() if len(v)>1]);
        for id,parent in [('profileEditEffect','profileEditLightingSection'),('profileEditGPU','profileEditCoolingSection'),('profileEditLCD','profileEditDisplaySection')]:self.assertIn(parent,[a.get('id') for _,a in p.nodes[id][0][2]])
        self.assertIn("if(!$('profileEditor').hidden)refreshProfileEditor()",HTML)
