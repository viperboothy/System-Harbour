"""CPU telemetry detection and live cooling graph regression tests."""
import tempfile
import unittest
from pathlib import Path
from controller import cpu_temperature
import test_master_cooling as master

class CPUTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.hw = self.root/'hwmon'; self.th = self.root/'thermal'
        self.hw.mkdir(); self.th.mkdir()
    def device(self, index, name, values):
        d=self.hw/f'hwmon{index}';d.mkdir();(d/'name').write_text(name)
        for i,(label,value) in enumerate(values,1):
            (d/f'temp{i}_label').write_text(label)
            (d/f'temp{i}_input').write_text(str(value))
    def read(self): return cpu_temperature(self.hw,self.th)
    def test_amd_package_not_gpu_or_ccd(self):
        self.device(0,'amdgpu',[('junction',99000)])
        self.device(1,'k10temp',[('Tctl',51250),('Tdie',49000),('Tccd1',70000)])
        r=self.read();self.assertEqual(r['temperature'],51.25);self.assertEqual(r['label'],'Tctl')
    def test_intel_hottest_package_not_core(self):
        self.device(0,'coretemp',[('Package id 0',45000),('Core 0',80000)])
        self.device(1,'coretemp',[('Package id 1',55000)])
        self.assertEqual(self.read()['temperature'],55)
    def test_amd_tdie_fallback(self):
        self.device(0,'k10temp',[('Tctl','invalid'),('Tdie',42000)])
        self.assertEqual(self.read()['label'],'Tdie')
    def test_unavailable_and_invalid(self):
        self.device(0,'amdgpu',[('edge',40000)])
        self.device(1,'coretemp',[('Package id 0',0),('Package id 1',999999)])
        self.assertIsNone(self.read())
    def test_recognised_thermal_zone_fallback(self):
        for i,kind,value in [(0,'acpitz','90000'),(1,'x86_pkg_temp','53000')]:
            d=self.th/f'thermal_zone{i}';d.mkdir();(d/'type').write_text(kind);(d/'temp').write_text(value)
        self.assertEqual(self.read()['temperature'],53)

class LiveGraphTests(master.MasterCoolingTests):
    def test_live_readings_in_overview(self):
        self.run_js("const now=Date.now()/1000;g.temperatures={junction:51};g.duty=48;g.rpm=1600;masterCurvePreview.gpuTimestamp=now;masterCurvePreview.kraken={ok:true,timestamp:now,values:{liquid:32,fan:900,pump:2100}};masterCurvePreview.hub={ok:true,timestamp:now,values:{fan1:650,fan2:0}};masterCurvePreview.cpu={temperature:65,driver:'k10temp',label:'Tctl',timestamp:now};masterCoolingRefresh();assert.match($('masterGPUCurveTelemetry').textContent,/48% measured duty · 1600 RPM/);assert.match($('masterRadiatorCurveTelemetry').textContent,/measured duty unavailable · 900 RPM/);assert.equal($('overviewGPUHotspot').textContent,'51°C');assert.equal($('overviewCPUTemperature').textContent,'65°C');assert.equal($('liquidReading').textContent,'32°C');assert(!$('masterGPUCurve').innerHTML.includes('#78dcab'));assert.match($('masterCaseCurve').textContent,/Fan 2: 0 RPM/);assert.equal(calls.length,0);")
    def test_stale_or_missing_readings_not_drawn(self):
        self.run_js("const old=Date.now()/1000-30;masterCurvePreview.gpuTimestamp=old;g.temperatures={junction:75};masterCurvePreview.kraken={ok:true,timestamp:old,values:{liquid:32,fan:900}};masterCurvePreview.cpu={temperature:65,timestamp:old};masterCoolingRefresh();assert.equal($('overviewGPUHotspot').textContent,'—');assert.equal($('overviewCPUTemperature').textContent,'—');assert.equal($('liquidReading').textContent,'—');assert(!$('masterRadiatorCurve').innerHTML.includes('#78dcab'));assert.equal(calls.length,0);")
    def test_zero_rpm_is_valid_reading(self):
        self.run_js("masterCurvePreview.kraken={ok:true,timestamp:Date.now()/1000,values:{liquid:27,fan:0,pump:2000}};masterCoolingRefresh();assert.match($('masterRadiatorCurveTelemetry').textContent,/0 RPM/);assert.equal($('liquidReading').textContent,'27°C');assert(!$('masterRadiatorCurve').innerHTML.includes('#78dcab'));")

def load_tests(loader,tests,pattern):
    suite=unittest.TestSuite()
    for cls in (CPUTelemetryTests,LiveGraphTests):
        suite.addTests(cls(n) for n in cls.__dict__ if n.startswith('test_'))
    return suite
