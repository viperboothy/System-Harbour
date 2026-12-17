import tempfile
import unittest
from pathlib import Path
from gpu_cooling import fan_diagnostics
from test_gpu_fan_control import text

class FanDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.dev=Path(t.name); self.mask=self.dev/'mask'; self.mask.write_text('0xfff7bfff'); self.curve=self.dev/'gpu_od/fan_ctrl/fan_curve'; self.curve.parent.mkdir(parents=True)
    def diag(self): return fan_diagnostics(self.dev,'amdgpu',self.mask)
    def test_disabled_overdrive_missing(self):
        d=self.diag(); self.assertFalse(d['overdrive']); self.assertIn('OverDrive',d['reason']); self.assertIn('FileNotFoundError',d['read_error'])
    def test_enabled_missing(self):
        self.mask.write_text('0xfff7ffff'); d=self.diag(); self.assertTrue(d['overdrive']); self.assertIn('does not expose',d['reason'])
    def test_readonly(self):
        self.mask.write_text('0xfff7ffff'); self.curve.write_text(text()); self.curve.chmod(0o444); d=self.diag(); self.assertIn('read-only',d['reason']); self.assertEqual(d['curve_mode'],'0o444')
    def test_invalid_limits(self):
        self.curve.write_text(text(limits='0C 0C')); d=self.diag(); self.assertIn('safety requirements',d['reason']); self.assertIn('0C 0C',d['raw_curve'])
    def test_supported(self):
        self.curve.write_text(text()); self.assertEqual(self.diag()['reason'],'Firmware fan curve available.'); self.assertEqual(self.curve.read_text(),text())
    def test_non_amd(self):
        self.assertIn('monitoring only',fan_diagnostics(self.dev,'nvidia',self.mask)['reason'])
    def test_zero_readback_report(self):
        self.curve.write_text(text([[0,0]]*5)); d=self.diag(); self.assertIn('uninitialised',d['reason']); self.assertIn('0: 0C 0%',d['raw_curve'])
