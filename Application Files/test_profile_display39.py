"""Kraken profile regression checks. All device commands use simulated or recorded responses."""
import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from game_profiles import GameProfiles, default_profile
from portable import PortableController, LCD_MODEL


class ScreenSwitchingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c=PortableController(config=tmp.name,demo=True)
        self.c.action('startup')
        self.c.action('lcd',{'mode':'liquid'})
        self.c.run=Mock(wraps=self.c.run)
        self.c.action=Mock(wraps=self.c.action)
        self.p=GameProfiles(self.c)
        state=self.p.state()
        state['profiles'].update(Desktop=default_profile(),Truck=default_profile(),Racing=default_profile())
        state.update(enabled=True,desktop='Desktop',games={'123':'Truck','456':'Racing'},auto_brightness=True)
        self.p.save(state)
        for name,value in [('Desktop',0),('Truck',100),('Racing',100)]:
            self.p.patch_dashboard(name,{'capture_display':value})
        self.before=self.c.lcd_saved_path.read_bytes()

    def lcd_commands(self):
        return [call.args[0][3:] for call in self.c.run.call_args_list if call.args[0][:3]==['set','lcd','screen']]

    def arrive(self,*ids):
        for _ in range(2): self.p.tick(ids)
        return self.p.state()

    def config(self,**updates):
        return self.p.save({**self.p.state(),**updates})

    def test_twelve_transitions_and_no_duplicate_writes(self):
        self.config(auto_display=True)
        for _ in range(3):
            for game in ['123','456']:
                self.p.tick([game])
                self.assertEqual(self.p.switch_revision,len(self.lcd_commands()))
                for game_ids,trigger,level in [([game],'game',100),([], 'desktop',0)]:
                    s=self.arrive(*game_ids)
                    self.assertEqual(s['trigger'],trigger)
                    self.assertEqual(s['lighting_dashboard']['lcd_brightness'],level)
                    self.assertEqual(s['display_status']['state'],'accepted')
                    self.assertEqual(s['display_status']['brightness'],level)
                    self.assertTrue(s['display_status']['brightness_applied'])
                    self.p.tick(game_ids)
        self.assertEqual(self.lcd_commands(),[['brightness','100'],['brightness','0']]*6)
        self.assertEqual(self.c.lcd_saved_path.read_bytes(),self.before)
        self.assertEqual(self.p.switch_revision,12)
        self.assertFalse(any('speed' in call.args[0] for call in self.c.run.call_args_list))
        self.assertEqual(len(self.p.events),12)
        self.assertTrue(all(e['display']=='accepted' for e in self.p.events))

    def test_legacy_profiles_remain_opt_out_and_stale_save_preserves_flags(self):
        original=json.loads(self.p.path.read_text())
        for key in ('auto_brightness','auto_display'): original.pop(key)
        self.p.path.write_text(json.dumps(original))
        self.p=GameProfiles(self.c)
        self.assertFalse(self.p.state()['auto_brightness'])
        self.arrive('123')
        self.assertFalse(self.lcd_commands())
        self.config(auto_brightness=True,auto_display=False)
        s=self.p.state()
        s['profiles']['Truck']['brightnessEnabled']=False
        self.p.save(s)
        self.p.save(original)
        self.p=GameProfiles(self.c)
        self.assertTrue(self.p.state()['auto_brightness'])
        self.assertFalse(self.p.state()['profiles']['Truck']['brightnessEnabled'])
        self.arrive('123')
        self.assertFalse(self.lcd_commands())
        self.arrive()
        self.assertEqual(self.lcd_commands(),[['brightness','0']])
        for key in ('auto_brightness','auto_display'):
            with self.assertRaises(ValueError): self.config(**{key:1})

    def test_modes_and_brightness_have_separate_inclusion_controls(self):
        self.c._lcd_last_record=None
        s=self.p.state()
        s['profiles']['Truck'].update(displayEnabled=False,lightingEnabled=False)
        s['profiles']['Desktop'].update(brightnessEnabled=False)
        s['auto_display']=True
        self.p.save(s)
        self.arrive('123')
        self.assertFalse(self.c.action.called)
        self.arrive()
        self.assertEqual(self.lcd_commands(),[['brightness','100'],['liquid']])
        self.c.run.reset_mock()
        self.p.apply('Desktop')
        self.assertEqual(self.lcd_commands(),[['liquid']])
        self.p.apply('Truck')
        self.assertEqual(self.lcd_commands(),[['liquid'],['brightness','100']])

    def test_missing_screen_or_wrong_device_never_claim_success(self):
        self.config(games={'123':'Default'})
        s=self.arrive('123')
        self.assertEqual(s['display_status']['state'],'skipped')
        for _ in range(5): self.p.tick(['123'])
        self.assertEqual(len(self.p.events),1)
        self.c.selected['nzxt-kraken']='Another Kraken'
        s=self.arrive()
        self.assertEqual(s['display_status']['state'],'skipped')
        self.assertFalse(s['display_status']['brightness_applied'])
        self.assertFalse(self.lcd_commands())

    def test_temporary_unavailability_then_success_retries_only_screen(self):
        self.c.kraken_initialized=False
        self.assertEqual(self.arrive('123')['display_status']['state'],'pending')
        self.p.tick(['123'])
        self.c.kraken_initialized=True
        self.p.tick(['123'])
        self.p.tick(['123'])
        self.assertEqual(self.lcd_commands(),[['brightness','100']])
        self.assertEqual(self.p.display_status['retries'],2)
        self.assertEqual(self.p.display_status['state'],'accepted')
        self.assertEqual(self.p.switch_revision,1)
        self.assertEqual(sum(call.args[0]=='sync_rgb' for call in self.c.action.call_args_list),1)

    def test_persistent_busy_bounded_and_explicit_screen_retry(self):
        self.c.radiator_boost.active=True
        self.arrive('123')
        for _ in range(10): self.p.tick(['123'])
        self.assertEqual(self.p.display_status['retries'],2)
        self.assertEqual(self.p.display_status['state'],'failed')
        self.assertEqual(len(self.p.events),3)
        self.assertFalse(self.lcd_commands())
        with self.assertRaises(ValueError): self.p.retry_display('Racing')
        self.c.radiator_boost.active=False
        s=self.p.retry_display('Truck')
        self.assertEqual(s['display_status']['state'],'accepted')
        self.assertEqual(self.lcd_commands(),[['brightness','100']])
        with self.assertRaises(ValueError): self.p.retry_display('Truck')
        self.assertEqual(sum(call.args[0]=='sync_rgb' for call in self.c.action.call_args_list),1)

    def test_cancel_on_edit_selection_disable_or_competing_game(self):
        for event in ('edit','manual','capture','disable','device'):
            self.config(enabled=False)  # Saving an unchanged profile no longer resets detection.
            self.config(enabled=True)
            self.c.run.reset_mock()
            self.c.kraken_initialized=False
            self.arrive('123')
            self.c.kraken_initialized=True
            if event=='edit': self.p.cancel_display()
            if event=='manual': self.c.action('lcd',{'mode':'brightness','value':20})
            if event=='capture': self.p.patch_dashboard('Truck',{'capture_display':25})
            if event=='disable': self.config(enabled=False)
            if event=='device':
                name=self.c.selected['nzxt-kraken']
                self.c.choose('nzxt-kraken',None)
                self.c.choose('nzxt-kraken',name)
                self.c.kraken_initialized=True
            self.arrive('123')
            self.assertEqual(self.lcd_commands(),[['brightness','20']] if event=='manual' else [],event)

    def test_transient_overlap_or_new_candidate_pauses_then_resumes_pending_screen_only(self):
        for transient in (['456'],['123','456']):
            self.config(enabled=False)
            self.config(enabled=True)
            self.c.run.reset_mock()
            self.c.kraken_initialized=False
            self.arrive('123')
            revision=self.p.switch_revision
            self.c.kraken_initialized=True
            self.p.tick(transient)
            self.p.tick(['123'])
            self.assertFalse(self.lcd_commands())
            self.p.tick(['123'])
            self.assertEqual(self.lcd_commands(),[['brightness','100']])
            self.assertEqual(self.p.switch_revision,revision)
            self.assertEqual(self.p.display_status['retries'],1)

    def test_confirmed_new_target_discards_old_retry(self):
        self.c.kraken_initialized=False
        self.arrive('123')
        self.c.kraken_initialized=True
        self.arrive()
        self.arrive()
        self.assertEqual(self.lcd_commands(),[['brightness','0']])
        self.assertEqual(self.p.display_status['target'],'Desktop')
        self.assertEqual(self.p.display_status['retries'],0)
        self.p.cancel_display()
        with self.assertRaises(ValueError): self.p.retry_display('Desktop')

    def test_rgb_error_is_independent_and_history_has_no_raw_messages(self):
        self.c.action.side_effect=OSError('/private/device/secret')
        self.arrive('123')
        self.assertEqual(self.lcd_commands(),[['brightness','100']])
        self.assertEqual(self.p.events[0]['display'],'accepted')
        self.assertEqual(self.p.events[0]['lighting'],'failed')
        self.assertNotIn('secret',json.dumps(self.p.state()))
        for _ in range(20):
            self.arrive()
            self.arrive('123')
        self.assertEqual(len(self.p.events),30)
        self.assertEqual(self.p.events[0]['trigger'],'game')

    def test_partial_success_not_replayed(self):
        self.config(auto_display=True)
        self.c._lcd_last_record=None
        run=self.c.run
        def intermittent(args,role='nzxt-rgb'):
            if args[-1]=='liquid': return {'ok':False,'output':'unavailable'}
            return run(args,role)
        with patch.object(self.c,'run',side_effect=intermittent):
            self.arrive('123')
            self.assertEqual(self.p.display_status['state'],'pending')
            self.assertTrue(self.p.display_status['brightness_applied'])
        self.p.tick(['123'])
        self.assertEqual(self.lcd_commands(),[['brightness','100'],['liquid']])
        self.assertEqual(self.p.display_status['state'],'accepted')

    def test_schedule_application_startup_and_disabling_profiles(self):
        self.config(applications={'exe:/game':'Racing'})
        self.p.startup_pending=True
        self.p.apply('Desktop',automatic=True)
        self.assertEqual(self.p.trigger,'startup')
        self.p.startup_pending=False
        for _ in range(2): self.p.tick([],['exe:/game'])
        self.assertEqual(self.p.trigger,'application')
        with patch('game_profiles.scheduled_profile',return_value='Truck'):
            self.arrive()
        self.assertEqual(self.p.trigger,'schedule')
        self.assertEqual(self.lcd_commands(),[['brightness','0'],['brightness','100'],['brightness','100']])
        self.config(enabled=False)
        self.c.run.reset_mock()
        self.p.apply('Racing',automatic=True)
        self.assertFalse(self.lcd_commands())

    def test_resume_and_reconnect_only_restore_current_screen_once(self):
        with patch('game_profiles.sleep_time',return_value=10) as elapsed:
            self.arrive('123')
            elapsed.return_value=500
            self.arrive('123')
            self.assertEqual(self.lcd_commands(),[['brightness','100']]*2)
            self.c._lcd_online=False
            self.c.live_readings()
            self.arrive('123')
            self.arrive('123')
            self.assertEqual(self.lcd_commands(),[['brightness','100']]*3)
        self.assertEqual(self.p.switch_revision,1)

    def test_automatic_static_fallback_and_failed_gif_reuse_are_honest(self):
        self.config(auto_display=True)
        for mode,sample in [('static','lcd-test.png'),('gif','lcd-test.gif')]:
            image=base64.b64encode((Path(__file__).parent/'samples'/sample).read_bytes()).decode()
            self.c.selected['nzxt-kraken']=LCD_MODEL
            self.c.remember_applied_lcd({'mode':mode,'image':image})
            self.p.patch_dashboard('Truck',{'capture_display':100})
            self.c._lcd_last_record=None
            self.c.lcd_repair_enabled=True
            self.c.run.reset_mock()
            with patch.object(self.c,'_profile_lcd_command',wraps=self.c._profile_lcd_command) as call:
                self.p.apply('Truck',automatic=True)
                self.assertEqual(self.p.display_status['state'],'skipped')
                self.assertTrue(self.p.display_status['brightness_applied'])
                if mode=='static': self.assertEqual(call.call_count,1)
                self.assertNotIn(image,json.dumps(self.p.state()))
                self.assertFalse(self.c.lcd_restore_only)

    def test_gif_reuse_requires_repair_and_confirmed_slot_without_persistence(self):
        self.config(auto_display=True)
        image=base64.b64encode((Path(__file__).parent/'samples/lcd-test.gif').read_bytes()).decode()
        self.c.selected['nzxt-kraken']=LCD_MODEL
        self.c.remember_applied_lcd({'mode':'gif','image':image})
        self.p.patch_dashboard('Truck',{'capture_display':100})
        self.c.remember_applied_lcd({'mode':'liquid'})
        before=self.c.lcd_saved_path.read_bytes()
        self.c.demo=False
        self.c.binary='/mock/liquidctl'
        self.c.execute=Mock(return_value={'ok':True,'command':'list','output':'Device #0: '+LCD_MODEL})
        with patch.object(self.c,'lcd_process',return_value={'ok':True,'output':'GIF reused existing slot 4; no USB image upload.'}) as process:
            self.p.apply('Truck',automatic=True)
            process.assert_not_called()
            self.c.lcd_repair_enabled=True
            self.p.apply('Truck',automatic=True)
            self.assertTrue(self.p.display_status['mode_applied'])
            self.assertIn('--reuse-only',process.call_args.args[0])
            self.assertFalse(self.c.lcd_restore_only)
            self.assertEqual(before,self.c.lcd_saved_path.read_bytes())
