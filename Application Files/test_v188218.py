"""Read-only cooler discovery, isolated simulation, export and release history."""
import json, shutil, subprocess, tempfile, unittest, threading
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from cooler_adapters import VERSION, SCENARIOS, LiquidctlReader, discovery, readings, hwmon_snapshot, simulation, report_view
from portable import PortableController
from controller import Handler, Server
from test_v1859 import LayoutParser
ROOT=Path(__file__).parent
HTML=(ROOT/'interface.html').read_text()
MODEL='Corsair Hydro H150i Pro XT'

def response(text,code=0): return subprocess.CompletedProcess([],code,text,'')

class CoolerCompatibilityTests(unittest.TestCase):
    def test_known_and_unrelated_devices(self):
        names=[MODEL,'ASUS Ryujin II 360','EVGA CLC 280','MSI MPG Coreliquid K360','Lian Li GA II LCD','Aquacomputer D5 Next','NZXT Kraken 2023 Elite','Corsair HX1000i','Corsair Vengeance RGB']
        rows=discovery(list(enumerate(names)))
        self.assertEqual(len(rows),7)
        self.assertTrue(all(r['control']=='disabled' for r in rows if r['family']!='NZXT'))
    def test_reader_only_list_and_status(self):
        runner=Mock(side_effect=[response('Device #0: '+MODEL),response('Fan speed 850 rpm\nLiquid temperature 27 °C\nPump speed 1100 rpm\nFirmware version 1.2.3\nSerial number 9999')])
        result=LiquidctlReader('/fake/liquidctl',runner).probe(MODEL)
        self.assertEqual(result['state'],'monitoring only');self.assertEqual(result['firmware'],'1.2.3')
        self.assertEqual(len(result['readings']),3)
        self.assertEqual([c.args[0] for c in runner.call_args_list],[['/fake/liquidctl','list'],['/fake/liquidctl','--match',MODEL,'status']])
        self.assertNotIn('9999',json.dumps(result))
    def test_duplicate_and_removed_and_unrelated_blocked(self):
        for raw in ['Device #0: '+MODEL+'\nDevice #1: '+MODEL,'Device #0: unrelated','Device #0: '+MODEL+' extra']:
            runner=Mock(return_value=response(raw));reader=LiquidctlReader('/fake',runner)
            with self.assertRaises(ValueError):reader.probe(MODEL)
            runner.assert_called_once()
    def test_failure_does_not_initialize(self):
        runner=Mock(side_effect=[response('Device #0: ASUS Ryujin II 360'),response('',1)])
        row=LiquidctlReader('/fake',runner).probe('ASUS Ryujin II 360')
        self.assertEqual(row['state'],'unavailable');self.assertEqual(runner.call_count,2)
        self.assertEqual(readings('Fan speed -1 rpm\nPump duty 101 %\nLiquid temperature 999 °C'),[])
    def test_hwmon_read_only_and_zero(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);dev=root/'hwmon0';dev.mkdir()
            for name,content in {'name':'nct6798','fan1_input':'0','fan2_input':'bad','pwm1':'120'}.items():(dev/name).write_text(content)
            before={p.name:p.read_bytes() for p in dev.iterdir()};rows=hwmon_snapshot(root)
            self.assertEqual([r['rpm'] for r in rows],[0,None]);self.assertEqual(before,{p.name:p.read_bytes() for p in dev.iterdir()})
    def test_simulation_no_physical_calls_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            with patch('cooler_adapters.LiquidctlReader',side_effect=AssertionError('real reader used')),patch('cooler_adapters.hwmon_snapshot',side_effect=AssertionError('real sysfs used')):
                for scenario in SCENARIOS:
                    data=c.action('compatibility',{'operation':'simulate','scenario':scenario})['report'];self.assertTrue(data['simulation']);self.assertTrue(all(r['control']=='disabled' for r in data['devices'] if r['readable']))
                with self.assertRaises(ValueError):c.action('compatibility',{'operation':'probe','model':MODEL})
                path=Path(c.action('compatibility',{'operation':'export','scenario':'corsair'})['path']);self.assertTrue(path.is_file());self.assertEqual(path.stat().st_mode&0o777,0o600);self.assertEqual(json.loads(path.read_text())['scenario'],'corsair')
    def test_existing_scan_keeps_foreign_devices_out_of_write_paths(self):
        with tempfile.TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True);c.demo=False
            with patch('portable.find_liquidctl',return_value='/fake'),patch.object(c,'execute',return_value={'ok':True,'command':'list','output':'Device #0: '+MODEL}) as execute:
                c.scan();self.assertEqual(c.devices,[]);self.assertTrue(all(v is None for v in c.selected.values()));execute.assert_called_once_with(['list']);self.assertEqual(c.details()['compatible_coolers'][0]['model'],MODEL)
    def test_compatibility_report_features(self):
        data=report_view(simulation('corsair'));self.assertEqual(data['devices'][0]['features']['fan telemetry'],'observed');self.assertEqual(data['devices'][0]['features']['fan control'],'disabled');self.assertTrue(data['catalogue']);self.assertNotIn('kernel',data)
    def test_version_page_and_layout(self):
        p=LayoutParser();p.feed(HTML);self.assertFalse([k for k,v in p.nodes.items() if len(v)>1]);self.assertIn('versionHistory',p.nodes);self.assertIn('compatReport',p.nodes);self.assertIn(VERSION,HTML);self.assertIn('cooler_adapters.py',(ROOT/'install.sh').read_text())
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_version_parser(self):
        fn=HTML[HTML.index('function parseVersionChanges('):HTML.index('function renderVersionChanges(')]
        subprocess.run(['node','-e',fn+"\nconst assert=require('node:assert/strict');const rows=parseVersionChanges('# Title\\n## v1.2 — New\\n- Feature\\n## v1.1\\n- Fix\\n## Install\\nDo not include');assert.equal(rows.length,2);assert.equal(rows[1].text,'- Fix');"],check=True)
    def test_version_api_authenticated(self):
        server=Server(('127.0.0.1',0),Handler);server.token='test';thread=threading.Thread(target=server.serve_forever);thread.start();url=f'http://127.0.0.1:{server.server_port}/api/version-changes'
        try:
            with self.assertRaises(HTTPError) as cm:
                urlopen(url)
            with cm.exception as response:
                self.assertEqual(response.code, 404)
            with urlopen(Request(url, headers={'X-Controller-Token': 'test'})) as response:
                data = json.load(response)
            self.assertEqual(data['version'], VERSION)
            self.assertIn('## v1.8.82.13', data['history'])
        finally:server.shutdown();thread.join();server.server_close()
