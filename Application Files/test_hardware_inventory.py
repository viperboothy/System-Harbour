import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
import hardware_inventory as h
from external_rgb import ExternalRGB

RAM='''Handle 0x0010, DMI type 17, 92 bytes
Memory Device
    Size: 32 GB
    Locator: DIMM A2
    Type: DDR5
    Manufacturer: Corsair
    Serial Number: PRIVATE
    Part Number: CMH32GX5M2B6000C30
Handle 0x0011, DMI type 17, 92 bytes
Memory Device
    Size: No Module Installed
    Locator: DIMM B1
'''
class HardwareTests(unittest.TestCase):
    def test_ram_parsing_omits_serial_and_empty_slots(self):
        rows=h.parse_ram(RAM)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['Manufacturer'],'Corsair')
        self.assertNotIn('PRIVATE',str(rows));self.assertEqual(rows[0]['Part Number'],'CMH32GX5M2B6000C30')
    def test_pci_sysfs_and_subsystem_vendor(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'0000:03:00.0';p.mkdir()
            for k,v in {'class':'0x030000','vendor':'0x1002','device':'0x7550','subsystem_vendor':'0x1da2','subsystem_device':'0xe471'}.items(): (p/k).write_text(v)
            with patch.object(h.shutil,'which',return_value=None): rows=h.pci_inventory(Path(tmp))
            self.assertEqual(rows[0]['manufacturer'],'Sapphire');self.assertEqual(rows[0]['device'],'7550')
    def test_rules_precedence_and_mask(self):
        with TemporaryDirectory() as tmp:
            etc,run,usr=[Path(tmp)/x for x in ('etc','run','usr')]
            for d in (etc,run,usr): d.mkdir()
            (usr/'60-openrgb.rules').write_text('rule');(etc/'60-openrgb.rules').symlink_to('/dev/null')
            self.assertFalse(h.udev_inventory((etc,run,usr))['files'])
            (run/'61-openrgb.rules').write_text('rule')
            self.assertEqual(len(h.udev_inventory((etc,run,usr))['files']),1)
    def test_only_relevant_candidates_never_nzxt(self):
        cat=['Corsair DRAM','Corsair Keyboard','Sapphire GPU','Sapphire Motherboard','NZXT Kraken Corsair DRAM','MSI GPU']
        r=h.recommendations([{'manufacturer':'Sapphire'}],h.parse_ram(RAM),cat)
        self.assertEqual([x['name'] for x in r],['Corsair DRAM','Sapphire GPU'])
    def test_no_sudo_on_normal_inventory(self):
        with patch.object(h.shutil,'which',return_value='/usr/bin/dmidecode'),patch.object(h,'run',return_value='') as run:
            h.ram_inventory();run.assert_called_once_with(['/usr/bin/dmidecode','--type','17'])
    def test_admin_requires_approval(self):
        e=ExternalRGB()
        with patch.object(e,'check_inventory') as read:
            self.assertFalse(e.action('external_ram_admin',{})[0]['ok']);read.assert_not_called()
    def test_startup_inventory_runs_even_when_rgb_not_started(self):
        e=ExternalRGB()
        fail=[dict(ok=False,command='SDK',output='no detectors')]
        success=[dict(ok=True,command='Hardware inventory',output='checked')]
        with patch.object(e,'startup',return_value=fail),patch.object(e,'check_inventory',return_value=success) as check:
            self.assertEqual(e.action('external_startup',{}),success+fail);check.assert_called_once_with()
    def test_no_raw_probing_or_automatic_enable(self):
        e=ExternalRGB()
        with patch.object(e.manager,'detector_config',return_value=({},{})),patch.object(e.manager,'auto_configure') as enable,patch.object(e.manager,'start') as start,patch.object(h,'pci_inventory',return_value=[]),patch.object(h,'ram_inventory',return_value=([],'unknown')),patch.object(h,'udev_inventory',return_value={'files':[],'masked':[],'message':'missing'}):
            self.assertTrue(e.check_inventory()[0]['ok']);enable.assert_not_called();start.assert_not_called()


class ExactMatchTests(unittest.TestCase):
    GPU={'vendor':'1002','device':'7550','subsystem_vendor':'1da2','subsystem_device':'3490','manufacturer':'Sapphire','chip':'Navi 48 [Radeon RX 9070/9070 XT/9070 GRE]','board':'Device [3490]'}
    IGPU={'vendor':'1002','device':'13c0','subsystem_vendor':'1043','subsystem_device':'8877','manufacturer':'ASUS','chip':'Granite Ridge [Radeon Graphics]','board':'Device [8877]'}
    CAT=['Sapphire Radeon RX 9070 XT Pure','Sapphire Radeon RX 9070 XT Nitro+','ASUS TUF Radeon RX 9070 XT Gaming OC','ASUS ROG STRIX GeForce RTX 4090 Gaming OC','Corsair DRAM']
    def test_exact_gpu_and_igpu_exclusion(self):
        r=h.recommendations([self.GPU,self.IGPU],h.parse_ram(RAM),self.CAT)
        self.assertEqual([x['name'] for x in r],['Sapphire Radeon RX 9070 XT Pure','Corsair DRAM'])
        self.assertEqual(r[0]['confidence'],'exact')
        self.assertTrue(h.integrated_gpu(self.IGPU))
    def test_missing_exact_detector_does_not_fall_back(self):
        self.assertEqual(h.recommendations([self.GPU],[],self.CAT[1:]),[])
    def test_other_board_not_labelled_exact(self):
        g=dict(self.GPU,subsystem_device='ffff',chip='Radeon RX 9070 XT')
        r=h.recommendations([g],[],self.CAT+['Sapphire Radeon RX 6700 XT Nitro+'])
        self.assertEqual(len(r),2);self.assertTrue(all(x['confidence']=='candidate' for x in r))
    def test_summary_caps_candidates(self):
        data={'gpus':[],'ram':[],'ram_message':'Unknown','udev':{'files':[],'masked':[],'message':'Unknown'},'suggestions':[{'name':f'Candidate {i}','confidence':'candidate'} for i in range(20)]}
        result=h.summary(data);self.assertIn('+8 more in Settings',result);self.assertNotIn('Candidate 19',result)
