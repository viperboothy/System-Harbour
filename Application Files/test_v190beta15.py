"""Hardware-adaptive dashboard and read-only simulation regressions."""
import shutil, subprocess, unittest, tempfile
from pathlib import Path
from test_v190beta13 import Markup
from portable import PortableController
HTML=Path(__file__).with_name('interface.html').read_text()

class OverviewTests(unittest.TestCase):
    def test_overview_and_history_are_separate(self):
        m=Markup();m.feed(HTML)
        self.assertIn(('div','dashboardPage'),m.parents['overviewNotificationPanel'])
        self.assertIn(('div','healthPage'),m.parents['notificationPanel'])
        self.assertEqual(m.ids.count('overviewNotificationPanel'),1)
        self.assertIn("document.querySelectorAll('#dashboardPage section.panel')",HTML)
    def test_overview_has_no_navigation_buttons(self):
        panel=HTML.split('id="overviewNotificationPanel"',1)[1].split('</section>',1)[0]
        self.assertEqual(panel.count("<button"),2)
        self.assertIn('id="notificationPagination"',panel)
        for old in ("overviewHistory", "notificationHealth"):
            self.assertNotIn(old,HTML)
        self.assertIn("overviewNoticeModel=model;renderOverviewNoticePage();",HTML)
        self.assertIn("$('clearNotifications').onclick",HTML)
    def test_overview_preferences_persist(self):
        with tempfile.TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            self.assertTrue(c.state()['dashboard_visibility']['overviewNotificationPanel'])
            c.action('dashboard_preferences',{'overviewNotificationPanel':False})
            self.assertFalse(PortableController(config=d,demo=True).state()['dashboard_visibility']['overviewNotificationPanel'])
    def test_simulation_page_and_isolation(self):
        m=Markup();m.feed(HTML)
        self.assertIn(('section','hardwareSimulationPanel'),m.parents['simGPU'])
        self.assertIn('SIMULATION · PREVIEW ONLY',HTML)
        sim=HTML.split('const simFields=',1)[1].split('</script>',1)[0]
        for operation in ('api(', 'fetch(', 'action(', 'localStorage', 'saveDashboard', 'addNotification(', 'recordMonitoring('):
            self.assertNotIn(operation,sim)
        self.assertIn('renderOverviewNotifications(j?row:null)',HTML)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_simulation_and_notifications(self):
        visibility='function absentDashboardPanels('+HTML.split('function absentDashboardPanels(',1)[1].split('function renderDashboard(',1)[0]
        health='function healthObservations('+HTML.split('function healthObservations(',1)[1].split('function renderHealth(',1)[0]
        notice='function activeNotificationItems('+HTML.split('function activeNotificationItems(',1)[1].split('function drawNotificationList(',1)[0]
        sim='const simFields='+HTML.split('const simFields=',1)[1].split('function renderSimulation(',1)[0]
        js='const assert=require("node:assert/strict");\n'+visibility+health+notice+sim+r'''
const setup=key=>simulatedHealthState({...simBase,...simPresets[key]},1000);
const healthRows=s=>healthObservations(s.row,s.hardware.capabilities,s.connection,s.storage,s.background);
const healthy=setup('nzxt');assert.deepEqual(confirmedOverviewPanels(healthy.hardware),[]);assert.equal(notificationModel(healthRows(healthy),true).items.length,0);
const air=setup('air');assert(absentDashboardPanels(air.hardware,true).includes('coolingPanel'));assert(confirmedOverviewPanels(air.hardware).includes('lcdPreviewPanel'));assert(!healthRows(air).some(r=>r.name==='AIO pump'));
const nv=setup('nvidia');assert.equal(nv.hardware.capabilities.gpu_cooling,'unavailable');assert(confirmedOverviewPanels(nv.hardware).includes('lcdPreviewPanel'));
const fault=setup('fault');const faultRows=healthRows(fault);for(const name of ['AIO pump','Radiator fans','Storage health','Competing GPU software','Background GPU cooling'])assert.equal(faultRows.find(r=>r.name===name).state,'attention');assert.equal(faultRows.find(r=>r.name==='Competing GPU software').detail,'LACT');
const hot=setup('hot');assert(healthRows(hot).find(r=>r.name==='GPU hotspot').recommendation.includes('Stop demanding'));
const perm=setup('permission');assert.equal(perm.hardware.capabilities.kraken,'unavailable');assert(confirmedOverviewPanels(perm.hardware).includes('lcdPreviewPanel'));assert(!absentDashboardPanels(perm.hardware,true).includes('coolingPanel'));assert.equal(perm.row.cpu,null);
const unknown=simulatedHealthState({...simBase,Access:'unknown'});assert.deepEqual(absentDashboardPanels(unknown.hardware,true),[]);assert(confirmedOverviewPanels(unknown.hardware).includes('lcdPreviewPanel'));
const rows=notificationModel([{name:'Unknown',state:'unknown'},{name:'High',state:'attention'},{name:'Normal',state:'observed'}],true);assert.deepEqual(rows.items.map(x=>x.name),['High','Unknown']);assert.equal(notificationModel([],true).summary,'No alerts in available observations');
const intel=setup('intel');assert.equal(intel.row.gpuHotspot,null);assert.equal(intel.hardware.capabilities.gpu_cooling,'unavailable');
'''
        subprocess.run(['node','-e',js],check=True)
