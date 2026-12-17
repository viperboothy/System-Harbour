import tempfile, unittest
from unittest.mock import patch
from beta_features import thermal_colour, validate_thermal_rules, ThermalLighting, lighting_targets
from game_profiles import GameProfiles, default_profile
from portable import PortableController
from reliability import validate_backup

STOPS=[{'temperature':30,'colour':'0000ff'},{'temperature':70,'colour':'ff0000'}]
RULE={'target':'sdk:ram1','sensor':'cpu','brightness':80,'stops':STOPS,'transition':'blend'}

class CustomTemperatureTests(unittest.TestCase):
    def test_blend_clamp_and_brightness(self):
        self.assertEqual(thermal_colour('cpu',50,100,STOPS,'blend'),'800080')
        self.assertEqual(thermal_colour('cpu',50,50,STOPS,'blend'),'400040')
        self.assertEqual(thermal_colour('cpu',10,100,STOPS,'blend'),'0000ff')
        self.assertEqual(thermal_colour('cpu',90,100,STOPS,'blend'),'ff0000')
        self.assertEqual(thermal_colour('cpu',50,100,STOPS,'step'),'0000ff')
    def test_invalid_stops_and_transition(self):
        for stops in ([],STOPS[::-1],[STOPS[0],STOPS[0]],[STOPS[0],{'temperature':126,'colour':'ffffff'}],[STOPS[0],{'temperature':60,'colour':'bad'}]):
            with self.assertRaises(ValueError): validate_thermal_rules([{**RULE,'stops':stops}])
        with self.assertRaises(ValueError):validate_thermal_rules([{**RULE,'transition':'automatic'}])
        with self.assertRaises(ValueError):validate_thermal_rules([RULE,RULE])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.c=PortableController(config=self.tmp.name,demo=True);self.c.action('startup');self.c.action('external_scan');self.p=GameProfiles(self.c)
    def test_profile_roundtrip_and_ordinary_edit_preserve(self):
        state=self.p.state();state['profiles']['Game']={**default_profile(),'thermalLighting':[RULE]};self.p.save(state)
        other=GameProfiles(self.c);self.assertEqual(other.state()['profiles']['Game']['thermalLighting'],[RULE]);state=other.state();state['profiles']['Game']=default_profile();other.save(state);self.assertEqual(other.state()['profiles']['Game']['thermalLighting'],[RULE]);state=other.state();state['profiles']['Game']['thermalLighting']=[];other.save(state);self.assertEqual(other.state()['profiles']['Game']['thermalLighting'],[])
    def test_backup_data_only_no_auto(self):
        state=self.p.state();state['profiles']['Default']['thermalLighting']=[RULE];state['enabled']=True
        out=validate_backup({'schema':1,'demo':True,'profiles':state,'controls':{}},True)
        self.assertFalse(out['profiles']['enabled']);self.assertEqual(out['profiles']['profiles']['Default']['thermalLighting'],[RULE])
    def test_absent_saved_target_rejected_without_writes(self):
        t=ThermalLighting();self.c.external.devices=[]
        with patch.object(self.c,'run') as run,patch.object(self.c.external,'action') as sdk:
            with self.assertRaises(ValueError):t.request({'operation':'start','confirmed':True,'rules':[RULE]},self.p,self.c)
            run.assert_not_called();sdk.assert_not_called()
    def test_custom_colour_sent_only_to_target(self):
        t=ThermalLighting(clock=lambda:1000,wall=lambda:1000)
        t.request({'operation':'start','confirmed':True,'rules':[RULE]},self.p,self.c)
        with patch.object(self.c,'run') as run,patch.object(self.c.external,'action',wraps=self.c.external.action) as sdk:
            state=t.request({'operation':'sample','timestamp':1000,'temperatures':{'cpu':50}},self.p,self.c)
            self.assertTrue(state['active']);run.assert_not_called();sdk.assert_called_once();self.assertEqual(sdk.call_args.args[1]['key'],'ram1');self.assertEqual(sdk.call_args.args[1]['color'],'660066')
    def test_saved_rules_do_not_activate_automatically(self):
        state=self.p.state();state['profiles']['Default']['thermalLighting']=[RULE];self.p.save(state)
        with patch.object(self.c,'action',wraps=self.c.action) as action:
            self.p.apply('Default',automatic=True)
            calls=action.call_args_list; self.assertEqual([c.args[0] for c in calls],['sync_rgb','apply']);self.assertTrue(calls[0].args[1]['rgb_only']);self.assertEqual(calls[1].args[1]['colors'],['8000ff']);self.assertIn('supervised start',self.p.state()['status'])
