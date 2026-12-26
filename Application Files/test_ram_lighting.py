import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace as S
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from rgb_sdk import inventory, operate
from test_external import device
from test_sync_inventory import RAM
from external_rgb import ExternalRGB
from managed_rgb import ManagedRGB

class RAMLightingTests(unittest.TestCase):
    def test_custom_mode_with_color_support(self):
        d=device(); d.modes=[S(name='Custom',color_mode=S(name='PER_LED'))]
        r=inventory([d])[0]; self.assertTrue(r['usable']); self.assertEqual(r['reported_modes'],[{'name':'Custom','color_mode':'PER_LED'}])
        operate(S(devices=[d]),{'action':'apply','key':r['key'],'mode':'Custom','color':'123456'},lambda *x:x)
        d.set_color.assert_called_once_with((18,52,86))
    def test_read_only_mode_not_promoted(self):
        d=device(); d.modes=[S(name='Custom',color_mode=S(name='NONE'))]
        r=inventory([d])[0]; self.assertFalse(r['usable']); self.assertIn('No supported',r['reason']); self.assertEqual(r['reported_modes'][0]['color_mode'],'NONE')
        d.set_mode.assert_not_called()
    def test_no_ram_controller_diagnostic(self):
        with TemporaryDirectory() as tmp:
            e=ExternalRGB(); e.venv=Path(tmp); py=e.venv/'bin/python';py.parent.mkdir();py.touch()
            payload=operate(S(devices=[device('GPU',kind='GPU')]),{'action':'scan'},tuple)
            with patch('external_rgb.subprocess.run',return_value=S(returncode=0,stdout=json.dumps({'ok':True,**payload}),stderr='')):
                r=e.action('external_scan',{})[0]
            self.assertIn('No RAM lighting controller exposed',r['output']);self.assertIn('Static (PER_LED)',r['output'])
    def test_ui_shows_unavailable_without_enabling_writes(self):
        s=Path(__file__).with_name('interface.html').read_text()
        self.assertIn('state.devices.filter(d=>!d.nzxt)',s)
        self.assertIn('busy||!d?.usable||!m',s)
        self.assertIn('const reviewRam=',s)


class MatchedRAMCoverageTests(unittest.TestCase):
    def setUp(self):
        self.e=ExternalRGB()
        self.e.manager=Mock(spec=ManagedRGB)
        self.detectors=['ENE SMBus DRAM','GPU']
        self.e.inventory={'ram':[dict(RAM),dict(RAM,Locator='B2')],
                          'suggestions':[{'kind':'ram','confidence':'exact','name':self.detectors[0]},
                                         {'kind':'gpu','confidence':'exact','name':'GPU'}]}
        self.gpu={'type':'GPU','usable':True,'nzxt':False}
        self.first={'type':'DRAM','usable':True,'nzxt':False}
        self.e.devices=[self.gpu,self.first]

    def test_only_usable_non_nzxt_ram_counts_towards_the_pair(self):
        self.e.devices.extend([dict(self.first,usable=False),dict(self.first,nzxt=True)])
        self.assertEqual(self.e.missing_kinds(self.detectors),['ram'])
        self.assertEqual(self.e.missing_kinds(['GPU']),[])
        rows=self.e.pending_lighting({'approved_detectors':self.detectors})
        self.assertTrue(rows[0]['partial'])
        self.assertIn('1 of 2 RAM',rows[0]['reason'])
        for kind in ('DRAM','ram','Memory'):
            self.e.devices=[self.gpu,self.first,dict(self.first,type=kind)]
            self.assertEqual(self.e.missing_kinds(self.detectors),[])
            self.assertFalse(any(row['kind']=='RAM' for row in self.e.pending_lighting({'approved_detectors':self.detectors})))

    def test_other_kits_and_single_modules_keep_category_matching(self):
        for ram in ([RAM],[RAM,dict(RAM,Manufacturer='Unknown')],[]):
            self.e.inventory['ram']=ram
            self.assertEqual(self.e.missing_kinds(self.detectors),[])
            self.assertFalse(any(row['kind']=='RAM' for row in self.e.pending_lighting({'approved_detectors':self.detectors})))

    def test_startup_does_not_verify_an_incomplete_pair(self):
        m=self.e.manager
        m.running.return_value=True
        m.detector_config.return_value=({},dict.fromkeys(self.detectors,True))
        m.approved_detectors.return_value=m.verified_detectors.return_value=self.detectors
        m.is_nzxt_detector.return_value=False
        with patch.object(Path,'is_file',return_value=True),patch.object(self.e,'action',return_value=[{'ok':True,'output':'scan'}]) as scan,patch('external_rgb.time.sleep'):
            results=self.e.startup()
        self.assertEqual(scan.call_count,4)
        self.assertTrue(results[-1]['pending'])
        self.assertEqual(self.e.setup_status,'pending')
        m.invalidate_verification.assert_called_once()
        m.remember_verified.assert_not_called()

    def test_fallback_reports_incomplete_pair_and_preserves_gpu(self):
        def repair(*args):
            self.e.devices=[self.gpu]
            return [{'ok':True,'output':'GPU ready'}]
        with patch.object(self.e,'repair_all',side_effect=repair) as retry:
            results=self.e.recover_partial([{'ok':True,'output':'scan'}],['GPU'],self.detectors)
        retry.assert_called_once_with(True,False,True,['GPU'])
        self.assertTrue(results[-1]['pending'])
        self.assertIn('1 of 2 RAM',results[-1]['output'])
        self.assertEqual(self.e.devices,[self.gpu])
