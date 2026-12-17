"""Profile selection summary and non-destructive Default protection."""
import shutil, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles, default_profile, default_cooling
HTML=Path(__file__).with_name('interface.html').read_text()

class ProfileSummaryTests(unittest.TestCase):
    def test_default_survives_omission_with_custom_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=SimpleNamespace(config=Path(tmp),demo=True,action=Mock())
            p=GameProfiles(c); s=p.state()
            custom={**default_profile(),'color':'abcdef','brightness':24,'cooling':{**default_cooling(),'preset':'zero','radiatorStop':True,'stopTemp':26}}
            s['profiles']['Default']=custom;s['profiles']['Other']=default_profile();p.save(s)
            del s['profiles']['Default'];s['desktop']='';p.save(s)
            reloaded=GameProfiles(c).state();self.assertEqual(reloaded['profiles']['Default'],custom);self.assertEqual(reloaded['desktop'],'Default');c.action.assert_not_called()
    def test_other_profiles_can_be_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=GameProfiles(SimpleNamespace(config=Path(tmp),demo=True));s=p.state();s['profiles']['Other']=default_profile();p.save(s);del s['profiles']['Other'];p.save(s);self.assertEqual(list(p.state()['profiles']),['Default'])
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_summary_updates_and_protects_default(self):
        fn=HTML[HTML.index('function profileCoolingLabel('):HTML.index("$('gameProfileSelect').onchange=updateProfileSelection;")]
        js='''const assert=require('node:assert/strict');const nodes={};function $(id){return nodes[id]??={value:'',hidden:false,disabled:false,textContent:''};}let gameProfileBusy=false,gameState={profiles:{Default:{cooling:{preset:'balanced'}},Other:{cooling:{preset:'zero'}}}};'''+fn+'''
        $('gameProfileSelect').value='Default';$('masterCoolingPreset').value='zero';updateProfileSelection();assert.equal($('gameProfileDelete').disabled,true);assert.match($('profileSelectionSummary').textContent,/Zero RPM cooling \\(current selection\\)/);assert.match($('profileSelectionSummary').textContent,/Saved profile: Balanced/);$('profileCoolingStatus').textContent='Cooling failed';$('masterCoolingPreset').value='balanced';refreshProfileSummary();assert.doesNotMatch($('profileSelectionSummary').textContent,/Saved profile:/);assert.equal($('profileCoolingStatus').textContent,'Cooling failed');$('gameProfileSelect').value='Other';$('masterCoolingPreset').value='zero';updateProfileSelection();assert.equal($('gameProfileDelete').disabled,false);assert.doesNotMatch($('profileSelectionSummary').textContent,/Saved profile:/);assert.equal(gameState.profiles.Default.cooling.preset,'balanced');'''
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
    def test_startup_and_change_wiring(self):
        self.assertIn("$('masterCoolingPreset').addEventListener('change',refreshProfileSummary)",HTML)
        self.assertIn('setInterval(refreshProfileSummary,750)',HTML)
        self.assertIn('updateProfileSelection();gpuButtons();',HTML)
        self.assertIn("if(!name||name==='Default'||!confirm(",HTML)
