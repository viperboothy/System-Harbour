"""Combined profile Apply orchestration and authorisation, without hardware writes."""
import shutil, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles, default_profile, default_cooling
HTML=Path(__file__).with_name('interface.html').read_text()

class CombinedApplyTests(unittest.TestCase):
    def test_legacy_profile_manual_returns_both(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=SimpleNamespace(config=Path(tmp),demo=True,action=Mock(return_value={'ok':True}))
            p=GameProfiles(c);s=p.state();s['profiles']['Old']={'color':'abcdef','brightness':20,'effect':'fixed','off':False};p.save(s)
            r=p.apply('Old');self.assertEqual(r['cooling'],default_cooling());self.assertEqual(r['lighting']['color'],'abcdef');self.assertNotIn('requires manual',r['state']['status']);self.assertIsNone(p.apply('Old',automatic=True)['cooling'])
    def test_save_always_includes_cooling(self):
        save=HTML.split("$('gameProfileSave').onclick=",1)[1].split('function profileApprovalReason',1)[0]
        self.assertIn('buildProfileDraft(',save);self.assertIn('cooling:{preset:fields.preset',HTML);self.assertNotIn('profileIncludeCooling',HTML)
    def test_profile_apply_tooltip(self):
        self.assertIn("if(id==='gameProfileApply')return profileApprovalReason",HTML);self.assertIn("const ids=['gameProfileApply'",HTML)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_apply_dispatch(self):
        fn=HTML[HTML.index('function profileApprovalReason('):HTML.index("$('gameProfileDelete').onclick=")]
        js='''const assert=require('node:assert/strict');const nodes={};function $(id){return nodes[id]??={value:'',checked:false,disabled:false,open:false,textContent:''};}
        let profilePatchQueue=Promise.resolve(),lastSeenSwitchRevision=0;let gameProfileBusy=false,busy=false,gpuControlBusy=false,staticPolling=false,systemwideBusy=false,systemwideActive=false,staticActive=false,activeMode='';let calls=[],lightingOK=true,fail=false;
        let c={preset:'quiet',gpu:true,radiator:true,caseFans:true},gameState={profiles:{Default:{cooling:c}}};function profileApplicableCooling(c){return c;}function selectedGPU(){return {fan_control:{},fan_diagnostics:{zero_rpm_editable:true}}}function renderGameProfiles(){}function stageDashboardProfile(p,automatic){calls.push('dashboard');assert.equal(automatic,true);}function applyDashboardLightingResult(s){calls.push('lighting snapshot');}function stageProfileCooling(p){calls.push('restore master');}function refreshCoolingHeadings(){}function refreshProfileSummary(){}function syncSettingsProfileSelect(){}async function api(path,data){calls.push(data.operation);if(fail)throw Error('network');return {state:gameState,ok:lightingOK,lighting:{},cooling:c};}async function applyProfileCooling(p,ok){calls.push(['cooling',p.preset,ok]);}
        '''+fn+'''
        (async()=>{$('gameProfileSelect').value='Default';await $('gameProfileApply').onclick();assert.deepEqual(calls,[]);assert.match($('profileCoolingStatus').textContent,/System-wide/);$('masterCoolingConfirm').checked=true;await $('gameProfileApply').onclick();assert.deepEqual(calls,[]);assert.match($('profileCoolingStatus').textContent,/administrator/);$('gpuRememberAdmin').checked=true;
        await $('gameProfileApply').onclick();assert.deepEqual(calls,['apply','dashboard','lighting snapshot',['cooling','quiet',true],'restore master']);assert.equal(gameProfileBusy,false);assert.equal($('gameProfileSelect').disabled,false);
        calls=[];lightingOK=false;await $('gameProfileApply').onclick();assert.deepEqual(calls,['apply','dashboard','lighting snapshot',['cooling','quiet',false],'restore master']);
        calls=[];systemwideActive=true;await $('gameProfileApply').onclick();assert.deepEqual(calls,[]);systemwideActive=false;fail=true;await $('gameProfileApply').onclick();assert.match($('profileCoolingStatus').textContent,/not fully applied/);assert.equal(gameProfileBusy,false);})().catch(e=>{console.error(e);process.exit(1)});'''
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
