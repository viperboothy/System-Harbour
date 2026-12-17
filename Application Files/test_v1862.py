"""Centralised approval preferences, retained safety gates and diagnostics separation."""
from pathlib import Path
import unittest
from test_v1859 import LayoutParser
import test_master_cooling

SOURCE=Path(__file__).with_name('interface.html').read_text()

class AuthorisationLayoutTests(unittest.TestCase):
    def setUp(self):
        self.p=LayoutParser();self.p.feed(SOURCE)
    def page(self,id):
        self.assertEqual(len(self.p.nodes[id]),1,id)
        return next((a['data-settings-content'] for _,a in self.p.nodes[id][0][2] if 'data-settings-content' in a),None)
    def test_all_approval_preferences_centralised(self):
        for id in ['gpuFanConfirm','gpuRememberAdmin','gpuStopLact','masterCoolingConfirm','stopConfirm','lowConfirm','hubConfirm','gpuSystemwideConfirm','extReadRam','extAutoClose','extAutoConfig','extApproved','rememberLCD']:
            self.assertEqual(self.page(id),'authorisation',id)
    def test_no_implicit_new_approvals(self):
        for id in ['gpuFanConfirm','gpuRememberAdmin','gpuStopLact','masterCoolingConfirm','stopConfirm','lowConfirm','hubConfirm','gpuSystemwideConfirm','extReadRam','extAutoClose','extApproved']:
            self.assertNotIn('checked',self.p.nodes[id][0][1],id)
        self.assertNotIn("$('gpuRememberAdmin').checked=true",SOURCE)
    def test_diagnostics_not_in_cooling(self):
        self.assertNotIn('>GPU diagnostics &amp; troubleshooting</button>',SOURCE)
        for id in ['gpuTroubleshooting','gpuBaseline','gpuResponseCopy','gpuCapabilities']:
            self.assertEqual(self.page(id),'developer')
        self.assertEqual(self.page('gpuFactoryAll'),'cooling')
    def test_dashboard_stop_and_profile_options_retained(self):
        for id in ['gpuStaticStop','gpuBackgroundStopQuick','fullSpeed','masterRadiatorStop','gpuCurveZero','gpuFanApply','masterCoolingApply','hubFanApply','applyCooling']:
            self.assertIsNone(self.page(id),id)
        self.assertEqual(SOURCE.split('</main>',1)[0].count('data-open-settings="authorisation"'),0)
        self.assertIn('data-settings-page="authorisation"',SOURCE)
    def test_hardware_actions_preserve_explicit_confirmation(self):
        self.assertIn("confirmed:$('hubConfirm').checked",SOURCE)
        self.assertIn("confirmed:$('stopConfirm').checked,low_confirmed:$('lowConfirm').checked",SOURCE)
        self.assertIn("approved:$('extApproved').checked,auto_close:$('extAutoClose').checked",SOURCE)
        self.assertIn("remember_admin:$('gpuRememberAdmin').checked",SOURCE)
    def test_master_gpu_requires_explicit_remembered_approval(self):
        test_master_cooling.MasterCoolingTests().run_js("$('gpuRememberAdmin').checked=false;await masterCoolingApply();assert.equal(calls.length,0);assert.equal($('gpuRememberAdmin').checked,false);$('masterGPU').checked=false;await masterCoolingApply();assert.deepEqual(calls.map(x=>x[0]),['kraken_status','cooling','hub_fan_speed','hub_fan_status']);")
