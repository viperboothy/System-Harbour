"""Read-only GPU driver advice. Synthetic files and a mocked API handler only."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from controller import Handler
from driver_setup import HEADER, driver_status


class DriverReadinessTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base=Path(folder.name)
        self.conf,self.mask,self.boot,self.cmd=(base/name for name in ('option.conf','mask','stat','cmdline'))
        self.mask.write_text('0xfff7bfff\n')
        self.boot.write_text('cpu 0 1 2\nbtime 1000\nprocesses 3\n')
        self.cmd.write_text('quiet')
        self.saved=HEADER+'options amdgpu ppfeaturemask=0xfff7ffff\n'
        self.conf.write_text(self.saved)
        os.utime(self.conf,(1100,1100))

    def status(self):
        return driver_status(self.conf,self.mask,self.boot,self.cmd)

    def test_distinguishes_new_option_from_ineffective_option_after_boot(self):
        with patch('driver_setup.subprocess.run') as command:
            before=self.status()
            self.assertEqual(before['state'],'restart_required')
            self.assertTrue(before['managed'])
            self.assertFalse(before['overdrive'])
            self.boot.write_text('btime 1200\n')
            self.assertEqual(self.status()['state'],'not_applied')
            self.assertEqual(self.conf.read_text(),self.saved)
            self.assertEqual(self.mask.read_text(),'0xfff7bfff\n')
            command.assert_not_called()

    def test_active_setting_does_not_request_restart(self):
        self.mask.write_text('0xfff7ffff')
        self.assertTrue(self.status()['overdrive'])
        self.assertEqual(self.status()['state'],'enabled')
        self.conf.unlink()
        self.assertEqual(self.status()['state'],'enabled')
        self.assertFalse(self.status()['managed'])

    def test_disabled_without_saved_option_or_with_existing_boot_parameter(self):
        self.conf.unlink()
        self.assertEqual(self.status()['state'],'unconfigured')
        self.cmd.write_text('quiet amdgpu.ppfeaturemask=0xfff7bfff')
        self.assertEqual(self.status()['state'],'conflict')

    def test_refuse_foreign_files_symlinks_and_options_missing_the_bit(self):
        self.conf.write_text('foreign')
        self.assertFalse(self.status()['managed'])
        self.assertEqual(self.status()['state'],'conflict')
        self.conf.write_text(self.saved.replace('0xfff7ffff','0xfff7bfff'))
        self.assertEqual(self.status()['state'],'conflict')
        self.conf.unlink()
        self.conf.symlink_to(self.mask)
        self.assertEqual(self.status()['state'],'conflict')
        self.assertFalse(self.status()['managed'])

    def test_unknown_mask_or_unreliable_boot_data_does_not_recommend_a_restart(self):
        for value in ('btime 1100\n','btime 0\n','btime 99999999999\n','invalid'):
            self.boot.write_text(value)
            self.assertEqual(self.status()['state'],'unknown')
        self.boot.unlink()
        self.assertEqual(self.status()['state'],'unknown')
        self.mask.write_text('0x10fffffff')
        self.assertIsNone(self.status()['overdrive'])
        self.mask.unlink()
        self.assertEqual(self.status()['state'],'unknown')
        self.assertTrue(self.status()['managed'])

    def test_gpu_endpoint_preserves_legacy_flag_and_avoids_host_reads_in_demo(self):
        handler=Handler.__new__(Handler)
        handler.path='/api/gpu'
        handler.valid_host=handler.authenticated=lambda: True
        handler.reply=Mock()
        handler.server=SimpleNamespace(controller=SimpleNamespace(demo=False))
        result=self.status()
        with patch('driver_setup.driver_status',return_value=result) as inspect, \
                patch('gpu_cooling.gpus',return_value=[]) as gpus, \
                patch('gpu_cooling.detected_conflicts',return_value=[]), \
                patch('system_monitor.HOST.sample',return_value={}), \
                patch('reliability.BACKEND_USAGE.sample',return_value={}), \
                patch('controller.cpu_temperature',return_value=None):
            handler.do_GET()
            code,response=handler.reply.call_args.args
            self.assertEqual(code,200)
            self.assertIs(response['driver_configured'],True)
            self.assertEqual(response['driver_status'],result)
            handler.server.controller.demo=True
            handler.do_GET()
            code,response=handler.reply.call_args.args
            self.assertEqual(code,200)
            self.assertIs(response['driver_configured'],False)
            self.assertEqual(response['driver_status']['state'],'unknown')
            inspect.assert_called_once_with()
            gpus.assert_called_once_with()
