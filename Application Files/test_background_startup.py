import json
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from controller import LiveMonitor, Server, Handler
from portable import PortableController
from external_rgb import ExternalRGB
from managed_rgb import ManagedRGB

class BackgroundStartupTests(unittest.TestCase):
    def test_background_samples_without_browser_and_pauses_only_on_request(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            c.action('startup')
            with patch.object(c,'live_readings',wraps=c.live_readings) as readings:
                m=LiveMonitor(c,interval=.04)
                try:
                    deadline=time.monotonic()+2
                    while readings.call_count<3 and time.monotonic()<deadline: time.sleep(.01)
                    self.assertGreaterEqual(readings.call_count,3)
                    self.assertEqual(m.snapshot()['readings']['nzxt-kraken']['values']['pump'],2100)
                    m.configure(False);time.sleep(.08);n=readings.call_count;time.sleep(.12)
                    self.assertEqual(readings.call_count,n)
                    m.configure(True);deadline=time.monotonic()+2
                    while readings.call_count==n and time.monotonic()<deadline: time.sleep(.01)
                    self.assertGreater(readings.call_count,n)
                finally: m.close()
                self.assertFalse(m.thread.is_alive())
    def test_no_sampling_before_startup(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            with patch.object(c,'live_readings') as readings:
                m=LiveMonitor(c,interval=.05)
                try: time.sleep(.13); readings.assert_not_called()
                finally: m.close()
    def test_missing_catalogue_bootstraps_without_start(self):
        with TemporaryDirectory() as tmp:
            e=ExternalRGB();e.venv=Path(tmp);p=e.venv/'bin/python';p.parent.mkdir();p.touch()
            m=Mock(spec=ManagedRGB);e.manager=m
            m.binary.return_value='/tmp/OpenRGB.AppImage';m.running.return_value=False;m.listening.return_value=False;m.other_running.return_value=False;m.gui=None
            m.detector_config.side_effect=ValueError('No usable OpenRGB detector catalogue yet.')
            m.bootstrap_catalogue.return_value='Detector list ready in isolation.'
            result=e.startup()
            self.assertFalse(result[0]['ok']);self.assertIn('in isolation',result[0]['output'])
            m.bootstrap_catalogue.assert_called_once_with();m.configure.assert_not_called();m.start.assert_not_called();m.auto_configure.assert_not_called();m.stop_all.assert_not_called()
    def test_failed_external_startup_records_diagnostics_without_overwriting_error(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.demo=False
            with patch.object(c.external,'action',return_value=[dict(ok=False,command='OpenRGB SDK',output='missing catalogue')]),patch.object(c.external,'diagnostics',return_value='diagnostic report') as diag:
                r=c.action('external_startup');self.assertFalse(r['ok']);self.assertEqual(r['results'][0]['output'],'missing catalogue');self.assertEqual(r['results'][1]['output'],'diagnostic report');diag.assert_called_once_with()
                c.action('external_startup');diag.assert_called_once_with()
    def test_monitor_endpoint_authenticated(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.action('startup')
            srv=Server(('127.0.0.1',0),Handler);srv.controller=c;srv.token='secret';srv.monitor=LiveMonitor(c,.05)
            t=threading.Thread(target=srv.serve_forever);t.start();url=f'http://127.0.0.1:{srv.server_port}'
            try:
                data=json.dumps({'enabled':False}).encode();headers={'Content-Type':'application/json','Origin':url}
                with self.assertRaises(HTTPError) as cm: urlopen(Request(url+'/api/monitor',data=data,headers=headers))
                with cm.exception as response:
                    self.assertEqual(response.code, 403)
                self.assertTrue(srv.monitor.enabled)
                headers['X-Controller-Token']='secret'
                with urlopen(Request(url+'/api/monitor',data=data,headers=headers)) as response: self.assertTrue(json.load(response)['ok'])
                self.assertFalse(srv.monitor.enabled)
            finally: srv.shutdown();t.join();srv.monitor.close();srv.server_close()
    def test_manual_controls_collapsed_and_auto_pause_disabled(self):
        s=Path(__file__).with_name('interface.html').read_text()
        start=s.index('<details><summary>Recovery &amp; monitoring')
        end=s.index('</details>',start)
        for control in ('krakenInit','krakenStatus','liveToggle','hubFanInit','init'):
            self.assertIn('id="'+control+'"',s[start:end]);self.assertEqual(s.count('id="'+control+'"'),1)
        self.assertNotIn('id="lcdIdleRecovery" checked',s)
        self.assertIn("api('/api/monitor',{enabled:next})",s)
