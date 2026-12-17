"""Graphical administrator setup regressions (mocked elevation, no OS changes)."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import gpu_cooling as gpu

ROOT=Path(__file__).parent
class GraphicalAuthorisation(unittest.TestCase):
    def data(self,operation='permanent_install',**other):
        return {'operation':operation,'confirmed':True,'factory_verified':True,**other}

    def run_setup(self,operation='permanent_install',state='ready',returncode=0,stdout='',stderr=''):
        runner=Mock(return_value=subprocess.CompletedProcess([],returncode,stdout,stderr))
        with patch.object(Path,'is_file',return_value=True),patch.object(gpu,'systemwide_state',return_value='inactive'),patch.object(gpu,'permanent_state',return_value=state),patch.object(gpu,'_SESSION',None):
            result=gpu.request_permanent_setup(self.data(operation),runner=runner)
        return result,runner

    def test_install_and_repair_pass_fixed_snapshot_to_polkit(self):
        for op in ('permanent_install','permanent_repair'):
            result,runner=self.run_setup(op)
            self.assertTrue(result['ok'])
            args=runner.call_args.args[0];kw=runner.call_args.kwargs
            self.assertEqual(args[:4],['/usr/bin/pkexec','--disable-internal-agent','/usr/bin/bash','-c'])
            self.assertEqual(args[4],(ROOT/'permanent-gpu-auth.sh').read_text())
            self.assertEqual(args[5:],['system-harbour-gpu-setup','install','--gui-confirmed'])
            self.assertEqual(kw['input'],(ROOT/'gpu_cooling.py').read_text())
            self.assertNotIn('shell',kw)
            self.assertFalse(gpu.PERMANENT_SETUP_BUSY.is_set())

    def test_revoke_fixed_command(self):
        result,runner=self.run_setup('permanent_revoke',state='not_installed')
        self.assertTrue(result['ok'])
        self.assertEqual(runner.call_args.args[0][-2:],'revoke --gui-confirmed'.split())
        self.assertEqual(runner.call_args.kwargs['input'],'')

    def test_confirm_demo_and_extra_fields(self):
        runner=Mock()
        for data,demo in ((self.data(confirmed=False),False),(self.data(factory_verified=False),False),(self.data(),True),(self.data(command='anything'),False),(self.data('arbitrary_shell'),False),(self.data('permanent_install',uid=0),False)):
            with self.assertRaises(ValueError): gpu.request_permanent_setup(data,demo,runner)
        runner.assert_not_called()

    def test_setup_blocked_while_gpu_lock_held(self):
        runner=Mock()
        with patch.object(Path,'is_file',return_value=True),gpu.CURVE_LOCK:
            with self.assertRaisesRegex(ValueError,'still running'):
                gpu.request_permanent_setup(self.data(),runner=runner)
        runner.assert_not_called()

    def test_background_unknown_and_active_block_setup(self):
        runner=Mock()
        for state in ('active','unknown','unsupported'):
            with patch.object(Path,'is_file',return_value=True),patch.object(gpu,'systemwide_state',return_value=state):
                with self.assertRaisesRegex(ValueError,'Stop background'):
                    gpu.request_permanent_setup(self.data(),runner=runner)
        runner.assert_not_called()

    def test_supervised_gpu_hold_blocks_setup(self):
        runner=Mock();session=Mock();session.poll.return_value=None
        with patch.object(Path,'is_file',return_value=True),patch.object(gpu,'systemwide_state',return_value='inactive'),patch.object(gpu,'_SESSION',session),patch.object(gpu,'session_request',return_value={'ok':True,'holding':True}),patch.object(gpu,'close_admin_session') as close:
            with self.assertRaisesRegex(ValueError,'Stop supervised'):
                gpu.request_permanent_setup(self.data(),runner=runner)
            close.assert_not_called()
        runner.assert_not_called()

    def test_session_close_failure_blocks(self):
        runner=Mock()
        with patch.object(Path,'is_file',return_value=True),patch.object(gpu,'systemwide_state',return_value='inactive'),patch.object(gpu,'_SESSION',None),patch.object(gpu,'close_admin_session',return_value=False):
            with self.assertRaisesRegex(ValueError,'did not close cleanly'):
                gpu.request_permanent_setup(self.data(),runner=runner)
        runner.assert_not_called()

    def test_status_mismatch_and_cancellation(self):
        with self.assertRaisesRegex(ValueError,'service status'):
            self.run_setup(state='unavailable')
        with self.assertRaisesRegex(ValueError,'cancelled'):
            self.run_setup(returncode=126)
        with self.assertRaisesRegex(ValueError,'unavailable or denied'):
            self.run_setup(returncode=127)
        self.assertFalse(gpu.PERMANENT_SETUP_BUSY.is_set())

    def test_gpu_commands_blocked_while_setup_busy(self):
        gpu.PERMANENT_SETUP_BUSY.set()
        try:
            with self.assertRaisesRegex(ValueError,'setup is in progress'):
                gpu.request_fan_control({'operation':'unlock_admin','confirmed':True,'remember_admin':True})
            j=gpu.request_fan_control({'operation':'admin_status','confirmed':True})
            self.assertTrue(j['permanent_setup_busy'])
        finally:
            gpu.PERMANENT_SETUP_BUSY.clear()

    def test_gui_and_manual_paths_remain(self):
        html=(ROOT/'interface.html').read_text();script=(ROOT/'permanent-gpu-auth.sh').read_text()
        for s in ('gpuPermanentInstall','gpuPermanentRepair','gpuPermanentRevoke','factory_verified:true','Manual recovery','graphical_setup_available'):
            self.assertIn(s,html)
        for s in ('PKEXEC_UID','SUDO_UID','--gui-confirmed','/usr/bin/cat > "$helper"','read -r -p'):
            self.assertIn(s,script)
        self.assertNotIn('permanent_install',gpu.PERMANENT_OPERATIONS)
