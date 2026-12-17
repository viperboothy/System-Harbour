import base64, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from controller import Controller, cooling_curve, parse_telemetry

class CoolingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.c=Controller(config=Path(self.tmp.name),demo=True)
        self.calls=[]; self.model='NZXT Kraken 2024 Elite RGB'; self.status='Liquid temperature 27.5 °C\nPump speed 2200 rpm\nFan speed 700 rpm'
        self.fail=False
        def run(args,device='nzxt-rgb'):
            self.calls.append((device,args))
            output='OK'; ok=True
            if args==['list']:output='Device ID 0: '+(self.model if device=='nzxt-kraken' else 'NZXT RGB & Fan Controller')
            if args==['status']:output=self.status
            if args[:3]==['set','lcd','screen'] and args[3] in ('static','gif'):
                self.assertTrue(Path(args[-1]).exists())
            return dict(ok=ok,command=' '.join(args),output=output)
        self.c.run=run
    def tearDown(self):self.tmp.cleanup()
    def stop(self,**kw): return dict(mode='stop',duty=50,stop=28,confirmed=True,**kw)
    def test_curve(self):
        for t in range(25,31):
            points=cooling_curve(dict(mode='stop',duty=40,stop=t,confirmed=True)); self.assertIn((t,0),points);self.assertIn((t+1,40),points);self.assertIn((45,100),points)
        for bad in [dict(mode='stop',duty=0,stop=28,confirmed=True),dict(mode='stop',duty=50,stop=50,confirmed=True),dict(mode='stop',duty=50,stop=28,confirmed=False)]:
            with self.assertRaises(ValueError):cooling_curve(bad)
    def test_fan_stop_and_full(self):
        self.assertFalse(self.c.action('cooling',self.stop())['ok'])
        self.assertTrue(self.c.action('kraken_init')['ok']);self.assertTrue(self.c.action('cooling',self.stop())['ok'])
        self.assertIn(('nzxt-kraken',['set','fan','speed','0','0','28','0','29','50','40','80','45','100','59','100']),self.calls)
        self.assertTrue(self.c.action('cooling',dict(mode='full',duty=100))['ok'])
        self.assertFalse(any(a[:2]==['set','pump'] for _,a in self.calls))
    def test_model_and_bad_reading(self):
        self.model='NZXT Kraken X (X53, X63 or X73)'; self.assertFalse(self.c.action('kraken_init')['ok']); self.model='NZXT Kraken 2024 Elite RGB';self.c.action('kraken_init');self.status='Liquid temperature 25.5 °C\nPump speed 0 rpm'; self.assertFalse(self.c.action('cooling',self.stop())['ok']);self.assertFalse(any(a[:2]==['set','fan'] for _,a in self.calls))
    def test_fallback(self):
        self.c.action('kraken_init'); self.status='Liquid temperature 48 °C\nPump speed 2200 rpm';self.assertFalse(self.c.action('cooling',dict(mode='normal',duty=50))['ok']);self.assertIn(('nzxt-kraken',['set','fan','speed','100']),self.calls)
    def test_lcd(self):
        self.c.action('kraken_init'); self.assertTrue(self.c.action('lcd',dict(mode='liquid'))['ok']); self.assertTrue(self.c.action('lcd',dict(mode='brightness',value=70))['ok']);self.assertTrue(self.c.action('lcd',dict(mode='orientation',value=90))['ok'])
        self.assertTrue(self.c.action('lcd',dict(mode='gif',image=base64.b64encode(b'GIF89a test fixture').decode()))['ok']); self.assertFalse(list(Path(self.tmp.name).glob('*.gif')))
        with self.assertRaises(ValueError):self.c.action('lcd',dict(mode='static',image=base64.b64encode(b'not an image').decode()))
    def test_hub(self):
        self.c.action('hub_fan_init');self.assertTrue(self.c.action('hub_fan_speed',dict(channel='fan2',duty=60,confirmed=True))['ok']); self.assertIn(('nzxt-fan-hub',['set','fan2','speed','60']),self.calls)
        with self.assertRaises(ValueError):self.c.action('hub_fan_speed',dict(channel='pump',duty=60,confirmed=True))
    def test_telemetry(self): self.assertEqual(parse_telemetry(self.status),dict(liquid=27.5,pump=2200,fan=700))
