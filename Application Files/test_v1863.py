"""System-wide cooling consent is centralised without changing control gates."""
import unittest
from pathlib import Path
from test_v1859 import LayoutParser
import test_master_cooling

SOURCE=Path(__file__).with_name('interface.html').read_text()

class CoolingConsentTests(unittest.TestCase):
    def test_combined_consent_in_authorisation_only(self):
        p=LayoutParser();p.feed(SOURCE)
        for id in ('masterApprovalDetails','masterCoolingConfirm','stopConfirm','hubConfirm','gpuFanConfirm'):
            self.assertEqual(len(p.nodes[id]),1)
            self.assertIn('authorisation',[a.get('data-settings-content') for _,a in p.nodes[id][0][2]])
        self.assertNotIn('checked',p.nodes['masterCoolingConfirm'][0][1])
        main=SOURCE.split('</main>',1)[0]
        for phrase in ('I will supervise idle testing','I approve the supervised GPU session','I authorise System-wide cooling under these conditions','Confirm your fans restart reliably at the selected duty','Confirm by ticking the box only'):
            self.assertNotIn(phrase,main)
        self.assertIn('I approve the supervised GPU session if selected.',SOURCE)
        self.assertIn('All selected hub outputs power case fans only (not pumps or radiators).',SOURCE)
        self.assertIn('radiator fans have already been tested to stop and restart reliably',SOURCE)
    def test_functional_controls_remain_on_dashboard(self):
        p=LayoutParser();p.feed(SOURCE)
        for id in ('masterRadiatorStop','masterStopTemp','masterCoolingApply','masterAuthorisationStatus','fullSpeed','gpuStaticStop'):
            self.assertIn('main',[tag for tag,_ in p.nodes[id][0][2]],id)
        self.assertNotIn('data-open-settings="authorisation"',SOURCE.split('</main>',1)[0])
    def test_status_and_gate(self):
        test_master_cooling.MasterCoolingTests().run_js("$('masterCoolingConfirm').checked=false;await masterCoolingApply();assert.equal(calls.length,0);assert.equal($('masterAuthorisationStatus').textContent,'Authorisation required.');$('masterCoolingConfirm').checked=true;$('gpuRememberAdmin').checked=false;await masterCoolingApply();assert.equal(calls.length,0);assert.equal($('masterAuthorisationStatus').textContent,'GPU administrator approval required.');$('gpuRememberAdmin').checked=true;masterCoolingRefresh();assert.equal($('masterAuthorisationStatus').textContent,'Authorisation confirmed.');assert.equal($('masterCoolingApply').disabled,false);")
