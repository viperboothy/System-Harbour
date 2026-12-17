import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import gpu_cooling as gpu

class AdminSessionTests(unittest.TestCase):
    def test_private_helper_rejects_invalid_targets_and_reuses_pipe(self):
        proc=subprocess.Popen([sys.executable,'-I',str(Path(gpu.__file__)),'--cooling-session'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            for _ in range(2):
                proc.stdin.write(json.dumps({'pci':'../../etc','operation':'apply','points':[]})+'\n'); proc.stdin.flush()
                result=json.loads(proc.stdout.readline())
                self.assertFalse(result['ok']); self.assertIn('Invalid GPU PCI address',result['error'])
            proc.stdin.close(); self.assertEqual(proc.wait(timeout=3),0)
        finally:
            if proc.poll() is None: proc.kill(); proc.wait()
            proc.stdout.close()
    def test_lock_requires_confirmation_and_closes_session(self):
        with patch('gpu_cooling.close_admin_session') as close:
            with self.assertRaises(ValueError): gpu.request_fan_control({'operation':'lock_admin'})
            self.assertTrue(gpu.request_fan_control({'operation':'lock_admin','confirmed':True})['ok']); close.assert_called_once()
    def test_demo_cannot_unlock(self):
        with self.assertRaises(ValueError): gpu.request_fan_control({'operation':'lock_admin','confirmed':True},demo=True)
