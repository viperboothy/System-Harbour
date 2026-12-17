"""Dashboard diagnostic text relocation and visible warnings."""
import unittest, shutil, subprocess
from pathlib import Path
from test_v1859 import LayoutParser
import test_master_cooling as master
HTML=Path(__file__).with_name('interface.html').read_text()
class DiagnosticTextCleanup(unittest.TestCase):
    def test_diagnostic_details_moved(self):
        p=LayoutParser();p.feed(HTML)
        for id in ('gpuFanObservation','gpuResponse','radiatorLiveReading','masterCoolingStatus','extDeviceNote','masterGPUCurveTelemetry','masterRadiatorCurveTelemetry'):
            self.assertEqual(len(p.nodes[id]),1,id)
            self.assertIn('developer',[a.get('data-settings-content') for _,a in p.nodes[id][0][2]],id)
    def test_live_readings_and_recovery_still_on_dashboard(self):
        p=LayoutParser();p.feed(HTML)
        for id in ('gpuResponseSummary','masterCoolingSummary','extDeviceSummary','gpuStaticStop','gpuBackgroundStopQuick','fullSpeed','gpuFanResult','overviewGPUFanRPM','fanReading','pumpReading','overviewGPUHotspot','overviewCPUTemperature','liquidReading'):
            self.assertIn('main',[t for t,_ in p.nodes[id][0][2]],id)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_response_summaries(self):
        fn=HTML[HTML.index('function conciseGPUResponse('):HTML.index("{const from=$('gpuResponse'),to=$('gpuResponseSummary')")]
        code="const assert=require('node:assert/strict');"+fn+"""
        assert.equal(conciseGPUResponse(''), '');
        assert.equal(conciseGPUResponse('5/30 s · 1686 RPM · duty 40% · driver mode unknown. No settings drift detected at this sample.'),'Checking fan response…');
        for (const value of ['Reported duty below requested minimum. No automatic override attempted.','30-second check complete · A cooling setting or reported response did not match expectations.','Cooling response not verified. Recovery details are in the report. Do not load the GPU until factory cooling is confirmed.','Could not complete fan response check: GPU disconnected']) assert.match(conciseGPUResponse(value),/Verify factory cooling before GPU load/);
        assert.equal(conciseGPUResponse('Supervised cooling active. Live watchdog monitors cooling; use Stop to restore factory cooling.'),'');
        assert.match(conciseGPUResponse('Static test ended. Verify cooling before load.'),/Verify factory cooling/);
        assert.equal(conciseGPUResponse('Unexpected error'),'Unexpected error');
        """
        r=subprocess.run(['node','-e',code],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
    def test_failed_group_visible(self):
        master.MasterCoolingTests().run_js("failed='cooling';await masterCoolingApply();assert.match($('masterCoolingSummary').textContent,/1 failed/);assert.match($('masterCoolingSummary').textContent,/Diagnostics/);assert.match($('masterCoolingStatus').textContent,/Radiator: FAILED/);")
    def test_restart_warning_visible(self):
        master.MasterCoolingTests().run_js("gpuFanAction=async()=>({ok:true,holding:true,response_check:{status:'zero_rpm_idle_unverified'}});await masterCoolingApply();assert.match($('masterCoolingSummary').textContent,/Fan restart not verified/);")
