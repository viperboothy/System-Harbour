import unittest
import subprocess
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from hardware_capabilities import nzxt_features, lighting_feature, gpu_features
from system_monitor import HostSampler
from portable import PortableController

ROOT=Path(__file__).parent
HTML=(ROOT/'interface.html').read_text()

class AdaptiveTests(unittest.TestCase):
    def test_scan_failure_not_absence(self):
        self.assertEqual(nzxt_features([],False),dict(rgb='unknown',kraken='unknown',fan='unknown'))
        self.assertEqual(nzxt_features([],True),dict(rgb='absent',kraken='absent',fan='absent'))
    def test_rgb_only_hub_and_unavailable_kraken(self):
        rows=[dict(caps=dict(rgb=['sync']),usable=True),dict(caps=dict(kraken=True),usable=False)]
        self.assertEqual(nzxt_features(rows,True),dict(rgb='available',kraken='unavailable',fan='absent'))
    def test_sdk_unknown_and_no_devices(self):
        self.assertEqual(lighting_feature([],'no_devices','Not checked'),'unknown')
        self.assertEqual(lighting_feature([],'pending','Connected',True),'absent')
        self.assertEqual(lighting_feature([],'pending','Connected'),'unknown')
        self.assertEqual(lighting_feature([dict(usable=True)],'ready','Connected'),'available')
        self.assertEqual(lighting_feature([dict(usable=True)],'ready','Disconnected'),'unavailable')
    def test_gpu_monitoring_only(self):
        self.assertEqual(gpu_features([])['gpu_cooling'],'absent')
        self.assertEqual(gpu_features([{}]),dict(gpu_monitoring='available',gpu_cooling='unavailable'))
        self.assertEqual(gpu_features([dict(fan_diagnostics=dict(zero_rpm_editable=True))])['gpu_cooling'],'available')
    def test_state_reports_demo_capabilities(self):
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True);self.assertEqual(c.state()['capabilities']['kraken'],'unknown');c.action('startup');self.assertEqual(c.state()['capabilities']['kraken'],'available')
    def test_host_sample_deltas_and_memory(self):
        with TemporaryDirectory() as d:
            p=Path(d);(p/'stat').write_text('cpu 100 0 50 850 0 0 0 0 0 0\n');(p/'meminfo').write_text('MemTotal: 1000 kB\nMemAvailable: 750 kB\n');h=HostSampler(p)
            a=h.sample();self.assertIsNone(a['cpu_percent']);self.assertEqual(a['memory_used'],250*1024)
            (p/'stat').write_text('cpu 120 0 60 920 0 0 0 0 20 0\n');self.assertEqual(h.sample()['cpu_percent'],30.0)
            (p/'stat').write_text('cpu 0 0 0 0\n');self.assertIsNone(h.sample()['cpu_percent'])
    def test_missing_and_demo_data(self):
        with TemporaryDirectory() as d:
            h=HostSampler(d);self.assertIsNone(h.sample()['memory_total']);self.assertIsNone(h.sample()['cpu_percent']);self.assertEqual(h.sample(True)['memory_total'],32*1024**3)
    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_adaptive_visibility_and_recovery(self):
        fn=HTML.split('function adaptiveAbsentPanels(){',1)[1].split('function applyAdaptiveControls',1)[0]
        js="""const assert=require('node:assert/strict');let hide=true,hardware={portable:true,capabilities:{rgb:'absent',kraken:'absent',fan:'absent'}},external={capability:'absent',connection_status:'Connected'},detectedGPUFeatures={gpu_cooling:'unavailable'},staticActive=false,systemwideActive=false,gpuControlBusy=false,systemwideBusy=false,staticPolling=false;const $=id=>({checked:hide});function adaptiveAbsentPanels(){"""+fn+"""\nassert(adaptiveAbsentPanels().includes('syncPanel'));assert(adaptiveAbsentPanels().includes('gpuControlPanel'));assert(adaptiveAbsentPanels().includes('masterCoolingPanel'));staticActive=true;assert(!adaptiveAbsentPanels().includes('gpuControlPanel'));assert(!adaptiveAbsentPanels().includes('masterCoolingPanel'));staticActive=false;external.connection_status='Disconnected';assert(!adaptiveAbsentPanels().includes('syncPanel'));hide=false;assert.deepEqual(adaptiveAbsentPanels(),[]);"""
        subprocess.run(['node','-e',js],check=True)
    def test_installer_includes_modules(self):
        for name in ('hardware_capabilities.py','system_monitor.py'):self.assertIn(name,(ROOT/'install.sh').read_text())
