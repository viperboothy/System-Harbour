import base64, io, os, tempfile, unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
from managed_rgb import ManagedRGB, PlatformError
from external_rgb import ExternalRGB
from lcd_repair import Loader, MODEL, prepare_gif
from portable import PortableController
from test_lcd_repair import SOURCE
from PIL import Image, ImageSequence

ROOT=Path(__file__).parent

class GraphicsUpdateTests(unittest.TestCase):
    def test_qt_scoped(self):
        m=ManagedRGB()
        with patch.dict(os.environ,{'WAYLAND_DISPLAY':'wayland-0','DISPLAY':':0','QT_QPA_PLATFORM':'wayland'},clear=True):
            self.assertEqual(m.environment('/tmp/OpenRGB.AppImage')['QT_QPA_PLATFORM'],'xcb')
            self.assertEqual(m.environment('/tmp/OpenRGB.AppImage',gui=True)['QT_QPA_PLATFORM'],'xcb')
            self.assertEqual(os.environ['QT_QPA_PLATFORM'],'wayland')
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(m.environment('/tmp/OpenRGB.AppImage')['QT_QPA_PLATFORM'],'offscreen')
            self.assertEqual(m.environment('/tmp/OpenRGB.AppImage',gui=True)['QT_QPA_PLATFORM'],'xcb')
    def test_qt_failure_no_redownload(self):
        e=ExternalRGB();e.manager=Mock(spec=ManagedRGB);e.manager.running.return_value=False;e.manager.listening.return_value=False;e.manager.other_running.return_value=False;e.manager.gui=None;e.manager.binary.return_value='/tmp/OpenRGB.AppImage';e.manager.flags.side_effect=PlatformError('Qt problem')
        with patch('external_rgb.ensure_bridge',return_value='ready'),patch('external_rgb.download_image') as download:
            self.assertFalse(e.repair_all(True)[0]['ok']);download.assert_not_called()
    def test_qt_error_diagnostic(self):
        m=ManagedRGB()
        with patch('managed_rgb.subprocess.run',return_value=Mock(returncode=1,stdout='',stderr='qt.qpa.plugin: Could not find the Qt platform plugin "wayland"')):
            with self.assertRaises(PlatformError): m.flags('/tmp/OpenRGB.AppImage')
    def test_gif_real_encoding(self):
        data=prepare_gif(ROOT/'samples/lcd-test.gif',(640,640),3)
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.size,(640,640));self.assertEqual(im.n_frames,12)
            self.assertEqual(sum(f.info['duration'] for f in ImageSequence.Iterator(im)),1440)
            self.assertLess(len(data),12*1024*1024)
        with self.assertRaises(ValueError):prepare_gif(ROOT/'samples/lcd-test.png',(640,640),0)
    def test_rotation_real_driver_wrapper(self):
        source=SOURCE.replace("        return 'upload'", "        return self._prepare_static_file(value, 1) if mode=='static' else self._prepare_gif_file(value, 1)")
        m=ModuleType('fixture');m.__spec__=SimpleNamespace(origin='fixture.py');Loader(SimpleNamespace(get_source=lambda _:source),270,False).exec_module(m)
        d=m.KrakenZ3();d.vendor_id=0x1E71;d._get_fw_version=lambda:None;d._fw=(1,1,0)
        d._prepare_static_file=Mock(return_value='rotated');d._prepare_gif_file=Mock(return_value='rotated gif');a=d._prepare_static_file;b=d._prepare_gif_file
        self.assertEqual(d.set_screen('lcd','static','test'),'rotated');a.assert_called_once_with('test',0)
        self.assertEqual(d.set_screen('lcd','gif','test'),'rotated gif');b.assert_called_once_with('test',0)
    def test_rotation_options_only_on_repaired_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.demo=False;c.binary='/mock/liquidctl';c.selected['nzxt-kraken']=MODEL;c.kraken_initialized=True
            c.execute=Mock(side_effect=lambda args:dict(ok=True,command='original',output='Result #0: '+MODEL if args[-1]=='list' else 'OK'))
            s=dict(mode='static',image=base64.b64encode((ROOT/'samples/lcd-test.png').read_bytes()).decode(),image_rotation=270)
            with patch.object(c,'lcd_process',return_value=dict(ok=True,command='repair',output='OK')) as proc:
                with self.assertRaises(ValueError): c.action('lcd',s)
                c.lcd_repair_enabled=True;self.assertTrue(c.action('lcd',s)['ok']);self.assertEqual(proc.call_args.args[0][:2],['--image-rotation','270']);self.assertEqual(c.lcd_image_options,(0,False))
                c.run(['set','lcd','screen','brightness','50'],'nzxt-kraken');self.assertEqual(proc.call_count,1)
                g=dict(mode='gif',image=base64.b64encode((ROOT/'samples/lcd-test.gif').read_bytes()).decode(),optimise_gif=True)
                self.assertTrue(c.action('lcd',g)['ok']);self.assertEqual(proc.call_args.args[0][2],'--optimise-gif')
if __name__=='__main__':unittest.main()
