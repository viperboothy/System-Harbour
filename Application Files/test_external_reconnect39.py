"""Session stop and lighting recovery with simulated SDK requests only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from external_rgb import ExternalRGB
from portable import PortableController
from ram_access import DETECTOR
from test_sync_inventory import RAM


class ReconnectTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        e = self.rgb = ExternalRGB()
        e.venv = self.root / 'bridge'
        (e.venv / 'bin').mkdir(parents=True)
        (e.venv / 'bin/python').touch()
        self.manager = m = e.manager = Mock()
        m.stop.return_value = m.stop_all.return_value = 'Stopped'
        m.state.return_value = {}
        m.listening.return_value = m.running.return_value = m.other_running.return_value = False
        m.gui = None
        m.detector_config.return_value = ({}, {DETECTOR: True, 'NZXT': False})
        m.approved_detectors.return_value = m.verified_detectors.return_value = [DETECTOR]
        m.is_nzxt_detector.return_value = False
        e.check_inventory = Mock()
        e.sdk_request = Mock()
        e.inventory = {'ram': [RAM, dict(RAM, Locator='B2')]}
        rows = [dict(key=k, name=k, type='DRAM', usable=True, nzxt=False,
                     modes=[dict(name='Static', color=True)]) for k in ('A2', 'B2')]
        rows[0]['modes'].append(dict(name='Off', color=False))
        e.devices = rows
        e.rgb_scan_complete = True
        e.connection_status = 'Connected'
        self.success = dict(ok=True, devices=rows, message='OK')
        self.disconnected = dict(ok=False, message='Connection refused')
        self.off = dict(key='A2', mode='Off', color='000000')

    def test_manual_stops_block_late_startup_and_recovery_until_scan(self):
        e = self.rgb
        for action in ('external_stop', 'external_stop_all'):
            with self.subTest(action=action):
                self.manager.listening.return_value = True
                self.assertTrue(e.action(action, {'approved': True})[0]['ok'])
                self.assertEqual(e.connection_health(), 'Stopped by user')
                self.assertFalse(e.devices)
                self.assertFalse(e.rgb_scan_complete)
                self.assertTrue(e.action('external_startup', {})[0]['pending'])
                self.assertFalse(e.action('external_apply', self.off)[0]['ok'])
                with self.assertRaises(ValueError):
                    e.recover_sdk('python', dict(self.off, action='apply'))
                e.check_inventory.assert_not_called()
                self.manager.start.assert_not_called()
                e.sdk_request.assert_not_called()
                e.sdk_request.side_effect = [self.disconnected, self.success]
                self.assertFalse(e.action('external_scan', {})[0]['ok'])
                self.assertTrue(e.stopped_by_user)
                self.assertTrue(e.action('external_scan', {})[0]['ok'])
                self.assertFalse(e.stopped_by_user)
                self.assertEqual(e.devices, self.success['devices'])
                e.sdk_request.reset_mock()

    def test_stop_all_requires_approval_and_failed_stop_suspends_recovery(self):
        e = self.rgb
        self.assertFalse(e.action('external_stop_all', {})[0]['ok'])
        self.manager.stop_all.assert_not_called()
        self.assertFalse(e.stopped_by_user)
        self.assertTrue(e.devices)
        self.manager.stop_all.side_effect = ValueError('Process still running')
        self.assertFalse(e.action('external_stop_all', {'approved': True})[0]['ok'])
        self.assertIn('unconfirmed', e.connection_health())
        self.assertTrue(e.startup()[0]['pending'])
        self.manager.start.assert_not_called()

    def test_managed_restart_retries_off_and_static_black_without_losing_preference(self):
        e = self.rgb
        c = PortableController(config=self.root, demo=True)
        c.external = e
        c.state = Mock(return_value={})
        e.sdk_request.side_effect = [self.disconnected, self.success, self.success, self.success]
        settings = dict(color='abcdef', brightness=65, effect='rainbow', off=True)
        self.assertTrue(c.sync_rgb(settings)['ok'])
        self.assertEqual([call.args[1] for call in e.sdk_request.call_args_list], [
            dict(self.off, action='apply'), dict(action='scan'), dict(self.off, action='apply'),
            dict(action='apply', key='B2', mode='Static', color='000000')])
        self.manager.start.assert_called_once_with(True)
        self.manager.remember_verified.assert_called_once()
        self.assertEqual(json.loads(c.master_path.read_text()), settings)

    def test_missing_second_module_blocks_retry_and_verification(self):
        e = self.rgb
        e.sdk_request.side_effect = [self.disconnected, dict(self.success, devices=e.devices[:1])]
        self.assertFalse(e.action('external_apply', self.off)[0]['ok'])
        self.assertEqual(e.sdk_request.call_count, 2)
        self.manager.stop.assert_called_once()
        self.manager.remember_verified.assert_not_called()
        self.assertFalse(e.devices)
