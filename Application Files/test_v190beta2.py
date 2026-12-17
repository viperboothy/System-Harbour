import tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from storage_health import decode_smart, discover, check_drive, scan
from beta_features import lighting_targets, apply_lighting_targets
from portable import PortableController

class StorageTests(unittest.TestCase):
    def test_nvme_pass_and_wear(self):
        data={'smart_status':{'passed':True},'nvme_smart_health_information_log':{'temperature':36,'percentage_used':4,'available_spare':100,'available_spare_threshold':10,'media_errors':0}}
        r=decode_smart(data,0);self.assertEqual(r['state'],'observed');self.assertEqual(r['metrics']['temperature_c'],36)
        data['nvme_smart_health_information_log']['percentage_used']=105
        self.assertEqual(decode_smart(data,0)['state'],'attention')
    def test_missing_and_incomplete_status(self):
        self.assertEqual(decode_smart({},0)['state'],'unknown')
        self.assertEqual(decode_smart({'smart_status':{'passed':True}},2)['state'],'unknown')
        self.assertEqual(decode_smart({},8)['state'],'attention')
        self.assertEqual(decode_smart({'smart_status':{'passed':False}},2)['state'],'attention')
    def test_ata_pending_sectors(self):
        d={'smart_status':{'passed':True},'ata_smart_attributes':{'table':[{'id':197,'name':'Current_Pending_Sector','raw':{'value':3}}]}}
        r=decode_smart(d,0);self.assertEqual(r['state'],'attention');self.assertEqual(r['metrics']['pending_sectors'],3)
    def test_discover_and_missing_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'nvme0n1';h=p/'device/hwmon/hwmon1';h.mkdir(parents=True);(p/'size').write_text('2048');(h/'name').write_text('nvme');(h/'temp1_input').write_text('39000');(root/'loop0').mkdir();(root/'nvme0n1p1').mkdir()
            r=discover(root);self.assertEqual(len(r),1);self.assertEqual(r[0]['metrics']['temperature_c'],39);self.assertEqual(r[0]['bytes'],1048576)
            self.assertEqual(check_drive(r[0],None)['state'],'unknown')
    def test_demo_isolated(self):
        with patch('storage_health.discover',side_effect=AssertionError),patch('storage_health.shutil.which',side_effect=AssertionError):
            self.assertTrue(scan(True)['demo'])
    def test_invalid_device_not_executed(self):
        runner=Mock();row={'device':'../sda','kind':'SATA/SCSI/USB','state':'unknown','metrics':{}}
        self.assertEqual(check_drive(row,'smartctl',runner=runner)['state'],'unknown');runner.assert_not_called()

class SelectedLightingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.c=PortableController(config=self.tmp.name,demo=True);self.c.action('startup');self.c.action('external_scan')
    def test_only_selected_hub_and_ram(self):
        rows=lighting_targets(self.c);hub=next(t for t in rows.values() if t['kind']=='nzxt');ram=rows['sdk:ram1']
        with patch.object(self.c,'run',wraps=self.c.run) as run,patch.object(self.c.external,'action',wraps=self.c.external.action) as sdk:
            self.assertTrue(apply_lighting_targets(self.c,[hub,ram],'aabbcc'));run.assert_called_once();self.assertEqual(run.call_args.args[0],['set',hub['channel'],'color','fixed','aabbcc']);sdk.assert_called_once();self.assertEqual(sdk.call_args.args[1]['key'],'ram1')
    def test_missing_target_prevents_any_write(self):
        rows=lighting_targets(self.c);self.c.external.devices=[]
        with patch.object(self.c,'run') as run,patch.object(self.c.external,'action') as sdk:
            self.assertFalse(apply_lighting_targets(self.c,[next(t for t in rows.values() if t['kind']=='nzxt'),rows['sdk:ram1']],'aabbcc'));run.assert_not_called();sdk.assert_not_called()
    def test_conflicting_or_duplicate_sdk_not_available(self):
        self.c.external.devices.append(dict(self.c.external.devices[0]));self.assertNotIn('sdk:ram1',lighting_targets(self.c));self.c.external.devices[0]['nzxt']=True;self.assertFalse(any(k.startswith('sdk:') for k in lighting_targets(self.c)))
