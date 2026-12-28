"""Profile management preserves private media and assignments without hardware."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from game_profiles import GameProfiles, default_profile
from reliability import save_startup, startup_settings


class ProfileManagement(TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.c=SimpleNamespace(config=self.root,demo=True,action=Mock(return_value={'ok':True}),
                               selected={'nzxt-kraken':'Pump'},kraken_initialized=True,
                               read_saved_lcd=lambda:{'device':'Pump','mime':None,'settings':{'mode':'liquid'}})
        self.p=GameProfiles(self.c)
        d=self.p.state()
        d['profiles']['Home']=default_profile()
        d.update(games={'2':'Home'},applications={'exe:/test':'Home'},desktop='Home',enabled=True,
                 schedule={'profile':'Home','start':'22:00','end':'05:00'})
        self.p.save(d,{'name':'Home','brightness':0})
        save_startup(self.root,True,{'enabled':True,'name':'Home'},self.p.data['profiles'])

    def test_rename_all_rules_preserves_screen_and_avoids_replay(self):
        for _ in range(2): self.p.tick(['2'])
        s=self.p.organise('rename','Home','New',self.p.revision)
        for _ in range(2): self.p.tick(['2'])
        self.assertEqual(self.c.action.call_count,1)
        self.assertEqual(s['active'],'New')
        self.assertEqual(s['games'],{'2':'New'})
        self.assertEqual(s['applications'],{'exe:/test':'New'})
        self.assertEqual(s['desktop'],'New')
        self.assertEqual(s['schedule']['profile'],'New')
        self.assertEqual(startup_settings(self.root,True)['name'],'New')
        stored=GameProfiles(self.c).data['profiles']
        self.assertNotIn('Home',stored)
        self.assertEqual(stored['New']['display']['record']['settings']['mode'],'liquid')
        self.assertEqual(stored['New']['display']['brightness'],0)

    def test_duplicate_copies_private_data_without_copying_rules(self):
        s=self.p.organise('duplicate','Home','Copy',self.p.revision)
        self.assertEqual(s['profiles']['Home'],s['profiles']['Copy'])
        self.assertEqual(s['games'],{'2':'Home'})
        self.assertEqual(s['applications'],{'exe:/test':'Home'})
        self.assertEqual(s['desktop'],'Home')
        self.assertEqual(s['schedule']['profile'],'Home')
        self.assertEqual(startup_settings(self.root,True)['name'],'Home')
        self.assertEqual(self.p.data['profiles']['Copy']['display']['record']['device'],'Pump')
        self.assertNotIn('device',s['profiles']['Copy']['display'])
        self.p.patch_dashboard('Copy',{'lcd_brightness':55})
        self.assertEqual(self.p.data['profiles']['Home']['display']['brightness'],0)
        self.p.organise('duplicate','Default','From default',self.p.revision)
        self.c.action.assert_not_called()

    def test_invalid_names_stale_revision_and_protected_default(self):
        rev=self.p.revision; before=self.p.path.read_bytes()
        for args in [('rename','Home','Default',rev),('rename','Default','Moved',rev),('duplicate','Home','Home',rev),
                     ('duplicate','Home','Bad\nkey',rev),('rename','Home','Moved',rev-1),('delete','Home','X',rev)]:
            with self.assertRaises(ValueError): self.p.organise(*args)
        self.assertEqual(before,self.p.path.read_bytes())
        self.c.action.assert_not_called()

    def test_explicit_approval_cannot_be_transferred_by_rename(self):
        path=self.root/'demo-startup-gpu.json'
        path.write_text(json.dumps({'name':'Home'}))
        with self.assertRaisesRegex(ValueError,'Disable automatic GPU'):
            self.p.organise('rename','Home','New',self.p.revision)
        self.assertEqual(self.p.data['desktop'],'Home')

    def test_failed_rename_reverts_startup_choice(self):
        self.p.path.write_bytes(b'{}')
        with self.assertRaises(ValueError): self.p.organise('rename','Home','New',self.p.revision)
        self.assertEqual(startup_settings(self.root,True)['name'],'Home')

    def test_comparison_keeps_zero_and_omits_identifiers(self):
        if not shutil.which('node'): self.skipTest('Node required')
        html=Path(__file__).with_name('interface.html').read_text()
        logic=html[html.index('function profileCoolingLabel('):html.index('function refreshProfileSummary(')]
        logic+=html[html.index('function profileDifferences('):html.index('function renderProfileOrganiser(')]
        subprocess.run(['node','-e',logic+"""
const assert=require('assert');
const left={cooling:{gpuFloor:0},display:{brightness:0},individualLighting:{'sdk:secret':{policy:'leave'}}};
const right={cooling:{gpuFloor:40},display:{brightness:100}};
const rows=profileDifferences(left,right).join(' ');
assert.match(rows,/0% brightness → 100% brightness/);
assert.match(rows,/0% → 40%/);
assert.doesNotMatch(rows,/secret/);
"""],timeout=10,check=True)

    def test_open_comparison_refreshes_on_dashboard_save(self):
        if not shutil.which('node'): self.skipTest('Node required')
        html=Path(__file__).with_name('interface.html').read_text()
        logic=html[html.index('function queueProfilePatch('):html.index('function selectedProfileName(')]
        subprocess.run(['node','-e',logic+"""
const assert=require('assert'),els={profileOrganiser:{open:true},profileAutoSaveStatus:{}};
const $=id=>els[id],gameProfilesLoaded=true;
let gameState={profiles:{Default:{off:false}}},profilePatchQueue=Promise.resolve(),profilePatchPending=0;
let rendered=[];
function renderProfileOrganiser(){rendered.push(gameState.profiles.Default.off);}
function refreshProfileSummary(){}
async function api(path,data){return {state:{profiles:{Default:data.patch.lighting}}};}
(async()=>{
 assert(await queueProfilePatch('Default',{lighting:{off:true}}));
 assert.deepEqual(rendered,[true]);
 els.profileOrganiser.open=false;
 assert(await queueProfilePatch('Default',{lighting:{off:false}}));
 assert.deepEqual(rendered,[true]);
})().catch(error=>{console.error(error);process.exit(1)});
"""],timeout=10,check=True)
