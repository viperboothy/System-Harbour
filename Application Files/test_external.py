import unittest
from types import SimpleNamespace as S
from rgb_sdk import inventory, operate
from external_rgb import ExternalRGB
from portable import PortableController
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

def device(name='RAM',location='i2c:1',kind='DRAM'):
    d=S(name=name,type=S(name=kind),metadata=S(vendor='',location=location,serial='',description=''),leds=[1],modes=[S(name='Static',color_mode=S(name='PER_LED')),S(name='Off',color_mode=S(name='NONE')),S(name='Rainbow',color_mode=S(name='NONE'))],set_mode=Mock(),set_color=Mock())
    return d
class RGBTests(unittest.TestCase):
    def test_scan_no_write(self):
        d=device(); r=operate(S(devices=[d]),{'action':'scan'},tuple); self.assertEqual(len(r['devices']),1); d.set_mode.assert_not_called()
    def test_selected_only(self):
        a,b=device(),device(location='i2c:2'); key=inventory([a,b])[1]['key']; operate(S(devices=[b,a]),{'action':'apply','key':key,'mode':'Static','color':'ff00aa'},lambda *x:x); b.set_color.assert_called_once_with((255,0,170)); a.set_mode.assert_not_called()
    def test_duplicate(self):
        a,b=device(),device(); key=inventory([a,b])[0]['key']; self.assertFalse(inventory([a,b])[0]['usable']); self.assertRaises(ValueError,operate,S(devices=[a,b]),{'action':'apply','key':key,'mode':'Static','color':'ffffff'},tuple)
    def test_nzxt_block(self):
        a,b=device(),device('NZXT hub'); key=inventory([a,b])[0]['key']; self.assertRaises(ValueError,operate,S(devices=[a,b]),{'action':'apply','key':key,'mode':'Static','color':'ffffff'},tuple); a.set_mode.assert_not_called()
    def test_invalid_color_and_mode(self):
        a=device(); key=inventory([a])[0]['key'];
        for mode,color in [('Static','invalid'),('External Control','ff0000')]: self.assertRaises(ValueError,operate,S(devices=[a]),{'action':'apply','key':key,'mode':mode,'color':color},tuple)
        a.set_mode.assert_not_called()
    def test_off(self):
        a=device(); key=inventory([a])[0]['key']; operate(S(devices=[a]),{'action':'apply','key':key,'mode':'Off','color':'ffffff'},tuple); a.set_mode.assert_called_once_with('Off',save=False); a.set_color.assert_not_called()
    def test_demo_integration(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=Path(tmp),demo=True); r=c.action('external_scan'); self.assertEqual(len(r['external']['devices']),3); self.assertTrue(c.action('external_apply',{'key':'gpu','mode':'Static','color':'112233'})['ok'])
