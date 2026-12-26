"""RAM access workflow, using synthetic inventory and an isolated OpenRGB configuration."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from managed_rgb import ManagedRGB
from portable import PortableController
import ram_access
from ram_access import DETECTOR
from test_sync_inventory import RAM

GPU = 'Sapphire Radeon RX 9070 XT Pure'
NAMES = [DETECTOR, GPU]
SCAN = dict(approved=True, auto_config=True, automatic=True, unified=True,
            start_on_launch=True, detectors=NAMES, auto_close=False)
OFF = dict(off=True, brightness=0, color='000000', effect='rainbow')


class RamRepairTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root/'master-lighting.json').write_text(json.dumps(OFF))
        with patch('portable.find_liquidctl', return_value=None):
            self.c = PortableController(config=root)
        self.c.save_startup({'openrgb':True})
        self.e = self.c.external
        self.m = self.e.manager = ManagedRGB(root/'managed')
        self.m.config.mkdir(parents=True)
        self.e.venv = root/'venv'
        (self.e.venv/'bin').mkdir(parents=True)
        (self.e.venv/'bin/python').touch()
        binary = self.m.base/'OpenRGB.AppImage'
        binary.touch()
        binary.chmod(0o700)
        self.m.atomic_json(self.m.config/'OpenRGB.json', {'Detectors':{'detectors':{
            'NZXT':False, GPU:True, DETECTOR:False}}})
        self.m.atomic_json(self.m.base/'approved-detectors.json', [GPU])
        self.assertTrue(self.m.remember_verified())
        self.access = dict(rule='absent', supported=True, accessible=False, message='Use Repair RAM RGB')
        self.e.inventory = {'ram':[RAM,RAM], 'ram_diagnostics':{'access':self.access, 'matched_detector':DETECTOR},
                            'suggestions':[dict(kind=k, name=n, confidence='exact')
                                           for k,n in zip(('ram','gpu'),NAMES)]}
        self.e.devices = [dict(type='GPU', name='GPU', usable=True, nzxt=False)]
        self.check = self.mock(self.e, 'check_inventory', return_value=[])
        self.mock(self.m, 'listening', return_value=False)
        self.mock(self.m, 'other_running', return_value=False)
        self.mock(self.m, 'flags')
        self.start = self.mock(self.m, 'start', return_value='Started')
        self.stop = self.mock(self.m, 'stop')
        self.sdk = self.mock(self.e, 'sdk_request')
        self.change = self.mock(ram_access, 'request', return_value='Access confirmed')

    def mock(self, obj, name, **kwargs):
        patcher = patch.object(obj, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def assert_unchanged(self):
        self.assertEqual(self.m.verified_detectors(), [GPU])
        self.assertEqual(self.m.approved_detectors(), [GPU])
        self.assertTrue(self.c.startup_options['openrgb'])
        self.assertEqual(self.c.master_lighting, OFF)
        self.assertEqual(json.loads(self.c.master_path.read_text()), OFF)
        self.stop.assert_not_called()
        self.start.assert_not_called()
        self.sdk.assert_not_called()

    def test_no_prompt_without_separate_explicit_approval(self):
        for settings in ({}, {'operation':'install','confirmed':1}, {'operation':'other','confirmed':True}):
            self.assertFalse(self.c.action('external_ram_access',settings)['ok'])
        self.e.demo = True
        self.assertFalse(self.c.action('external_ram_access',dict(operation='install',confirmed=True))['ok'])
        self.change.assert_not_called()
        self.assert_unchanged()

    def test_no_automatic_privilege_change_or_scan_when_access_was_lost(self):
        self.e.scan_attempted = True
        result = self.c.action('external_repair_all',SCAN)
        self.assertFalse(result['ok'])
        self.assertIn('Repair RAM RGB',result['external']['message'])
        self.assertIn('Repair RAM RGB',result['external']['pending_lighting'][0]['reason'])
        self.change.assert_not_called()
        self.assert_unchanged()

    def test_disappearing_adapter_cannot_start_repair_scan(self):
        for state in (None,dict(self.access,supported=False),dict(self.access,accessible=True,rule='conflict')):
            self.e.inventory['ram_diagnostics']['access'] = state
            result = self.c.action('external_repair_all',dict(SCAN, require_ram_access=True))
            self.assertFalse(result['ok'])
            self.assertIn('No scan',result['external']['message'])
            self.assert_unchanged()

    def test_startup_flags_inaccessible_ram_even_after_gpu_only_fallback(self):
        with patch.object(self.e,'startup',return_value=[dict(ok=True,output='GPU ready')]), \
                patch.object(self.e,'check_backend_version',return_value=[]):
            result = self.c.action('external_startup')
        self.assertTrue(result['ok'])
        self.assertTrue(result['results'][-1]['pending'])
        self.assertIn('Repair RAM RGB', result['external']['message'])
        self.change.assert_not_called()
        self.assert_unchanged()

    def test_cancelled_authentication_refreshes_inventory_and_preserves_gpu(self):
        self.change.side_effect = ValueError('Cancelled')
        result = self.c.action('external_ram_access',dict(operation='install',confirmed=True))
        self.assertFalse(result['ok'])
        self.assertIn('Cancelled',result['external']['message'])
        self.assertEqual(self.check.call_count,2)
        self.assert_unchanged()

    def test_permission_change_alone_does_not_restart_or_write_lights(self):
        for operation in ('install','remove'):
            result = self.c.action('external_ram_access',dict(operation=operation,confirmed=True))
            self.assertTrue(result['ok'])
            self.change.assert_called_with(operation,[RAM,RAM])
            self.assert_unchanged()

    def test_separate_approved_scan_restores_both_modules_and_verification(self):
        self.access.update(accessible=True,rule='installed')
        self.sdk.return_value = dict(ok=True,message='Devices',devices=self.e.devices+[
            dict(type='DRAM', name='RAM '+str(n), usable=True, nzxt=False) for n in (1,2)])
        with patch('external_rgb.ensure_bridge',return_value='Ready'):
            result = self.c.action('external_repair_all',SCAN)
        self.assertTrue(result['ok'],result['results'])
        self.start.assert_called_once_with(True)
        self.sdk.assert_called_once_with(self.e.venv/'bin/python',{'action':'scan'})
        self.assertEqual(self.m.verified_detectors(),NAMES)
        self.assertEqual(self.m.approved_detectors(),NAMES)
        self.assertEqual(len(result['external']['devices']),3)
        self.assertTrue(result['startup_options']['openrgb'])
        self.assertEqual(result['master_lighting'],OFF)
        self.assertEqual(json.loads(self.c.master_path.read_text()),OFF)
        self.change.assert_not_called()


class RamControlsTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js required for UI workflow tests')
    def test_permission_and_scan_are_independent(self):
        html = Path(__file__).with_name('interface.html').read_text()
        controls = html[html.index('function ramCoverage('):html.index("$('extConfigure').onclick=")]
        # Run the shipped event handlers with a small fake DOM and an action recorder.
        script = """
