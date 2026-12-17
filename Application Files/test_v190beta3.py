import json, os, stat, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from storage_health import scan, check_drive
from beta_features import ThermalLighting, lighting_targets, thermal_colour
from game_profiles import GameProfiles
from portable import PortableController

class SmartAuthorisationTests(unittest.TestCase):
    def test_only_denied_selected_drive_retried(self):
        rows=[{'device':'nvme0n1'},{'device':'sda'}]
        with patch('storage_health.discover',return_value=rows),patch('storage_health.shutil.which',return_value='/usr/bin/smartctl'),patch('storage_health.check_drive',side_effect=[{'access_denied':True},{'state':'observed'},{'access_denied':True}]) as read:
            result=scan(False,'nvme0n1');self.assertEqual(result['drives'][0]['state'],'observed')
            self.assertEqual(read.call_args_list[1].kwargs,{'elevated':True});self.assertEqual(read.call_args_list[1].args[0],rows[0]);self.assertEqual(read.call_args_list[2].kwargs,{})
    def test_ordinary_scan_never_elevates(self):
        with patch('storage_health.discover',return_value=[{'device':'sda'}]),patch('storage_health.shutil.which',return_value='smartctl'),patch('storage_health.check_drive',return_value={'access_denied':True}) as read:
            scan();read.assert_called_once();self.assertEqual(read.call_args.kwargs,{})
    def test_invalid_or_absent_device_rejected(self):
        for value in ('../../sda','--scan','/dev/sda',[]):
            with self.assertRaises(ValueError):scan(False,value)
        with patch('storage_health.discover',return_value=[]),patch('storage_health.check_drive') as read:
            with self.assertRaises(ValueError):scan(False,'sda')
            read.assert_not_called()
    def test_fixed_read_only_command_and_cancel(self):
        row={'device':'nvme0n1','kind':'NVMe','state':'unknown','metrics':{}}
        st=SimpleNamespace(st_mode=stat.S_IFBLK,st_rdev=os.makedev(259,0))
        with patch.object(Path,'stat',return_value=st),patch.object(Path,'is_symlink',return_value=False),patch('storage_health.read',return_value='259:0'),patch('storage_health.trusted_system_tool',side_effect=lambda name:'/usr/bin/'+name):
            run=Mock(return_value=SimpleNamespace(stdout=json.dumps({'smart_status':{'passed':True}}),returncode=0))
            self.assertEqual(check_drive(row,'/tmp/untrusted/smartctl',runner=run,elevated=True)['state'],'observed')
            self.assertEqual(run.call_args.args[0],['/usr/bin/pkexec','/usr/bin/smartctl','-j','-H','-A','/dev/nvme0n1'])
            run.return_value=SimpleNamespace(stdout='',returncode=126)
            r=check_drive(row,'smartctl',runner=run,elevated=True);self.assertEqual(r['state'],'unknown');self.assertTrue(r['access_denied'])
    def test_demo_no_elevation(self):
        with patch('storage_health.trusted_system_tool',side_effect=AssertionError),patch('storage_health.discover',side_effect=AssertionError):
            self.assertEqual(scan(True,'sda')['drives'][1]['state'],'observed')

class IndependentRulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.c=PortableController(config=self.tmp.name,demo=True);self.c.action('startup');self.c.action('external_scan');self.p=GameProfiles(self.c)
        self.now=1000;self.t=ThermalLighting(clock=lambda:self.now,wall=lambda:self.now)
        self.hub=next(t for t in lighting_targets(self.c).values() if t['kind']=='nzxt');self.rules=[{'target':self.hub['id'],'sensor':'liquid','brightness':60},{'target':'sdk:ram1','sensor':'gpuMemory','brightness':80}]
    def req(self,op,**kw):return self.t.request({'operation':op,**kw},self.p,self.c)
    def start(self):return self.req('start',confirmed=True,rules=self.rules)
    def sample(self,values):return self.req('sample',temperatures=values,timestamp=self.now)
    def test_independent_colours_and_rate_limit(self):
        self.start()
        with patch.object(self.c,'run',wraps=self.c.run) as run,patch.object(self.c.external,'action',wraps=self.c.external.action) as sdk:
            state=self.sample({'liquid':28,'gpuMemory':90});self.assertTrue(state['active']);run.assert_called_once();sdk.assert_called_once()
            self.assertEqual(run.call_args.args[0],['set',self.hub['channel'],'color','fixed',thermal_colour('liquid',28,60)])
            self.assertEqual(sdk.call_args.args[1]['color'],thermal_colour('gpuMemory',90,80));self.assertEqual(sdk.call_args.args[1]['key'],'ram1')
            for dt in (10,10,11):self.now+=dt;self.sample({'liquid':36,'gpuMemory':90})
            self.assertEqual(run.call_count,2);sdk.assert_called_once()
    def test_missing_sensor_stops_before_any_write(self):
        self.start()
        with patch.object(self.c,'run') as run,patch.object(self.c.external,'action') as sdk:
            self.assertFalse(self.sample({'liquid':28})['active']);run.assert_not_called();sdk.assert_not_called()
    def test_duplicate_target_rejected(self):
        with self.assertRaises(ValueError):self.req('start',confirmed=True,rules=[self.rules[0],self.rules[0]])
    def test_disconnection_stops_even_if_colour_unchanged(self):
        self.start();self.sample({'liquid':28,'gpuMemory':90});self.c.external.devices=[];self.now+=3
        with patch.object(self.c,'run') as run:self.assertFalse(self.sample({'liquid':28,'gpuMemory':90})['active']);run.assert_not_called()
