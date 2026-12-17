"""Independent profile drafts, optional Steam bindings and save-only semantics."""
import shutil, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles, default_profile
HTML=Path(__file__).with_name('interface.html').read_text()

class ProfileEditorTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_draft_and_atomic_game_merge(self):
        js=HTML[HTML.index('function buildProfileDraft('):HTML.index('function refreshProfileEditor(')]
        subprocess.run(['node','-e',js+'''
const assert=require('node:assert/strict');
const input={name:' Gaming ',effect:'rainbow',color:'#123456',brightness:'70',off:false,preset:'zero',gpu:true,radiator:true,caseFans:false,gpuFloor:'30',radiatorFloor:'20',caseFloor:'',stop:'28',capture:true,lcd:'35',games:['123','456'],manual:'123, 789'};
const draft=buildProfileDraft(input);assert.equal(draft.name,'Gaming');assert.deepEqual(draft.ids,['123','456','789']);assert.equal(draft.profile.cooling.radiatorStop,true);assert.equal(draft.profile.cooling.radiatorFloor,20);assert.equal(draft.profile.cooling.caseFloor,null);assert.deepEqual(draft.capture,{name:'Gaming',brightness:35});
const state={profiles:{Default:{color:'abcdef'},Gaming:{color:'000000'}},games:{'100':'Gaming','123':'Default','999':'Default'},desktop:'Default',enabled:false};const next=mergeProfileDraft(state,draft);assert.deepEqual(next.games,{'123':'Gaming','456':'Gaming','789':'Gaming','999':'Default'});assert.deepEqual(state.games,{'100':'Gaming','123':'Default','999':'Default'});assert.equal(next.enabled,false);assert.deepEqual(next.profiles.Default,state.profiles.Default);
const empty=buildProfileDraft({...input,capture:false,games:[],manual:'',preset:'full',gpuFloor:'bad'});assert.deepEqual(empty.ids,[]);assert.equal(empty.capture,null);assert.equal(empty.profile.cooling.gpuFloor,null);assert.equal(empty.profile.cooling.radiatorStop,false);
for(const patch of [{gpuFloor:'14'},{caseFloor:'15.5'},{manual:'1e5'},{name:'constructor'},{stop:'31'}])assert.throws(()=>buildProfileDraft({...input,...patch}));
'''],check=True)
    def test_editor_has_all_sections_and_no_apply(self):
        from test_v1859 import LayoutParser
        p=LayoutParser();p.feed(HTML);self.assertFalse([k for k,v in p.nodes.items() if len(v)>1]);
        for id in ['gameProfileName','profileEditEffect','profileEditBrightness','profileEditPreset','profileEditGPU','profileEditRadiator','profileEditCase','profileEditStop','profileEditGames','profileEditManualGames','profileEditCaptureLCD','gameProfileSave']:
            self.assertIn('profileEditor',[a.get('id') for _,a in p.nodes[id][0][2]],id)
        editor=HTML[HTML.index('let profileEditingName='):HTML.index('function profileApprovalReason(')]
        self.assertIn('confirm(',editor);self.assertNotIn('masterCoolingApply(',editor);self.assertNotIn("operation:'apply'",editor);self.assertIn('if(!ok)',editor);self.assertIn('gameProfilesLoaded',editor)
    def test_backend_saves_profile_and_game_assignments_without_hardware(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=SimpleNamespace(config=Path(tmp),demo=True,action=Mock(return_value={'ok':True}));p=GameProfiles(c)
            s=p.state();d=default_profile();d['cooling']['preset']='zero';d['cooling']['radiatorStop']=True;d['color']='123456';s['profiles']['Gaming']=d;s['games']={'123':'Gaming','456':'Gaming'};p.save(s)
            q=GameProfiles(c);self.assertEqual(q.data['games'],s['games']);self.assertEqual(q.data['profiles']['Gaming']['cooling']['preset'],'zero');self.assertIn('Default',q.data['profiles']);self.assertFalse(q.data['enabled']);c.action.assert_not_called()
