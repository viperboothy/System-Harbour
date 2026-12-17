"""Optional GPU advisory checks; physical cooling controls and watchdog are separate."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from portable import PortableController
from reliability import clean_preferences
from game_profiles import dashboard_draft

HTML=Path(__file__).with_name('interface.html').read_text()

class OptionalGPUSafetyTests(unittest.TestCase):
    def test_preference_is_boolean_local_and_not_a_profile_or_backup_approval(self):
        for value in (True,False):
            self.assertEqual(PortableController.validate_control_preferences({'gpuSafetyAdvisories':value}),{'gpuSafetyAdvisories':value})
            self.assertNotIn('gpuSafetyAdvisories',clean_preferences({'gpuSafetyAdvisories':value}))
            with self.assertRaises(ValueError):dashboard_draft({'gpuSafetyAdvisories':value})
        with self.assertRaises(ValueError):PortableController.validate_control_preferences({'gpuSafetyAdvisories':'off'})

    def test_preference_persists_and_demo_isolated(self):
        with tempfile.TemporaryDirectory() as folder:
            c=PortableController(config=folder,demo=True)
            self.assertNotIn('gpuSafetyAdvisories',c.control_preferences)
            c.save_control_preferences({'gpuSafetyAdvisories':False})
            self.assertFalse(PortableController(config=folder,demo=True).control_preferences['gpuSafetyAdvisories'])
            self.assertNotIn('gpuSafetyAdvisories',PortableController(config=folder,demo=False).control_preferences)

    def node(self,js):
        if not shutil.which('node'):self.skipTest('Node required')
        r=subprocess.run(['node','-e',"const assert=require('node:assert/strict');\n"+js],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)

    def test_optional_advisories_off_preserves_other_alerts_and_watchdog(self):
        fn=HTML[HTML.index('function optionalGPUSafetyObservation('):HTML.index('function renderHealth(')]
        self.node(fn+'''
        const cap={gpu_monitoring:'available',gpu_cooling:'available',kraken:'available'};
        const row={gpuCore:95,gpuHotspot:104,gpuMemory:105,cpu:92,liquid:48,pump:0,conflicts:['lactd.service']};
        const storage={checked:0,drives:[{state:'attention'}]};
        const bg={state:'failed',active:false,holding:false};
        const on=healthObservations(row,cap,'Disconnected',storage,bg);
        const off=healthObservations(row,cap,'Disconnected',storage,bg,false);
        assert(on.some(r=>r.name==='GPU hotspot'&&r.state==='attention'));
        assert(on.some(r=>r.name==='Competing GPU software'&&r.state==='attention'));
        assert(!off.some(r=>optionalGPUSafetyObservation(r.name)));
        assert.deepEqual(off,on.filter(r=>!optionalGPUSafetyObservation(r.name)));
        for(const key of ['Background GPU cooling','CPU package','AIO pump','Storage health','OpenRGB connection'])assert(off.some(r=>r.name===key&&r.state==='attention'));
        assert(!healthObservations(null,{gpu_monitoring:'absent',gpu_cooling:'absent',kraken:'absent'},'absent',storage,bg,false).some(r=>r.name.includes('GPU')));
        ''')

    def test_pending_tray_advisories_are_removed_when_disabled(self):
        fn=HTML[HTML.index('function optionalGPUSafetyObservation('):HTML.index('function healthObservations(')]
        fn+=HTML[HTML.index('const desktopAlertState='):HTML.index("$('gpuSafetyAdvisories').addEventListener('change'")]
        self.node('''
        let controlPrefsReady=false,demo=false;
        const els={gpuSafetyAdvisories:{checked:true},desktopTray:{checked:true},desktopHealthAlerts:{checked:true}};
        const $=id=>els[id];const window={};let notificationKeys=new Set(['GPU core','CPU package']);
        '''+fn+'''
        assert(!gpuSafetyMonitoringEnabled());controlPrefsReady=true;assert(gpuSafetyMonitoringEnabled());
        const warnings=[{name:'GPU core',detail:'Hot'},{name:'CPU package',detail:'Hot'},{name:'Background GPU cooling',detail:'Service failed'}];
        sustainedDesktopAlerts(warnings,0,true);sustainedDesktopAlerts(warnings,3000,true);
        assert.equal(desktopAlertQueue.length,3);
        els.gpuSafetyAdvisories.checked=false;clearOptionalGPUAlertState();
        assert(!notificationKeys.has('GPU core'));assert(notificationKeys.has('CPU package'));
        assert(!desktopAlertState.has('GPU core'));assert(desktopAlertState.has('CPU package'));
        assert.deepEqual(window.nzxtHealthAlerts(),['CPU package: Hot','Background GPU cooling: Service failed']);
        // A pending item cannot leak between disabling and the next poll.
        desktopAlertQueue=[{key:'GPU hotspot',text:'GPU hotspot: Hot'},{key:'Background GPU cooling',text:'Fault'}];
        assert.deepEqual(window.nzxtHealthAlerts(),['Fault']);
        els.gpuSafetyAdvisories.checked=true;assert(gpuSafetyMonitoringEnabled());
        ''')

    def test_default_enabled_and_only_auto_health_calls_are_filtered(self):
        self.assertIn('id="gpuSafetyAdvisories" checked',HTML)
        self.assertIn("'desktopHealthAlerts', 'gpuSafetyAdvisories'];",HTML)
        self.assertIn('holding:systemwideHolding},gpuSafetyMonitoringEnabled(),lactApprovalState()).filter',HTML)
        self.assertIn('controlPrefsReady&&!enabled&&c.gpu_monitoring',HTML)
        self.assertIn('Automatic GPU advisories paused; this page shows live diagnostics.',HTML)
        session=HTML[HTML.index('function recordSessionSample('):HTML.index('function finishSession(')]
        self.assertNotIn('gpuSafetyMonitoringEnabled',session)
        # The preference is read by alerts only, not by GPU commands or authorisation.
        start=HTML[HTML.index('async function gpuFanAction('):HTML.index('function systemwideButtons(')]
        self.assertNotIn('gpuSafetyAdvisories',start)
