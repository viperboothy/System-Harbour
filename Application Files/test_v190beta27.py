"""No real hardware, root authentication or OS permission changes."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import gpu_cooling as gpu

class ReusableApprovalTests(unittest.TestCase):
    def test_unlock_requires_explicit_confirmation_and_opt_in(self):
        with patch.object(gpu, 'session_request') as session:
            for data in ({'operation':'unlock_admin'}, {'operation':'unlock_admin','confirmed':True}):
                with self.assertRaises(ValueError): gpu.request_fan_control(data)
            with self.assertRaises(ValueError): gpu.request_fan_control({'operation':'unlock_admin','confirmed':True,'remember_admin':True},demo=True)
            session.assert_not_called()
    @patch.object(gpu,'permanent_state',return_value='not_installed')
    def test_unlock_only_sends_bounded_operation(self, _state):
        with patch.object(gpu.shutil, 'which', return_value='/usr/bin/pkexec'), patch.object(gpu, 'session_request', return_value={'ok':True}) as session:
            gpu.request_fan_control({'operation':'unlock_admin','confirmed':True,'remember_admin':True,'pci':'ignored','points':[1,2]})
            self.assertEqual(session.call_args.args[0],'/usr/bin/pkexec')
            self.assertEqual(json.loads(session.call_args.args[2]),{'operation':'unlock_admin'})
    def test_status_does_not_authenticate_or_extend(self):
        proc=Mock();proc.poll.return_value=None
        with patch.object(gpu,'_SESSION',proc),patch.object(gpu,'_SESSION_IDLE_SECONDS',7200),patch.object(gpu,'session_request') as request:
            self.assertTrue(gpu.request_fan_control({'operation':'admin_status','confirmed':True})['admin_session'])
            proc.poll.return_value=0
            self.assertFalse(gpu.request_fan_control({'operation':'admin_status','confirmed':True})['admin_session'])
            request.assert_not_called()
    def test_helper_unlock_and_reuse_without_hardware_write(self):
        proc=subprocess.Popen([sys.executable,'-I',str(Path(gpu.__file__)),'--cooling-session'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            for operation in ('unlock_admin','static_status'):
                proc.stdin.write(json.dumps({'operation':operation})+'\n');proc.stdin.flush()
                reply=json.loads(proc.stdout.readline());self.assertTrue(reply['ok']);self.assertEqual(reply['idle_timeout_seconds'],7200)
            proc.stdin.close();self.assertEqual(proc.wait(timeout=5),0)
        finally:
            if proc.poll() is None: proc.kill();proc.wait()
            proc.stdout.close()
    def test_explicit_ui_unlock(self):
        html=Path(__file__).with_name('interface.html').read_text()
        self.assertIn('id="gpuUnlockAdmin"',html)
        self.assertIn("operation:'unlock_admin',confirmed:true,remember_admin:true",html)
        self.assertIn("operation:'admin_status',confirmed:true",html)
