import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from lcd_repair import patched_source, MODEL, Loader
from portable import PortableController
from types import ModuleType, SimpleNamespace

SOURCE='''_MAX_READ_ATTEMPTS = 12
class KrakenZ3:
    def __init__(self):
        self.product_id=0x300C
    def serial_matches(self, handles):
        return [handle for handle in handles if handle.serial_number == self.device.serial_number]
    def _write_then_read(self, data):
        self._write(data)
        return self._read()
    def set_screen(self, channel, mode, value, **kwargs):
        return 'upload'
'''
class RepairTests(unittest.TestCase):
    def test_source_and_serial(self):
        namespace={};exec(patched_source(SOURCE),namespace);d=namespace['KrakenZ3']()
        d.device=SimpleNamespace(serial_number='abc');a=SimpleNamespace(serial_number='abc\0\0');b=SimpleNamespace(serial_number='def')
        self.assertEqual(d.serial_matches([a,b]),[a]);d.product_id=0x300E;self.assertEqual(d.serial_matches([a,b]),[])
    def test_unexpected_source(self):
        with self.assertRaises(RuntimeError):patched_source('unknown')
    def test_response_match(self):
        namespace={};exec(patched_source(SOURCE),namespace);d=namespace['KrakenZ3']();cleared=[]
        d.device=SimpleNamespace(clear_enqueued_reports=lambda:cleared.append(True));d._write=lambda _:None
        replies=iter([bytes([0x37,2,1]),bytes([0x39,1,0])]);d._read=lambda:next(replies)
        self.assertEqual(d._write_then_read([0x38,1]),bytes([0x39,1,0]));self.assertEqual(cleared,[True]);d._read=lambda:b''
        with self.assertRaises(RuntimeError):d._write_then_read([0x38,1])
    def test_firmware_guard(self):
        m=ModuleType('fixture');m.__spec__=SimpleNamespace(origin='fixture.py');Loader(SimpleNamespace(get_source=lambda _:SOURCE)).exec_module(m)
        d=m.KrakenZ3();d.vendor_id=0x1E71;d._get_fw_version=lambda:None;d._fw=(2,0,1)
        with self.assertRaises(RuntimeError):d.set_screen('lcd','gif','test')
        d._fw=(1,1,0);self.assertEqual(d.set_screen('lcd','gif','test'),'upload')
        with self.assertRaises(RuntimeError):d.set_screen('lcd','brightness','20')
    def test_only_images_use_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.demo=False;c.binary='/mock/liquidctl';c.selected['nzxt-kraken']=MODEL;c.kraken_initialized=True
            def execute(args):return dict(ok=True,command='original',output='Result #0: '+MODEL if args[-1]=='list' else 'OK')
            with patch.object(c,'execute',side_effect=execute),patch.object(c,'lcd_process',return_value=dict(ok=True,command='repair',output='OK')) as repair:
                self.assertFalse(c.action('lcd_repair_enable',{})['ok']);repair.assert_not_called()
                self.assertTrue(c.action('lcd_repair_enable',{'approved':True})['ok'])
                self.assertEqual(c.run(['set','lcd','screen','gif','file'],'nzxt-kraken')['command'],'repair')
                self.assertEqual(c.run(['set','fan','speed','100'],'nzxt-kraken')['command'],'original')
                self.assertEqual(c.run(['set','lcd','screen','brightness','50'],'nzxt-kraken')['command'],'original')
                self.assertTrue(c.action('lcd_repair_disable',{})['ok']);self.assertEqual(c.run(['set','lcd','screen','gif','file'],'nzxt-kraken')['command'],'original')
