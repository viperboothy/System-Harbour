"""Read-only health/monitoring, setup persistence and branding regression tests."""
import shutil, subprocess, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from portable import PortableController
from test_v1859 import LayoutParser

ROOT=Path(__file__).parent
HTML=(ROOT/'interface.html').read_text()

class HealthAndSetupTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_health_no_false_ok_and_zero_rpm(self):
        js=HTML.split('function healthObservations(',1)[1].split('function renderHealth(',1)[0]
        subprocess.run(['node','-e',"const assert=require('node:assert/strict');function healthObservations("+js+"""
const cap={kraken:'available',gpu_monitoring:'available',gpu_cooling:'available'};
const h=(r,name)=>healthObservations(r,cap,'Connected').find(x=>x.name===name).state;
assert.equal(h(null,'CPU package'),'unknown');assert.equal(h({},'Competing GPU software'),'unknown');
assert.equal(h({rad:0,radDuty:0},'Radiator fans'),'unknown');assert.equal(h({rad:0,radDuty:20},'Radiator fans'),'attention');
assert.equal(h({pump:0},'AIO pump'),'attention');assert.equal(h({pump:1100},'AIO pump'),'observed');
assert.equal(h({cpu:92},'CPU package'),'attention');assert.equal(h({liquid:46},'Coolant'),'attention');
assert.equal(h({conflicts:['LACT']},'Competing GPU software'),'attention');assert.equal(h({conflicts:[]},'Competing GPU software'),'observed');
assert.equal(h({},'Storage health'),'unknown');assert(!healthObservations(null,{kraken:'absent',gpu_monitoring:'absent',gpu_cooling:'absent'},'absent').some(r=>r.name==='AIO pump'));
"""],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_monitor_windows_and_stats(self):
        js=HTML.split('function monitorWindow(',1)[1].split('function latestMonitoring(',1)[0]
        subprocess.run(['node','-e',"const assert=require('node:assert/strict');function monitorWindow("+js+"""
const samples=[{t:0,cpu:10},{t:10,cpu:0},{t:15,cpu:null},{t:20,cpu:60},{t:22,cpu:200},{t:25,cpu:30},{t:27,cpu:80}];
const points=monitorWindow(samples,25,15);assert.equal(points.length,5);assert.deepEqual(monitorStatistics(points,'cpu'),{min:0,avg:30,max:60,count:3});assert.equal(monitorStatistics(points,'gpu'),null);
"""],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_setup_skips_confirmed_absence_not_unknown(self):
        js=HTML.split('function wizardSteps(',1)[1].split('function renderWizard(',1)[0]
        subprocess.run(['node','-e',"const assert=require('node:assert/strict');function wizardSteps("+js+"""
const missing={kraken:'absent',fan:'absent',rgb:'absent'};
assert.deepEqual(wizardSteps(missing,'absent','absent').map(x=>x[2]),['hardware','authorisation','profiles']);assert.equal(wizardSteps({},'unknown','unknown').length,6);assert.equal(wizardSteps({...missing,kraken:'available'},'absent','absent').length,5);
"""],check=True)
    def test_preference_persistence_and_upgrade(self):
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            c.save_control_preferences({'masterCoolingPreset':'zero','rememberAuthorisationSelections':True})
            c.save_control_preferences({'setupCompleted':True,'monitorRange':'3600','monitorSensor':'cpu'})
            state=PortableController(config=d,demo=True).control_preferences
            self.assertEqual(state,{'masterCoolingPreset':'zero','rememberAuthorisationSelections':True,'setupCompleted':True,'monitorRange':'3600','monitorSensor':'cpu'})
            with self.assertRaises(ValueError):c.save_control_preferences({'setupCompleted':'true'})
    def test_optional_duty_telemetry(self):
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True);c.action('scan')
            with patch.object(c,'run',return_value={'ok':True,'output':'Liquid temperature 26.4 °C\nPump speed 1145 rpm\nPump duty 25 %\nFan speed 0 rpm\nFan duty 20 %'}):
                r=c.live_readings()['readings']['nzxt-kraken']['values'];self.assertEqual(r['fan_duty'],20);self.assertEqual(r['pump_duty'],25);self.assertEqual(r['fan'],0)
    def test_ui_ids_unique_and_branding(self):
        parser=LayoutParser();parser.feed(HTML)
        self.assertFalse([key for key,nodes in parser.nodes.items() if len(nodes)>1])
        for id in ['showHealth','healthPage','monitorRange','monitorSensor','setupWizard','aboutSystemHarbour','openSetupWizard']:
            self.assertIn(id,parser.nodes)
        self.assertIn('System Harbour',(ROOT/'install.sh').read_text());self.assertIn('nzxt-rgb-controller',(ROOT/'install.sh').read_text())
        self.assertTrue((ROOT.parent/'Install System Harbour.desktop').is_file());self.assertTrue((ROOT.parent/'Run System Harbour.desktop').is_file())
