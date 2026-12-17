import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from portable import PortableController, rgb_effects

class ModelEffectTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.c=PortableController(config=Path(self.tmp.name), demo=True)
        self.c.action('scan')
    def test_2023_modes(self):
        modes=self.c.state()['rgb_effects']
        self.assertNotIn('marquee-3',modes)
        self.assertNotIn('super-breathing',modes)
        self.assertNotIn('covering-marquee',modes)
        self.assertIn('spectrum-wave',modes)
        self.assertIn('breathing',modes)
    def test_older_modes(self):
        self.assertIn('marquee-3',rgb_effects('NZXT RGB & Fan Controller'))
        self.assertIn('super-breathing',rgb_effects('NZXT HUE 2'))
        self.assertIn('fixed',rgb_effects(None))
    def test_invalid_apply_never_writes(self):
        with patch.object(self.c,'run') as run:
            for effect,colors in [('marquee-3',['8000ff']),('super-breathing',['8000ff','00ffff'])]:
                with self.assertRaisesRegex(ValueError,'not supported'):
                    self.c.action('apply',dict(target='sync',effect=effect,colors=colors))
            run.assert_not_called()
    def test_invalid_restore_preflight(self):
        self.c.profile={'sync':dict(target='sync',effect='fixed',colors=['8000ff']), 'led1':dict(target='led1',effect='marquee-3',colors=['8000ff'])}
        with patch.object(self.c,'run') as run:
            with self.assertRaisesRegex(ValueError,'not supported'):
                self.c.action('restore')
            run.assert_not_called()
    def test_valid_apply(self):
        self.assertTrue(self.c.action('apply',dict(target='sync',effect='breathing',colors=['8000ff'],speed='slowest'))['ok'])
