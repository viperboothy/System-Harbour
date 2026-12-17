import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles,default_profile,default_cooling

class ProfileDashboardTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.c=SimpleNamespace(config=Path(tmp.name),demo=False,action=Mock(return_value={'ok':True,'sync_summary':'RGB accepted'}))
        self.p=GameProfiles(self.c)
        d=self.p.state();d['profiles']['Game']={**default_profile(),'cooling':{**default_cooling(),'preset':'performance','gpuFloor':55}};d.update(enabled=True,games={'123':'Game'});self.p.save(d)
    def test_partial_edits_preserve_unrelated_fields_and_profiles(self):
        old=self.p.state()['profiles']['Default'];self.p.last='profile:Game'
        self.p.patch_dashboard('Game',{'lighting':{'color':'123abc'}})
        self.p.patch_dashboard('Game',{'cooling':{'caseFloor':75}})
        self.p.patch_dashboard('Game',{'draft':{'duty':'55'}})
        self.p.patch_dashboard('Game',{'draft':{'speed':'slow'}})
        state=GameProfiles(self.c).state()['profiles'];self.assertEqual(state['Default'],old);self.assertEqual(state['Game']['cooling']['gpuFloor'],55);self.assertEqual(state['Game']['cooling']['caseFloor'],75);self.assertEqual(state['Game']['color'],'123abc');self.assertEqual(state['Game']['dashboardDraft'],{'duty':'55','speed':'slow'});self.assertEqual(self.p.last,'profile:Game');self.c.action.assert_not_called()
    def test_invalid_patch_cannot_grant_permissions_or_replace_profiles(self):
        original=self.p.state()
        for patch in ({'draft':{'authorisationDraft':{'gpuFanConfirm':True}}},{'cooling':{'gpuFloor':101}},{'lighting':{'color':'bad'}},{'enabled':True},{'capture_display':100}):
            with self.assertRaises(ValueError):self.p.patch_dashboard('Game',patch)
        with self.assertRaises(ValueError):self.p.patch_dashboard('Missing',{'lighting':{'color':'ffffff'}})
        self.assertEqual(self.p.state(),original);self.c.action.assert_not_called()
    def test_game_and_desktop_selection_without_unvalidated_fan_writes(self):
        self.p.tick(['123']);self.p.tick(['123']);s=self.p.state();self.assertEqual(s['active'],'Game');self.assertIn('performance',s['cooling_status']);self.assertIn('fans unchanged',s['cooling_status']);self.assertEqual(s['switch_revision'],1)
        self.p.tick([]);self.p.tick([]);s=self.p.state();self.assertEqual(s['active'],'Default');self.assertIn('balanced',s['cooling_status']);self.assertEqual(s['switch_revision'],2);self.assertTrue(all(x.args[0]=='sync_rgb' for x in self.c.action.call_args_list))
    def test_lighting_disabled_and_failed_rgb_still_select_cooling(self):
        d=self.p.state();d['profiles']['Game']['lightingEnabled']=False;self.p.save(d);self.p.apply('Game',automatic=True);self.assertEqual(self.p.state()['active'],'Game');self.c.action.assert_not_called()
        self.c.action.return_value={'ok':False};self.p.apply('Default',automatic=True);self.assertEqual(self.p.state()['active'],'Default');self.assertIn('fans unchanged',self.p.state()['cooling_status'])
    def test_display_capture_only_on_compatible_initialized_device(self):
        self.c.selected={'nzxt-kraken':'Kraken'};self.c.kraken_initialized=True;self.c.read_saved_lcd=lambda:{'device':'Kraken','mime':None,'settings':{'mode':'liquid'}}
        self.p.patch_dashboard('Game',{'capture_display':50});self.assertEqual(self.p.state()['profiles']['Game']['display'],{'brightness':50,'mode':'liquid'});self.c.action.assert_not_called()
    def test_ui_patch_is_user_originated_and_auto_does_not_apply_fans(self):
        html=Path(__file__).with_name('interface.html').read_text();self.assertIn('!event.isTrusted',html);self.assertIn("operation:'dashboard_patch',name,patch",html);self.assertIn('stageDashboardProfile(j.profiles[j.active],true)',html);self.assertIn('lastSeenSwitchRevision',html)
if __name__=='__main__':unittest.main()
