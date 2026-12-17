import unittest
from pathlib import Path
from types import SimpleNamespace as S
from html.parser import HTMLParser
import hardware_inventory as h
from test_sync_inventory import RAM
from test_external import device
from rgb_sdk import inventory, operate

class Release22Tests(unittest.TestCase):
    def test_exact_ram_model_only(self):
        cat=['ENE SMBus DRAM','ENE Other','NZXT DRAM']
        r=h.recommendations([], [RAM,RAM],cat)
        self.assertEqual([(x['name'],x['confidence'],x['kind']) for x in r],[('ENE SMBus DRAM','exact','ram')])
        self.assertEqual(h.ram_diagnostics([RAM],cat)['matched_detector'],'ENE SMBus DRAM')
        self.assertFalse(h.ram_diagnostics([RAM],cat)['verified_controller'])
        self.assertEqual(h.recommendations([], [RAM],[]),[])
    def test_mixed_and_unknown_not_matched(self):
        for other in [dict(RAM,Manufacturer='Unknown'),dict(RAM,Type='DDR4'),dict(RAM,**{'Part Number':'OTHER'})]:
            self.assertFalse(h.matched_ram_detector([RAM,other],['ENE SMBus DRAM']))
    def test_gpu_native_effects_without_color_write(self):
        d=device('Sapphire',kind='GPU');d.modes += [S(name=x,color_mode=S(name='NONE')) for x in ('Rainbow Wave','Runway','Spectrum Cycle','External Control','Serial')]
        r=inventory([d])[0];names={m['name'] for m in r['modes']}
        self.assertTrue({'Rainbow Wave','Runway','Spectrum Cycle'}<=names)
        self.assertFalse({'External Control','Serial'}&names)
        operate(S(devices=[d]),{'action':'apply','key':r['key'],'mode':'Rainbow Wave'},tuple)
        d.set_mode.assert_called_once_with('Rainbow Wave',save=False);d.set_color.assert_not_called()
    def test_gpu_does_not_invent_effects(self):
        d=device(kind='GPU');r=inventory([d])[0]
        with self.assertRaises(ValueError): operate(S(devices=[d]),{'action':'apply','key':r['key'],'mode':'Runway'},tuple)
        d.set_mode.assert_not_called()
    def test_dashboard_groups_and_visibility(self):
        s=Path(__file__).with_name('interface.html').read_text()
        self.assertLess(s.index('id="lightingGroup"'),s.index('id="syncPanel"'))
        self.assertLess(s.index('id="coolingGroup"'),s.index('id="hubSpeedPanel"'))
        self.assertLess(s.index('id="hubSpeedPanel"'),s.index('id="displayGroup"'))
        self.assertLess(s.index('id="displayGroup"'),s.index('id="lcdPanel"'))
        self.assertIn('group.hidden=!Array.from(group.querySelectorAll',s)
