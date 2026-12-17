import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from portable import PortableController
import hardware_inventory as h

RAM={'Locator':'A2','Manufacturer':'V-Color','Part Number':'TMXSAL1660830KWK','Size':'16 GiB','Type':'DDR5'}
class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.c=PortableController(config=self.tmp.name,demo=True)
        self.c.action('startup'); self.c.action('external_scan')
    def test_sync_both_backends(self):
        with patch.object(self.c.external,'action',wraps=self.c.external.action) as ext:
            r=self.c.action('sync_rgb',{'color':'abcdef'})
            self.assertTrue(r['ok']);self.assertIn('4 target(s) accepted',r['sync_summary'])
            self.assertEqual(self.c.profile['sync']['colors'],['abcdef'])
            self.assertEqual(ext.call_count,3)
            self.assertTrue(all(x.args[0]=='external_apply' for x in ext.call_args_list))
    def test_off_and_unsupported(self):
        self.c.external.devices.append({'key':'x','name':'Unavailable RAM','usable':False,'nzxt':False,'modes':[]})
        r=self.c.action('sync_rgb',{'color':'000000','off':True})
        self.assertTrue(r['ok']);self.assertIn('1 skipped',r['sync_summary']); self.assertEqual(self.c.profile['sync']['effect'],'off')
    def test_conflict_no_external_writes(self):
        self.c.external.devices.append({'key':'x','name':'NZXT','nzxt':True,'usable':False,'modes':[]})
        with patch.object(self.c.external,'action') as ext:
            r=self.c.action('sync_rgb',{'color':'abcdef'});self.assertFalse(r['ok']);ext.assert_not_called()
    def test_invalid_colour_no_writes(self):
        with patch.object(self.c,'run') as run:
            with self.assertRaises(ValueError): self.c.action('sync_rgb',{'color':'not-a-color'})
            run.assert_not_called()
    def test_partial_failure_is_reported(self):
        with patch.object(self.c.external,'action',return_value=[{'ok':False,'command':'SDK','output':'failed'}]):
            r=self.c.action('sync_rgb',{'color':'123456'});self.assertFalse(r['ok']);self.assertIn('1 target(s) accepted',r['sync_summary'])
class CacheTests(unittest.TestCase):
    def test_saved_identity_and_host_binding(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'ram.json'
            with patch.object(h,'host_cache_key',return_value='a'):
                h.save_ram_cache(p,[dict(RAM,serial='private')]);self.assertEqual(h.load_ram_cache(p),[RAM]);self.assertNotIn('private',p.read_text());self.assertEqual(p.stat().st_mode&0o777,0o600)
            with patch.object(h,'host_cache_key',return_value='b'):self.assertEqual(h.load_ram_cache(p),[])
    def test_generic_not_suggested_for_approval(self):
        cat=['ENE SMBus DRAM','NZXT DRAM','Corsair DRAM']
        unknown=dict(RAM,**{'Part Number':'UNKNOWN-OTHER-KIT'})
        d=h.ram_diagnostics([unknown],cat);self.assertEqual(d['research_leads'],['ENE SMBus DRAM']);self.assertFalse(d['verified_controller']);self.assertEqual(h.recommendations([], [unknown],cat),[])
    def test_cache_used_without_sudo(self):
        with TemporaryDirectory() as tmp, patch.object(h,'host_cache_key',return_value='a'),patch.object(h,'pci_inventory',return_value=[]),patch.object(h,'ram_inventory',return_value=([],'unknown')),patch.object(h,'admin_ram') as admin:
            p=Path(tmp)/'ram.json';h.save_ram_cache(p,[RAM]);r=h.collect([],cache_path=p);self.assertEqual(r['ram'],[RAM]);self.assertIn('may be stale',r['ram_message']);admin.assert_not_called()
