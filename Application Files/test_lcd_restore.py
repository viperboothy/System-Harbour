import tempfile, unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
from lcd_repair import Loader, MODEL, main
from portable import PortableController
from test_lcd_repair import SOURCE

class LCDRestoreTests(unittest.TestCase):
    def fixture(self):
        source=SOURCE.replace("        return 'upload'", "        if mode=='liquid':\n            self._switch_bucket(0,2)\n        elif mode=='gif':\n            self._setup_bucket(0,1,[0,0],[2,0])\n            self._switch_bucket(0)\n        return 'upload'")
        m=ModuleType('fixture');m.__spec__=SimpleNamespace(origin='fixture.py')
        Loader(SimpleNamespace(get_source=lambda _:source)).exec_module(m)
        d=m.KrakenZ3();d.vendor_id=0x1E71;d._get_fw_version=lambda:None;d._fw=(1,1,0)
        d._switch_bucket=Mock(return_value=True);d._setup_bucket=Mock(return_value=True)
        return d
    def test_restore_checks_ack(self):
        d=self.fixture();switch=d._switch_bucket
        self.assertEqual(d.set_screen('lcd','liquid',None),'upload');switch.assert_called_once_with(0,2)
        d=self.fixture();d._switch_bucket.return_value=False
        with self.assertRaisesRegex(RuntimeError,'rejected display mode'):d.set_screen('lcd','liquid',None)
    def test_gif_allocation_rejection_stops_switch(self):
        d=self.fixture();switch=d._switch_bucket;d._setup_bucket.return_value=False
        with self.assertRaisesRegex(RuntimeError,'rejected GIF memory'):d.set_screen('lcd','gif','test')
        switch.assert_not_called()
    def test_gif_switch_rejection_is_failure(self):
        d=self.fixture();d._switch_bucket.return_value=False
        with self.assertRaisesRegex(RuntimeError,'rejected display mode'):d.set_screen('lcd','gif','test')
    def test_restore_routing_preserves_cooling(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.demo=False;c.binary='/mock/liquidctl';c.selected['nzxt-kraken']=MODEL;c.kraken_initialized=True
            c.execute=Mock(side_effect=lambda args:dict(ok=True,command='original',output='Result #0: '+MODEL if args[-1]=='list' else 'OK'))
            c.lcd_repair_enabled=True;c.cooling={'mode':'quiet','points':[(20,30),(45,100)]}
            with patch.object(c,'lcd_process',return_value=dict(ok=True,command='repair',output='OK')) as proc:
                self.assertTrue(c.action('lcd',{'mode':'liquid'})['ok']);proc.assert_called_once_with(['--match',MODEL,'set','lcd','screen','liquid'])
                self.assertEqual(c.cooling['mode'],'quiet')
                c.lcd_repair_enabled=False;c.action('lcd',{'mode':'liquid'});self.assertEqual(proc.call_count,1)
    def test_restore_refuses_image_options(self):
        with patch('lcd_repair.importlib.metadata.version',return_value='1.16.0'):
            with self.assertRaisesRegex(RuntimeError,'Image options require an upload'):main(['--image-rotation','90','--match',MODEL,'set','lcd','screen','liquid'])
