"""Regression tests using the demo controller, mocked timers and simulated errors."""
import tempfile
import unittest
from unittest.mock import Mock, patch

from portable import PortableController
from test_device_lighting40 import BLUE, HUB, MASTER, RED


class LightingRecoveryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        c = self.c = PortableController(config=directory.name, demo=True)
        c.action('startup')
        c.action('external_scan')
        timers = patch('portable.threading.Timer')
        timers.start()
        self.addCleanup(timers.stop)
        self.addCleanup(c.finish_lcd_test)
        c.run = Mock(wraps=c.run)

    def apply(self, rows):
        return self.c.action('lighting_apply', {**MASTER, 'individualLighting': rows})

    def eligible(self):
        return {t['id'] for t in self.c.lights.identify_targets()}

    def test_failed_device_only_becomes_eligible_again_after_successful_retry(self):
        c = self.c
        self.apply({'sdk:ram1': BLUE, 'sdk:ram2': BLUE, HUB+'led1': RED})
        with patch.object(c.external, 'action', return_value=[{'ok': True}, {'ok': False}]):
            response = self.apply({'sdk:ram1': dict(BLUE, color='00ff00')})
        self.assertFalse(response['ok'])
        self.assertEqual(self.eligible(), {'sdk:ram2', HUB+'led1'})
        self.assertTrue(c.action('lighting_retry')['ok'])
        self.assertIn('sdk:ram1', self.eligible())
        self.assertEqual(c.lights.last['sdk:ram1']['color'], '008000')

    def test_hub_timeout_invalidates_all_ports_but_not_memory(self):
        c = self.c
        self.apply({HUB+'led1': RED, HUB+'led2': RED, 'sdk:ram1': BLUE})
        with patch.object(c, 'run', side_effect=OSError('Timeout')):
            self.assertFalse(c.action('sync_rgb', MASTER)['ok'])
        self.assertFalse(any(key.startswith(HUB) for key in self.eligible()))
        self.assertIn('sdk:ram1', self.eligible())
        c.run.reset_mock()
        self.assertTrue(c.action('lighting_off')['ok'])
        c.run.assert_not_called()

    def test_failed_blackout_restore_can_be_retried_explicitly(self):
        c = self.c
        self.apply({'sdk:ram1': BLUE})
        c.action('lighting_off')
        with patch.object(c.external, 'action', side_effect=OSError('Disconnected')):
            response = c.action('lighting_restore')
        self.assertFalse(response['ok'])
        self.assertTrue(response['can_restore_lighting'])
        self.assertNotIn('sdk:ram1', c.lights.last)
        self.assertTrue(c.action('lighting_restore')['ok'])
        self.assertEqual(self.eligible(), {'sdk:ram1'})

    def start_screen(self):
        c = self.c
        c.action('lcd', {'mode': 'brightness', 'value': 0})
        c.start_lcd_test({'confirmed': True, 'device': c.selected['nzxt-kraken'],
                          'level': 0, 'revision': c.lcd_test_status()['revision']})
        return c._lcd_test[0]

    def commands(self):
        return [call.args[0][3:] for call in self.c.run.call_args_list
                if call.args[0][:3] == ['set', 'lcd', 'screen']]

    def test_mode_only_change_restores_brightness_before_switching(self):
        token = self.start_screen()
        self.c.action('lcd', {'mode': 'liquid'})
        self.assertFalse(self.c.lcd_test_status()['active'])
        self.assertTrue(self.c.finish_lcd_test(token)['ok'])
        self.assertEqual(self.commands(), [['brightness', '0'], ['brightness', '60'],
                                           ['brightness', '0'], ['liquid']])

    def test_newer_brightness_wins_across_picture_change_and_late_timer(self):
        token = self.start_screen()
        self.c.action('lcd', {'mode': 'brightness', 'value': 81})
        self.c.action('lcd', {'mode': 'orientation', 'value': 90})
        self.c.finish_lcd_test(token)
        self.assertEqual(self.commands(), [['brightness', '0'], ['brightness', '60'],
                                           ['brightness', '81'], ['orientation', '90']])

    def test_profile_mode_alone_restores_before_upload(self):
        self.start_screen()
        c = self.c
        def change_mode(*args):
            self.assertIsNone(c._lcd_test)
            self.assertEqual(self.commands()[-1], ['brightness', '0'])
            return 'accepted', ''
        with patch.object(c, '_profile_mode', side_effect=change_mode) as upload:
            c.profile_screen({'device': c.selected['nzxt-kraken']}, {'mode'}, c.lcd_edit_id)
        upload.assert_called_once()

    def test_picture_edit_after_reconnection_never_restores_to_new_connection(self):
        self.start_screen()
        self.c.lcd_reconnect_id += 1
        self.c.action('lcd', {'mode': 'liquid'})
        self.assertFalse(self.c.lcd_test_status()['ok'])
        self.assertEqual(self.commands(), [['brightness', '0'], ['brightness', '60'], ['liquid']])

    def test_restore_failure_survives_mode_change(self):
        token = self.start_screen()
        with patch.object(self.c, '_profile_lcd_command', return_value=('failed', '')):
            self.c.action('lcd', {'mode': 'liquid'})
        status = self.c.finish_lcd_test(token)
        self.assertFalse(status['ok'])
        self.assertIn('Restore failed', status['message'])
        self.assertEqual(self.commands()[-1], ['liquid'])
