import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from portable import PortableController
from managed_rgb import ManagedRGB
from external_rgb import ExternalRGB

class RGBIndependenceTests(unittest.TestCase):
    def test_live_readings_continue_during_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            c.action('scan')
            started=threading.Event(); release=threading.Event(); results=[]
            def repair(*args):
                started.set()
                if not release.wait(5): raise RuntimeError('test timeout')
                return [{'ok':True,'command':'mock repair','output':'done'}]
            with patch.object(c.external,'action',side_effect=repair):
                t=threading.Thread(target=lambda:results.append(c.action('external_repair_all',{'approved':True})))
                t.start()
                try:
                    self.assertTrue(started.wait(2))
                    self.assertEqual(c.pending_actions,0)
                    for _ in range(3):
                        reading=c.live_readings()
                        self.assertFalse(reading['busy'])
                        self.assertEqual(reading['readings']['nzxt-kraken']['values']['pump'],2100)
                    self.assertFalse(c.external_lock.acquire(blocking=False))
                finally:
                    release.set();t.join(5)
                self.assertTrue(results[0]['ok'])
    def test_qt_headless_fallback(self):
        m=ManagedRGB()
        failed=Mock(returncode=1,stdout='',stderr='qt.qpa.plugin: failed to load xcb')
        success=Mock(returncode=0,stdout='--config --nodetect --noautoconnect --server-host --server-port --server --gui',stderr='')
        with patch.dict('os.environ',{'DISPLAY':':0'},clear=True),patch('managed_rgb.subprocess.run',side_effect=[failed,success]) as run:
            m.flags('/tmp/OpenRGB.AppImage')
            self.assertEqual(run.call_args.kwargs['env']['QT_QPA_PLATFORM'],'offscreen')
            self.assertIn('--nodetect',run.call_args.args[0])
            self.assertEqual(m.environment('/tmp/OpenRGB.AppImage')['QT_QPA_PLATFORM'],'offscreen')
            self.assertEqual(m.environment('/tmp/OpenRGB.AppImage',gui=True)['QT_QPA_PLATFORM'],'xcb')
    def test_diagnostics_no_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=ExternalRGB();e.manager=ManagedRGB(tmp)
            with patch.object(e.manager,'start') as start,patch.object(e.manager,'configure') as config,patch.object(e.manager,'listening',return_value=False),patch('external_rgb.shutil.which',return_value=None):
                result=e.action('external_diagnostics',{})[0]
                self.assertTrue(result['ok']);self.assertIn('I2C device nodes',result['output']);self.assertIn('no log yet',result['output']);start.assert_not_called();config.assert_not_called()
