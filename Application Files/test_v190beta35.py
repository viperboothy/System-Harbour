"""Saved LACT-only takeover approval at qualified startup; no actual service calls."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
import test_v190beta33 as startup_fixture

HTML=Path(__file__).with_name('interface.html').read_text()

# Reuse the real backend startup fixture without adding its base test methods
# to the discovery namespace as a second imported test class.
class LACTStartupConsentTests(unittest.TestCase):
    def setUp(self):
        self.fixture=startup_fixture.AutoGPUStartupTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f=self.fixture
        self.f.arm()
        self.f.c.control_preferences['authorisationDraft']['gpuStopLact']=True
        self.f.new_launch()

    def test_remembered_lact_service_approval_is_forwarded(self):
        self.f.conflicts.return_value=['lact','lactd','lactd.service']
        result=self.f.s.start(True)
        self.assertIn('LACT service stop authorised',result['message'])
        self.assertTrue(json.loads(self.f.request.call_args.args[2])['stop_lact'])
        self.f.s.start(True)
        self.f.request.assert_called_once()

    def test_never_stops_unrelated_tools_or_unmanaged_lact(self):
        for conflicts in (['lactd.service','corectrl'],['lact'],['lactd'],['coolercontrold']):
            self.f.new_launch();self.f.conflicts.return_value=conflicts
            self.assertIn('Competing GPU cooling software detected',self.f.s.start(True)['message'])
        self.f.request.assert_not_called()

    def test_saved_checkbox_must_be_explicitly_true(self):
        self.f.c.control_preferences['authorisationDraft']['gpuStopLact']=False
        self.f.conflicts.return_value=['lactd.service']
        self.assertIn('Competing GPU cooling software detected',self.f.s.start(True)['message'])
        self.f.request.assert_not_called()

    def test_idle_preflight_still_required_before_a_takeover(self):
        self.f.conflicts.return_value=['lactd.service']
        self.f.obs.return_value={**self.f.obs.return_value,'utilization':90}
        self.assertIn('not confirmed idle',self.f.s.start(True)['message'])
        self.f.request.assert_not_called()

    def test_permission_forwarded_to_root_recheck_if_conflict_appears_later(self):
        self.assertIn('launched',self.f.s.start(True)['message'])
        self.assertTrue(json.loads(self.f.request.call_args.args[2])['stop_lact'])

    def test_approved_advice_points_to_cooling_not_redundant_authorisation(self):
        if not shutil.which('node'):self.skipTest('Node required')
        fn=HTML[HTML.index('function lactConflictAdvice('):HTML.index('function renderHealth(')]
        js="""const assert=require('node:assert/strict');"""+fn+"""
const approved=lactConflictAdvice(['lact','lactd.service'],true,true);
assert.equal(approved.state,'attention');assert.equal(approved.detail,'LACT');assert.equal(approved.action,'cooling');
assert(approved.recommendation.includes('not merely when the checkbox is ticked'));
assert(approved.recommendation.includes('qualified GPU auto-start'));
assert(lactConflictAdvice(['lactd.service'],true,false).recommendation.includes('Remember authorisation'));
assert(lactConflictAdvice(['lact'],true,true).recommendation.includes('Close LACT manually'));
assert(lactConflictAdvice(['lactd.service','corectrl'],true,true).recommendation.includes('other listed cooling tools manually'));
assert(lactConflictAdvice(['lactd.service'],false,false).recommendation.includes('approve automatic stopping'));
assert.equal(lactConflictAdvice([],true,true).state,'observed');
assert.equal(lactConflictAdvice(null,true,true).state,'unknown');
assert.equal(lactConflictAdvice(['lact-daemon','lactd.service'],true,true).detail,'LACT');
"""
        result=subprocess.run(['node','-e',js],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

