"""Combined profile persistence, migration and safe manual cooling dispatch."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles, default_profile, default_cooling, cooling_settings
from test_v1859 import LayoutParser
HTML=Path(__file__).with_name('interface.html').read_text()
class CombinedProfileTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.controller=SimpleNamespace(config=Path(tmp.name),demo=True,action=Mock(return_value={'ok':True,'sync_summary':'accepted'}))
        self.p=GameProfiles(self.controller)
    def test_default_no_hardware_writes(self):
        state=self.p.state();self.assertEqual(state['desktop'],'Default');self.assertEqual(state['profiles']['Default'],default_profile());self.assertFalse(state['enabled']);self.controller.action.assert_not_called()
    def test_legacy_migration_and_default(self):
        light={'color':'123456','brightness':50,'effect':'fixed','off':False}
        legacy={'profiles':{'Old':light,'Default':light},'desktop':'Old','games':{'123':'Old'},'enabled':True}
        self.p.path.write_text(json.dumps(legacy));state=GameProfiles(self.controller).state();self.assertEqual(state['profiles']['Old'],{**light,'cooling':default_cooling()});self.assertEqual(state['profiles']['Default'],{**light,'cooling':default_cooling()});self.assertEqual(state['games'],legacy['games']);self.assertTrue(state['enabled'])
    def test_saved_profile_roundtrip_and_manual_response(self):
        data=self.p.state(); c={**default_cooling(),'preset':'zero','radiatorStop':True,'stopTemp':26,'gpuFloor':32,'radiatorFloor':43,'caseFloor':46,'gpu':False};data['profiles']['Custom']={**default_profile(),'cooling':c};self.p.save(data);q=GameProfiles(self.controller);self.assertEqual(q.state()['profiles']['Custom']['cooling'],c);r=q.apply('Custom');self.assertEqual(r['cooling'],c);self.controller.action.assert_called_once_with('sync_rgb',r['lighting']);self.assertNotIn('cooling',r['lighting'])
    def test_automatic_never_returns_or_applies_cooling(self):
        data=self.p.state();data['enabled']=True;data['games']={'123':'Default'};self.p.save(data);r=self.p.apply('Default',automatic=True);self.assertIsNone(r['cooling']);self.p.tick({'123'});self.p.tick({'123'});self.assertTrue(all(call.args[0]=='sync_rgb' and 'cooling' not in call.args[1] for call in self.controller.action.call_args_list))
    def test_validation(self):
        for k,v in [('preset','other'),('gpu',1),('gpuFloor',101),('radiatorFloor',14),('caseFloor',False),('stopTemp',31),('radiatorStop',True)]:
            with self.subTest(k=k):
                with self.assertRaises(ValueError):cooling_settings({**default_cooling(),k:v})
        self.assertNotIn('approved',cooling_settings({**default_cooling(),'approved':True}))
    def test_default_recreated_if_removed(self):
        data=self.p.state();data['profiles']={};data['desktop']='';self.p.save(data);self.assertIn('Default',self.p.state()['profiles']);self.assertEqual(self.p.state()['desktop'],'Default')
    def test_profile_is_above_lighting_and_cooling(self):
        self.assertLess(HTML.index('id="profilesPanel"'),HTML.index('id="lightingGroup"'));self.assertNotIn('id="profileIncludeCooling"',HTML);self.assertIn('id="showProfiles"',HTML);self.assertIn('<h2>Choose a profile</h2>',HTML);self.assertNotIn('<h2>Lighting profiles</h2>',HTML)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_manual_restore_and_authorisation_gate(self):
        f=HTML[HTML.index('function captureProfileCooling('):HTML.index('function showProfileLighting(')]
        js='''const assert=require('node:assert/strict');const nodes={};function $(id){return nodes[id]??={value:'',checked:false,disabled:false,min:15,max:100,open:false,textContent:''};}let busy=false,gpuControlBusy=false,staticPolling=false,systemwideBusy=false,systemwideActive=false;function selectedGPU(){return {fan_control:{}}}let permitted=false,called=0;function masterCoolingRefresh(){$('masterCoolingApply').disabled=!permitted;for(const id of ['masterGPUFloor','masterRadiatorFloor','masterCaseFloor']){const n=$(id);if(!n.masterFloorEdited)n.value='50';}}async function masterCoolingApply(){called++;return {applied:3,failures:0,skipped:0};}'''+f+'''
        (async()=>{const c={preset:'zero',gpu:true,radiator:true,caseFans:true,gpuFloor:35,radiatorFloor:45,caseFloor:55,radiatorStop:true,stopTemp:27};await applyProfileCooling(c,true);assert.equal(called,0);assert.match($('profileCoolingStatus').textContent,/Authorisation/);assert.equal($('masterCoolingConfirm').checked,false);assert.equal($('gpuRememberAdmin').checked,false);permitted=true;await applyProfileCooling(c,true);assert.equal(called,1);assert.deepEqual(captureProfileCooling(),c);assert.match($('profileCoolingStatus').textContent,/3 cooling group/);$('masterGPUFloor').min=40;await applyProfileCooling(c,true);assert.equal(called,1);assert.match($('profileCoolingStatus').textContent,/outside current hardware limits/);})().catch(e=>{console.error(e);process.exit(1)});'''
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
