import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch, Mock
from external_rgb import ExternalRGB
from managed_rgb import ManagedRGB
from rgb_install import verify_image, ensure_bridge
from portable import PortableController

class OneClickTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.e=ExternalRGB(); self.e.manager=Mock(spec=ManagedRGB); self.e.manager.base=Path(self.tmp.name);self.e.manager.running.return_value=False;self.e.manager.listening.return_value=False;self.e.manager.other_running.return_value=False;self.e.manager.gui=None;self.e.manager.binary.return_value='/usr/bin/openrgb'
    def test_approval(self):
        with patch('external_rgb.ensure_bridge') as bridge:
            self.assertFalse(self.e.repair_all(False)[0]['ok']);bridge.assert_not_called()
    def test_reuse_and_scan(self):
        with patch('external_rgb.ensure_bridge',return_value='Verified'),patch('external_rgb.download_image') as download,patch.object(self.e,'action',return_value=[{'ok':True,'output':'scan'}]):
            self.assertTrue(self.e.repair_all(True)[0]['ok']);download.assert_not_called();self.e.manager.start.assert_called_once_with(True)
    def test_download_then_configure(self):
        self.e.manager.binary.return_value=None;self.e.manager.validate_config.side_effect=[ValueError('missing'),None];self.e.manager.gui=Mock();self.e.manager.gui.poll.return_value=0;self.e.manager.gui.wait.return_value=0
        with patch('external_rgb.ensure_bridge',return_value='Verified'),patch('external_rgb.download_image') as download,patch.object(self.e,'action',return_value=[{'ok':True,'output':'scan'}]):
            self.assertTrue(self.e.repair_all(True)[0]['ok']);download.assert_called_once();self.e.manager.configure.assert_called_once();self.e.manager.start.assert_called_once_with(True)
    def test_unsafe_config_blocks_start(self):
        self.e.manager.validate_config.side_effect=ValueError('NZXT enabled');self.e.manager.gui=Mock();self.e.manager.gui.poll.return_value=0;self.e.manager.gui.wait.return_value=0
        with patch('external_rgb.ensure_bridge',return_value='Verified'):
            self.assertFalse(self.e.repair_all(True)[0]['ok']);self.e.manager.start.assert_not_called()
    def test_conflicting_server(self):
        self.e.manager.listening.return_value=True
        with patch('external_rgb.ensure_bridge') as bridge:
            self.assertFalse(self.e.repair_all(True)[0]['ok']);bridge.assert_not_called();self.e.manager.stop.assert_not_called()
    def test_failed_scan_stops_owned_backend(self):
        with patch('external_rgb.ensure_bridge',return_value='Verified'),patch.object(self.e,'action',return_value=[{'ok':False,'output':'failed'}]):
            self.assertFalse(self.e.repair_all(True)[0]['ok']);self.e.manager.stop.assert_called_once()
    def test_bad_download(self):
        p=Path(self.tmp.name)/'bad';p.write_text('<html>error</html>');self.assertRaises(ValueError,verify_image,p)
    def test_working_bridge_not_reinstalled(self):
        with patch('rgb_install.subprocess.run',return_value=Mock(returncode=0)) as run:
            self.assertIn('Existing',ensure_bridge(Path(self.tmp.name)/'venv',lambda x:None));self.assertEqual(run.call_count,1)
    def test_demo_no_install(self):
        c=PortableController(config=self.tmp.name,demo=True)
        with patch('external_rgb.ensure_bridge') as bridge:
            r=c.action('external_repair_all',{'approved':True});self.assertTrue(r['ok']);self.assertEqual(len(r['external']['devices']),3);bridge.assert_not_called()
    def test_download_replaces_only_valid_image(self):
        import io
        from rgb_install import download_image
        base=Path(self.tmp.name); old=base/'OpenRGB.AppImage';old.write_bytes(b'old')
        data=bytearray(1024*1024);data[:6]=b'\x7fELF\x02\x01';data[8:11]=b'AI\x02';data[18:20]=b'\x3e\x00'
        class Response(io.BytesIO): pass
        response=Response(data);response.headers={'Content-Length':str(len(data))}
        opener=Mock();opener.open.return_value=response
        with patch('rgb_install.urllib.request.build_opener',return_value=opener),patch('rgb_install.platform.machine',return_value='x86_64'):
            probe=Mock()
            with self.assertRaisesRegex(ValueError,'checksum mismatch'):
                download_image(base,probe,lambda p:None)
            probe.assert_not_called()
            self.assertEqual(old.read_bytes(),b'old')
        response=Response(data);response.headers={'Content-Length':str(len(data))}
        opener.open.return_value=response
        import hashlib
        with patch('rgb_install.urllib.request.build_opener',return_value=opener),patch('rgb_install.platform.machine',return_value='x86_64'),patch('rgb_install.IMAGE_SHA256',hashlib.sha256(data).hexdigest()):
            self.assertEqual(download_image(base,lambda p:None,lambda p:None),str(old));self.assertEqual(old.read_bytes(),bytes(data))
        response=Response(b'partial');response.headers={'Content-Length':'100'};opener.open.return_value=response
        with patch('rgb_install.urllib.request.build_opener',return_value=opener),patch('rgb_install.platform.machine',return_value='x86_64'):
            with self.assertRaises(ValueError):download_image(base,lambda p:None,lambda p:None)
        self.assertEqual(old.read_bytes(),bytes(data));self.assertEqual(list(base.glob('.OpenRGB-*')),[])
