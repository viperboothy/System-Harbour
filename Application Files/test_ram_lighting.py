import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace as S
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from rgb_sdk import inventory, operate
from test_external import device
from external_rgb import ExternalRGB

class RAMLightingTests(unittest.TestCase):
    def test_custom_mode_with_color_support(self):
        d=device(); d.modes=[S(name='Custom',color_mode=S(name='PER_LED'))]
        r=inventory([d])[0]; self.assertTrue(r['usable']); self.assertEqual(r['reported_modes'],[{'name':'Custom','color_mode':'PER_LED'}])
        operate(S(devices=[d]),{'action':'apply','key':r['key'],'mode':'Custom','color':'123456'},lambda *x:x)
        d.set_color.assert_called_once_with((18,52,86))
    def test_read_only_mode_not_promoted(self):
        d=device(); d.modes=[S(name='Custom',color_mode=S(name='NONE'))]
        r=inventory([d])[0]; self.assertFalse(r['usable']); self.assertIn('No supported',r['reason']); self.assertEqual(r['reported_modes'][0]['color_mode'],'NONE')
        d.set_mode.assert_not_called()
    def test_no_ram_controller_diagnostic(self):
        with TemporaryDirectory() as tmp:
            e=ExternalRGB(); e.venv=Path(tmp); py=e.venv/'bin/python';py.parent.mkdir();py.touch()
            payload=operate(S(devices=[device('GPU',kind='GPU')]),{'action':'scan'},tuple)
            with patch('external_rgb.subprocess.run',return_value=S(returncode=0,stdout=json.dumps({'ok':True,**payload}),stderr='')):
                r=e.action('external_scan',{})[0]
            self.assertIn('No RAM lighting controller exposed',r['output']);self.assertIn('Static (PER_LED)',r['output'])
    def test_ui_shows_unavailable_without_enabling_writes(self):
        s=Path(__file__).with_name('interface.html').read_text()
        self.assertIn('state.devices.filter(d=>!d.nzxt)',s)
        self.assertIn('busy||!d?.usable||!m',s)
        self.assertIn('const reviewRam=',s)
