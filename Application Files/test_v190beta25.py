"""Pre-RC regressions. Isolated filesystem, mocked sampling, local HTTP only."""
import http.client,json,shutil,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from controller import Handler,Server,LiveMonitor
import maintenance
ROOT=Path(__file__).parent

class ReleaseReadiness(unittest.TestCase):
    def test_stale_snapshot_and_resume(self):
        monitor=LiveMonitor.__new__(LiveMonitor);monitor.guard=threading.Lock();monitor.interval=1;monitor.result={'readings':{'pump':1800}};monitor.sampled_at=100
        with patch('controller.monitoring_clock',return_value=101): self.assertEqual(monitor.snapshot(),monitor.result)
        with patch('controller.monitoring_clock',return_value=200): self.assertEqual(monitor.snapshot(),{'busy':True,'stale':True})
        monitor.sampled_at=200
        with patch('controller.monitoring_clock',return_value=201): self.assertEqual(monitor.snapshot(),monitor.result)
    def test_snapshot_integrity_rollback_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);dest=base/'app';cfg=base/'cfg';bins=base/'bin';apps=base/'desktop';dest.mkdir();cfg.mkdir();bins.mkdir();apps.mkdir()
            for n in maintenance.FILES+maintenance.EXTRAS: shutil.copyfile(ROOT/n,dest/n)
            (cfg/'profiles.json').write_text('keep me');(dest/'optional-dependency').mkdir()
            first=maintenance.snapshot(dest,cfg);original=(dest/'README.md').read_text();(dest/'README.md').write_text('Updated')
            second=maintenance.rollback(dest,cfg,first.name);self.assertEqual((dest/'README.md').read_text(),original);self.assertEqual((second/'README.md').read_text(),'Updated')
            (first/'README.md').write_text('corrupt')
            with self.assertRaises(ValueError): maintenance.rollback(dest,cfg,first.name)
            with self.assertRaises(ValueError): maintenance.rollback(dest,cfg,'../bad')
            (bins/'nzxt-rgb-controller').write_text('exec nzxt-rgb-controller/controller.py');(apps/'nzxt-rgb-controller.desktop').write_text('Name=System Harbour\n')
            with patch.object(maintenance,'require_revoked_gpu',side_effect=ValueError('Revoke first')):
                with self.assertRaisesRegex(ValueError,'Revoke first'):
                    maintenance.uninstall(dest,cfg,bins,apps)
            with patch.object(maintenance,'require_revoked_gpu') as check:
                maintenance.uninstall(dest,cfg,bins,apps)
                check.assert_called_once_with()
            self.assertEqual((cfg/'profiles.json').read_text(),'keep me');self.assertTrue((dest/'optional-dependency').is_dir());self.assertTrue((dest/'maintenance.py').exists());self.assertFalse((dest/'controller.py').exists());self.assertFalse((bins/'nzxt-rgb-controller').exists())
    def test_request_framing(self):
        server=Server(('127.0.0.1',0),Handler);server.token='token';thread=threading.Thread(target=server.serve_forever);thread.start()
        try:
            def send(body,extra=(),token='token'):
                conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                try:
                    conn.putrequest('POST','/api/action');conn.putheader('X-Controller-Token',token);conn.putheader('Origin',f'http://127.0.0.1:{server.server_port}');conn.putheader('Content-Type','application/json');conn.putheader('Content-Length',str(len(body)))
                    for k,v in extra:conn.putheader(k,v)
                    conn.endheaders(body);r=conn.getresponse();r.read();return r.status
                finally:conn.close()
            self.assertEqual(send(b'{"value":NaN}'),400)
            self.assertEqual(send(b'{}',[('Content-Length','2')]),400)
            self.assertEqual(send(b'{}',[('Transfer-Encoding','chunked')]),400)
            self.assertEqual(send(b'{}',[('X-Controller-Token','token')]),403)
            self.assertEqual(send(b'{}',token='\xe9'),403)
        finally:server.shutdown();thread.join();server.server_close()
    def test_help_and_presets(self):
        html=(ROOT/'interface.html').read_text();self.assertIn('id="releaseHelp"',html);self.assertIn('value="minimal"',html);self.assertIn('value="disconnected"',html);self.assertIn('prefers-reduced-motion:reduce',html)
