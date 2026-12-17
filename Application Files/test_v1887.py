import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import default_profile, GameProfiles
from reliability import validation_summary, write_backup, stage_backup, apply_pending, save_startup, startup_lighting, history

class ReliabilityTests(unittest.TestCase):
    def test_threshold_durations_ignore_gaps(self):
        r=validation_summary({'samples':[{'t':1,'gpuMemory':95,'gpuLoad':100},{'t':4,'gpuMemory':94,'gpuLoad':100},{'t':40,'gpuMemory':93,'gpuLoad':100},{'t':43,'gpuMemory':89,'gpuLoad':10}]})
        self.assertEqual(r['thermal']['gpuMemory']['seconds_at_or_above'],3)
        self.assertEqual(r['thermal']['gpuMemory']['max'],95)
        self.assertEqual(r['phases_seconds']['unobserved'],36)
        self.assertEqual(r['thermal']['cpu']['result'],'not measured')
        self.assertFalse(r['custom_cooling_validated'])
    def test_invalid_timestamp(self):
        with self.assertRaises(ValueError): validation_summary({'samples':[{'t':10},{'t':5}]})
    def test_backup_and_restore_preserve_profile_clear_approvals(self):
        with tempfile.TemporaryDirectory() as folder:
            c=SimpleNamespace(config=Path(folder),demo=True)
            p=GameProfiles(c)
            d=p.data.copy();d['profiles']={'Default':{**default_profile(),'color':'123456'}};d['enabled']=True
            saved=write_backup(folder,True,d,{'masterCoolingPreset':'zero','authorisationDraft':{'gpuFanConfirm':True},'gpuRememberAdmin':True})
            data=json.loads(saved.read_text());self.assertFalse(data['profiles']['enabled']);self.assertNotIn('authorisationDraft',data['controls']);self.assertNotIn('gpuRememberAdmin',data['controls']);self.assertEqual(saved.stat().st_mode&0o777,0o600)
            stage_backup(folder,True,data);self.assertIn('Backup restored',apply_pending(folder,True));self.assertEqual(GameProfiles(c).data['profiles']['Default']['color'],'123456');self.assertFalse(GameProfiles(c).data['enabled']);self.assertFalse((Path(folder)/'demo-pending-restore.json').exists())
            with self.assertRaises(ValueError):stage_backup(folder,False,data)
    def test_startup_uses_automatic_path_once(self):
        with tempfile.TemporaryDirectory() as folder:
            c=SimpleNamespace(config=Path(folder),demo=True,startup_done=True,external_startup_done=True,action=Mock(return_value={'ok':True}))
            p=GameProfiles(c);s=SimpleNamespace(controller=c,profiles=p)
            save_startup(folder,True,{'name':'Default','enabled':True},p.data['profiles']);self.assertTrue(startup_lighting(s)['ok']);self.assertEqual(c.action.call_args.args[0],'sync_rgb');startup_lighting(s);self.assertEqual(c.action.call_count,1)
            p.data['enabled']=True;self.assertTrue(startup_lighting(SimpleNamespace(controller=c,profiles=p))['selected']);self.assertEqual(c.action.call_count,2);self.assertEqual(p.last,'desktop')
    def test_history_keeps_demo_separate(self):
        from system_monitor import save_session_report
        with tempfile.TemporaryDirectory() as folder:
            save_session_report(folder,{'schema':1,'demo':True,'samples':[{'t':1,'gpuMemory':95}],'events':[],'statistics':{}},True)
            self.assertEqual(history(folder,False),[]);self.assertEqual(history(folder,True)[0]['summary']['thermal']['gpuMemory']['max'],95)
    def test_new_ui_ids(self):
        from test_v1859 import LayoutParser
        h=Path(__file__).with_name('interface.html').read_text();p=LayoutParser();p.feed(h)
        self.assertTrue(all(x in p.nodes for x in ('backupCreate','backupRestore','startupProfileSave','validationRefresh','inventoryRead','showNotifications')))
        self.assertFalse([k for k,v in p.nodes.items() if len(v)>1])
