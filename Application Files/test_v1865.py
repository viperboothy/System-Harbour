"""Dashboard consolidation and telemetry checks."""
import unittest, subprocess, shutil
from pathlib import Path
from test_v1859 import LayoutParser
import test_master_cooling as master
HTML=Path(__file__).with_name('interface.html').read_text()
class DashboardConsistency(unittest.TestCase):
    def test_settings_relocation(self):
        p=LayoutParser();p.feed(HTML)
        for page,ids in [('general',['startupInit','desktopLogin','desktopTray']),('profiles',['gameProfileSave','gameProfileDelete','gameAssign','settingsGameProfileSelect']),('lcd',['gifPrep','simpleGIF','optimiseGIF'])]:
            for id in ids:
                self.assertEqual(len(p.nodes[id]),1,id)
                self.assertIn(page,[a.get('data-settings-content') for _,a in p.nodes[id][0][2]],id)
        self.assertIn('readingsPanel',[a.get('id') for _,a in p.nodes['overviewGPUFanRPM'][0][2]])
        for id in ['externalPanel','channelPanel','customPanel','savedPanel']:
            self.assertIn('extraLighting',[a.get('id') for _,a in p.nodes[id][0][2]])
        self.assertFalse(any(len(v)!=1 for v in p.nodes.values()))
    def test_gpu_rpm_fresh_zero_missing_stale(self):
        master.MasterCoolingTests().run_js("const now=Date.now()/1000;masterCurvePreview.gpuTimestamp=now;g.rpm=1687;masterCoolingRefresh();assert.equal($('overviewGPUFanRPM').textContent,'1,687 RPM');g.rpm=0;masterCoolingRefresh();assert.equal($('overviewGPUFanRPM').textContent,'0 RPM');g.rpm=null;masterCoolingRefresh();assert.equal($('overviewGPUFanRPM').textContent,'—');g.rpm=1200;masterCurvePreview.gpuTimestamp=now-30;masterCoolingRefresh();assert.equal($('overviewGPUFanRPM').textContent,'—');")
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_absent_hardware_policy(self):
        fn=HTML.split('function absentDashboardPanels(',1)[1].split('function renderDashboard(',1)[0]
        js="const assert=require('node:assert/strict');function absentDashboardPanels("+fn+"\nconst s={portable:true,scan_ok:true,devices:[]};assert(absentDashboardPanels(s,true).includes('coolingPanel'));assert(!absentDashboardPanels(s,true).includes('gpuControlPanel'));assert.deepEqual(absentDashboardPanels(s,false),[]);assert.deepEqual(absentDashboardPanels({...s,scan_ok:false},true),[]);s.devices=[{usable:false,caps:{kraken:true,fan:true,rgb:['sync']}}];assert.deepEqual(absentDashboardPanels(s,true),[]);"
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
    def test_failed_scan_not_confirmed_absent(self):
        from portable import PortableController
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True);self.assertFalse(c.state()['scan_ok']);c.scan();self.assertTrue(c.state()['scan_ok'])

    def test_sensor_history_panel_persists_only_boolean_disclosure_state(self):
        from portable import PortableController
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            key='open.timelinePanel'
            for flag in (True,False):
                c.action('dashboard_ui_preferences',{key:flag})
                c=PortableController(config=d,demo=True)
                self.assertIs(c.state()['dashboard_ui'][key],flag)
            for setting in ({key:1},{'open.unlistedPanel':True}):
                with self.assertRaises(ValueError):
                    c.action('dashboard_ui_preferences',setting)

    def test_compact_sidebar_is_a_separate_boolean_preference(self):
        from portable import PortableController
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            controller = PortableController(config=d, demo=True)
            for compact in (True,False):
                controller.action('dashboard_ui_preferences',{'compactRail':compact})
                controller = PortableController(config=d, demo=True)
                self.assertEqual(controller.state()['dashboard_ui'],{'autoHide':True,'compactRail':compact})
            with self.assertRaises(ValueError):
                controller.action('dashboard_ui_preferences',{'compactRail':'false'})

    def test_health_panel_preferences_are_independent_boolean_values(self):
        from portable import PortableController
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            options={'open.'+name:True for name in (
                'diagnosticOverview','workloadPanel','timelinePanel','notificationPanel','validationPanel')}
            c.action('dashboard_ui_preferences',options)
            other=PortableController(config=d,demo=True)
            for key in options:
                self.assertIs(other.state()['dashboard_ui'][key],True)
                with self.assertRaises(ValueError):
                    other.action('dashboard_ui_preferences',{key:'true'})
            with self.assertRaises(ValueError):
                other.action('dashboard_ui_preferences',{'open.unlisted':False})

    def test_dashboard_layout_persistence(self):
        from portable import PortableController
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            c.action('dashboard_ui_preferences',{'autoHide':False,'open.gpuControlPanel':True})
            other=PortableController(config=d,demo=True)
            self.assertEqual(other.state()['dashboard_ui'],{'autoHide':False,'open.gpuControlPanel':True})
            with self.assertRaises(ValueError):other.action('dashboard_ui_preferences',{'invalid':True})
