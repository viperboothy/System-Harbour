import tempfile, unittest
from pathlib import Path
from portable import PortableController, rgb_effects
from gpu_cooling import fan_diagnostics

class ModelEffectsTests(unittest.TestCase):
    def test_models(self):
        self.assertNotIn('marquee-3',rgb_effects('NZXT 2023 RGB Controller'))
        self.assertNotIn('super-breathing',rgb_effects('NZXT 2023 RGB Controller'))
        self.assertIn('marquee-3',rgb_effects('NZXT HUE 2'))
        self.assertIn('breathing',rgb_effects('NZXT 2023 RGB Controller'))
    def test_reject_before_write(self):
        with tempfile.TemporaryDirectory() as t:
            c=PortableController(config=Path(t),demo=True)
            c.action('scan')
            with self.assertRaises(ValueError):
                c.action('apply',{'target':'sync','effect':'marquee-3','colors':['8000ff']})
            self.assertFalse(c.run(['set','sync','color','marquee-3','8000ff'])['ok'])
            self.assertTrue(c.action('apply',{'target':'sync','effect':'fixed','colors':['8000ff']})['ok'])
            self.assertNotIn('marquee-3',c.state()['rgb_effects'])
    def test_mask_preserves_flags(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); mask=p/'mask'; mask.write_text('0xfff7bfff')
            d=fan_diagnostics(p,'amdgpu',mask)
            self.assertEqual(d['overdrive_boot_parameter'],'amdgpu.ppfeaturemask=0xfff7ffff')
            self.assertEqual(mask.read_text(),'0xfff7bfff')
            mask.write_text('0x1234'); self.assertEqual(fan_diagnostics(p,'amdgpu',mask)['overdrive_boot_parameter'],'amdgpu.ppfeaturemask=0x5234')
            mask.write_text('0xfff7ffff'); self.assertNotIn('overdrive_boot_parameter',fan_diagnostics(p,'amdgpu',mask))
