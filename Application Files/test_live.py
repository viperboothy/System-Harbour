import json, tempfile, threading, unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from controller import Server, Handler
from portable import PortableController

class LiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.c=PortableController(config=self.tmp.name,demo=True)
        self.c.action('scan')
    def tearDown(self): self.tmp.cleanup()
    def test_demo_readings_without_init(self):
        r=self.c.live_readings()['readings']
        self.assertEqual(r['nzxt-kraken']['values'],dict(liquid=27.4,pump=2100,fan=800))
        self.assertEqual(r['nzxt-fan-hub']['values'],dict(fan1=650,fan2=720,fan3=0))
        self.assertFalse(self.c.kraken_initialized)
        self.assertFalse(self.c.hub_fan_initialized)
    def test_busy_skips_read(self):
        with self.c.lock, patch.object(self.c,'run') as run:
            self.assertEqual(self.c.live_readings(),{'busy':True})
            run.assert_not_called()
    def test_real_commands_read_only_and_zero_rpm(self):
        self.c.demo=False
        calls=[]
        def run(args):
            calls.append(args)
            self.assertTrue(self.c.live_poll)
            output=('Result #0: '+args[1] if args[-1]=='list' else 'Liquid temperature: 26.7 °C\nPump speed 2100 rpm\nFan speed 0 rpm' if 'Kraken' in args[1] else 'Fan 1 speed 700 rpm\nFan 2 speed 0 rpm')
            return dict(ok=True,command='mock',output=output)
        with patch.object(self.c,'execute',side_effect=run):
            r=self.c.live_readings()['readings']
        self.assertEqual(r['nzxt-kraken']['values']['fan'],0)
        self.assertEqual(r['nzxt-fan-hub']['values']['fan2'],0)
        self.assertEqual([a[-1] for a in calls],['list','status','list','status'])
        self.assertFalse(self.c.live_poll)
    def test_missing_and_failed_readings(self):
        self.c.demo=False
        self.c.selected['nzxt-fan-hub']=None
        with patch.object(self.c,'run',return_value=dict(ok=False,output='Permission denied')):
            r=self.c.live_readings()['readings']
        self.assertEqual(r['nzxt-kraken']['values'],{})
        self.assertFalse(r['nzxt-kraken']['ok'])
        self.assertIn('Permission denied',r['nzxt-kraken']['error'])
        self.assertIsNone(r['nzxt-fan-hub']['device'])
    def test_http_endpoint_authentication(self):
        srv=Server(('127.0.0.1',0),Handler);srv.controller=self.c;srv.token='secret'
        t=threading.Thread(target=srv.serve_forever);t.start()
        url=f'http://127.0.0.1:{srv.server_port}/api/live'
        try:
            with self.assertRaises(HTTPError) as cm: urlopen(url)
            with cm.exception as response:
                self.assertEqual(response.code, 404)
            with urlopen(Request(url,headers={'X-Controller-Token':'secret'})) as response:
                r=json.load(response)
            self.assertEqual(r['readings']['nzxt-kraken']['values']['pump'],2100)
        finally: srv.shutdown();t.join();srv.server_close()
