import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles, running_games, steam_library
from gpu_cooling import gpus

class GameProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name); self.controller=SimpleNamespace(config=self.path,demo=True,action=Mock(return_value={'ok':True,'sync_summary':'accepted','results':[]}))
        self.p=GameProfiles(self.controller)
        self.desktop={'color':'ffffff','effect':'fixed','brightness':40,'off':False};self.game={'color':'8000ff','effect':'rainbow','brightness':100,'off':False}
        self.data={'profiles':{'Desktop':self.desktop,'Gaming':self.game},'desktop':'Desktop','games':{'1091500':'Gaming'},'enabled':True}
    def test_persist_and_reload(self):
        self.p.save(self.data); self.assertEqual(GameProfiles(self.controller).state()['games'],self.data['games']);self.assertTrue(GameProfiles(self.controller).state()['enabled'])
    def test_start_exit_debounce_and_no_repeat(self):
        self.p.save(self.data);self.p.tick({'1091500'});self.controller.action.assert_not_called();self.p.tick({'1091500'});self.controller.action.assert_called_once_with('sync_rgb',{**self.game,'rgb_only':True});self.p.tick({'1091500'});self.assertEqual(self.controller.action.call_count,1);self.p.tick(set());self.p.tick(set());self.controller.action.assert_called_with('sync_rgb',{**self.desktop,'rgb_only':True});self.assertEqual(self.controller.action.call_count,2)
    def test_ambiguous(self):
        self.data['games']['123']='Desktop';self.p.save(self.data);self.p.tick({'1091500','123'});self.p.tick({'1091500','123'});self.controller.action.assert_not_called();self.assertIn('Multiple',self.p.state()['status'])
    def test_disabled(self):
        self.data['enabled']=False;self.p.save(self.data);self.p.tick({'1091500'});self.p.tick({'1091500'});self.controller.action.assert_not_called()
    def test_invalid_reference_and_brightness(self):
        self.data['desktop']='missing';self.assertRaises(ValueError,self.p.save,self.data);self.data['desktop']='Desktop';self.game['brightness']=101;self.assertRaises(ValueError,self.p.save,self.data)
    def test_manual(self):
        self.p.save(self.data);self.assertTrue(self.p.apply('Desktop')['ok']);self.controller.action.assert_called_once_with('sync_rgb',{**self.desktop,'rgb_only':True})
    def test_failure_no_loop(self):
        self.controller.action.return_value={'ok':False,'sync_summary':'failed'};self.p.save(self.data);self.p.tick({'1091500'});self.p.tick({'1091500'});self.p.tick({'1091500'});self.assertEqual(self.controller.action.call_count,1);self.assertIn('Could not',self.p.state()['status'])
    def test_process_ids_only(self):
        for pid,data in [('1',b'PATH=x\0SteamAppId=1091500\0SECRET=ignored'),('2',b'SteamAppId=0\0'),('3',b'SteamAppId=bad\0')]:
            p=self.path/pid;p.mkdir();(p/'environ').write_bytes(data)
        self.assertEqual(running_games(self.path,os.getuid()),{'1091500'})
    def test_library(self):
        a=self.path/'.local/share/Steam/steamapps';a.mkdir(parents=True);other=self.path/'other';(other/'steamapps').mkdir(parents=True);(a/'libraryfolders.vdf').write_text('"libraryfolders" { "1" { "path" "'+str(other)+'" }}');(other/'steamapps/appmanifest_1091500.acf').write_text('"AppState" { "name" "Cyberpunk 2077" }');self.assertEqual(steam_library(self.path),{'1091500':'Cyberpunk 2077'})
    def test_gpu_read_only(self):
        pci=self.path/'0000:03:00.0'; hw=pci/'hwmon/hwmon0';hw.mkdir(parents=True);(pci/'vendor').write_text('0x1002');(pci/'device').write_text('0x7550');(hw/'name').write_text('amdgpu');(hw/'temp1_input').write_text('42500');(hw/'temp1_label').write_text('edge');(hw/'fan1_input').write_text('1234');(pci/'gpu_busy_percent').write_text('65');card=self.path/'card0';card.mkdir();(card/'device').symlink_to(pci);result=gpus(self.path);self.assertEqual(result[0]['temperatures'],{'edge':42.5});self.assertEqual(result[0]['rpm'],1234);self.assertFalse(result[0]['curve_present'])
