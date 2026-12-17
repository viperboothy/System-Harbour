import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from storage_health import bus_read, cached_smart, scan, startup_snapshot
from storage_history import local_capacity, record, history, clear

P='org.freedesktop.UDisks2'
DRIVE='/org/freedesktop/UDisks2/drives/test_drive'
BLOCK='/org/freedesktop/UDisks2/block_devices/nvme0n1'
ROW={'device':'nvme0n1','kind':'NVMe','model':'Test','bytes':1000,'state':'unknown','detail':'SMART not checked','metrics':{},'warnings':[]}

def fixtures(updated=990,flags=None):
    props=lambda **kwargs:{k:{'data':v} for k,v in kwargs.items()}
    return {BLOCK:{P+'.Block':props(Device=list(b'/dev/nvme0n1\0'),Drive=DRIVE)},DRIVE:{P+'.NVMe.Controller':props(State='live',SmartUpdated=updated,SmartCriticalWarning=[] if flags is None else flags,SmartTemperature=310,SmartPowerOnHours=200)}}

class StartupStorageTests(unittest.TestCase):
    def test_bus_call_noninteractive(self):
        run=Mock(return_value=SimpleNamespace(returncode=0,stdout=json.dumps({'data':[fixtures()]})))
        self.assertEqual(bus_read('/usr/bin/busctl',['path','interface','GetManagedObjects'],run),fixtures())
        self.assertIn('--allow-interactive-authorization=no',run.call_args.args[0]);self.assertNotIn('pkexec',run.call_args.args[0])
    def test_cache_fresh_or_stale(self):
        r=cached_smart(ROW,fixtures(),1000);self.assertEqual(r['state'],'observed');self.assertEqual(r['metrics']['temperature_c'],36.9);self.assertEqual(r['smart_updated'],990)
        self.assertEqual(cached_smart(ROW,fixtures(1),1000)['state'],'unknown')
        self.assertIsNone(cached_smart(ROW,fixtures(0),1000))
    def test_exact_drive_and_warnings(self):
        objects=fixtures(flags=['degraded']);self.assertEqual(cached_smart(ROW,objects,1000)['state'],'attention')
        objects[BLOCK][P+'.Block']['Device']['data']=list(b'/dev/nvme1n1\0');self.assertIsNone(cached_smart(ROW,objects,1000))
    def test_no_automatic_ata_command_or_elevation(self):
        sata={**ROW,'device':'sda','kind':'SATA/SCSI/USB'}
        with patch('storage_health.trusted_system_tool',return_value=None),patch('storage_health.check_drive',return_value={**ROW,'access_denied':True}) as check:
            results=startup_snapshot([ROW,sata],'smartctl');check.assert_called_once_with(ROW,'smartctl');self.assertTrue(results[0]['access_denied']);self.assertEqual(results[1]['state'],'unknown')
        with self.assertRaises(ValueError):scan(False,'nvme0n1',automatic=True)
    def test_demo_startup_no_real_access(self):
        with patch('storage_health.startup_snapshot',side_effect=AssertionError):self.assertTrue(scan(True,automatic=True)['demo'])
    def test_history_separate_and_bounded(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(62):record(d,False,{'checked':i,'demo':False,'drives':[ROW]})
            self.assertEqual(len(history(d,False)),60);self.assertEqual(history(d,False)[0]['checked'],2);self.assertEqual(history(d,True),[]);clear(d,False);self.assertEqual(history(d,False),[])
    def test_capacity_only_local_and_no_duplicate_filesystem(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'mountinfo';p.write_text('1 2 8:1 / /home rw - ext4 /dev/sda1 rw\n2 2 8:1 / /other rw - ext4 /dev/sda1 rw\n3 2 0:2 / /net rw - nfs server:/dir rw\n')
            stat=Mock(return_value=SimpleNamespace(f_blocks=100,f_frsize=4096,f_bfree=30,f_bavail=20));r=local_capacity(p,stat);self.assertEqual(len(r),1);self.assertEqual(r[0]['used'],70*4096);stat.assert_called_once_with('/home')
    def test_ui_and_installer_wiring(self):
        root=Path(__file__).parent;s=(root/'interface.html').read_text();self.assertIn('checkStorage(null,true)',s);self.assertIn('automatic?{automatic:true}',s);self.assertIn('storage_history.py',(root/'install.sh').read_text());self.assertIn('openDashboardThermal',s);self.assertIn('designerCanvas',s)