const assert=require('node:assert/strict');
const controls={},$=id=>controls[id]??={};
let busy=false, detectorEdited=false, prompts=[],calls=[];
const confirm=()=>prompts.shift();
const access={accessible:false,supported:true,rule:'absent',message:'Access'};
const external={inventory:{ram:[{},{}],ram_diagnostics:{access,matched_detector:'RAM'}},
 automatic_plan:['GPU','RAM'],devices:[{type:'GPU',usable:true}],backend:{approved_detectors:['GPU']}};
async function action(name,options){
 calls.push([name,options]);
 if(name==='external_ram_access'){
  assert.equal(options.confirmed,true);
  access.accessible=true;
  access.rule=options.operation==='install'?'installed':'absent';
 }
 return {ok:true,external,results:[]};
}
""" + controls + """
(async()=>{
 renderRamAccess(external);
 assert.equal($('ramAccessRepair').textContent,'Repair RAM RGB');
 prompts=[false];
 await $('ramAccessRepair').onclick();
 assert.equal(calls.length,0);
 prompts=[true,false];
 await $('ramAccessRepair').onclick();
 assert.deepEqual(calls.map(c=>c[0]),['external_ram_access']);
 $('startupRGB').checked=false;
 prompts=[true];calls=[];
 await $('ramAccessRepair').onclick();
 assert.equal(calls[0][0],'external_repair_all');
 assert.equal(calls[0][1].start_on_launch,false);
 assert.equal(calls[0][1].auto_close,false);
 assert.equal(calls[0][1].require_ram_access,true);
 assert.deepEqual(calls[0][1].detectors,['GPU','RAM']);
 access.accessible=false; access.rule='absent';
 prompts=[true,true,true];calls=[];
 await $('extAutomatic').onclick();
 assert.deepEqual(calls.map(c=>c[0]),['external_auto_prepare','external_ram_access','external_repair_all']);
 assert.equal(calls[2][1].start_on_launch,true);
 assert.equal(calls[2][1].require_ram_access,true);
 access.rule='absent';
 external.devices.push({type:'DRAM',usable:true},{type:'DRAM',usable:true});
 renderRamAccess(external);
 assert.equal($('ramAccessRepair').textContent,'Keep RAM access after restart');
 prompts=[true];calls=[];
 await $('ramAccessRepair').onclick();
 assert.deepEqual(calls.map(c=>c[0]),['external_ram_access']);
 renderRamAccess(external);
 assert.equal($('ramAccessRepair').hidden,true);
 assert.equal($('ramAccessRemove').hidden,false);
 prompts=[true];calls=[];
 await $('ramAccessRemove').onclick();
 assert.deepEqual(calls,[['external_ram_access',{operation:'remove',confirmed:true}]]);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(['node','-'],input=script,capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
