"""Automation exercises with simulated windows and isolated hardware."""
import base64
import os
from pathlib import Path
from types import SimpleNamespace as N
import tempfile
import unittest
from unittest.mock import patch
from game_profiles import GameProfiles,default_profile,foreground_supported,foreground_pid,running_games
from portable import PortableController,LCD_MODEL
from reliability import validate_backup

class Automation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c=self.c=PortableController(config=tmp.name,demo=True)
        c.action('startup');c.action('external_startup')
        p=self.p=GameProfiles(c)
        state=p.state()
        state.update(enabled=True,games={'20':'Game'},desktop='Default')
        state['profiles']['Game']=default_profile()
        p.save(state)

    def test_native_only_and_stable_window_identity(self):
        with patch.dict(os.environ,DISPLAY=':0',XDG_SESSION_TYPE='wayland'):
            self.assertFalse(foreground_supported())
            self.assertIsNone(foreground_pid())
        active=N(stdout=b'_NET_ACTIVE_WINDOW(WINDOW): window id # 0x146')
        pid=N(stdout=b'_NET_WM_PID(CARDINAL) = '+str(os.getpid()).encode())
        with patch('game_profiles.foreground_supported',return_value=True),patch('subprocess.run',side_effect=[active,pid,active,active,pid,N(stdout=b'changed')]):
            self.assertEqual(foreground_pid(),os.getpid())
            self.assertIsNone(foreground_pid())

    def test_id_filter_is_per_process(self):
        path=self.p.path.parent
        for n in ['1','2']:
            (path/n).mkdir()
            (path/n/'environ').write_bytes(b'SteamAppId='+n.encode()+b'\0')
        self.assertEqual(running_games(path,pid=1),{'1'})
        self.assertEqual(running_games(path),{'1','2'})

    def test_opt_in_static_upload_once_with_repair_and_no_saved_graphic_change(self):
        p,c=self.p,self.c
        data=base64.b64encode(Path(__file__).with_name('samples').joinpath('lcd-test.png').read_bytes()).decode()
        c.selected['nzxt-kraken']=LCD_MODEL
        c.remember_applied_lcd(dict(mode='static',image=data))
        p.patch_dashboard('Game',{'capture_display':80})
        c.remember_applied_lcd(dict(mode='liquid'))
        manual=c.lcd_saved_path.read_bytes()
        p.save({**p.state(),'auto_static':True})
        p.apply('Game',automatic=True)
        self.assertIn('approval',p.display_status['message'])
        c.lcd_repair_enabled=True
        with patch.object(c,'_profile_lcd_command',wraps=c._profile_lcd_command) as command:
            for _ in range(2):p.apply('Game',automatic=True)
            command.assert_called_once()
            self.assertTrue(p.display_status['ok'])
        self.assertEqual(manual,c.lcd_saved_path.read_bytes())
        safe=validate_backup(dict(demo=True,schema=1,profiles=p.data,controls={}),True)
        self.assertFalse(safe['profiles']['auto_static'])

    def test_wake_once_not_on_poll_and_inactive_after_active_edits(self):
        p,c=self.p,self.c
        with patch('game_profiles.sleep_time',return_value=4) as sleep,patch.object(c.lights,'resume',wraps=c.lights.resume) as resume:
            for _ in range(5):p.tick(['20'])
            self.assertIn('Steam 20',p.state()['detection_reason'])
            resume.assert_not_called()
            sleep.return_value=20
            for _ in range(3):p.tick(['20'])
            resume.assert_called_once()
            p.apply('Game',automatic=True)
            p.patch_dashboard('Game',{'lighting':{'brightness':0}})
            sleep.return_value=50
            p.tick(['20'])
            resume.assert_called_once()
