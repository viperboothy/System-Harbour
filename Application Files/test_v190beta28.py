"""Permanent GPU authorisation tests: no privileged writes, hardware or unit installation."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
import gpu_cooling as gpu

ROOT=Path(__file__).parent

class PermanentAuthorisationTests(unittest.TestCase):
    def test_uninstalled_is_normal_approval(self):
        with tempfile.TemporaryDirectory() as d, patch.object(gpu,'PERMANENT_HELPER',Path(d)/'gpu.py'),patch.object(gpu,'PERMANENT_SOCKET',Path(d)/'gpu.sock'),patch.object(gpu,'PERMANENT_UNIT',Path(d)/'unit'),patch.object(gpu,'PERMANENT_SERVICE_UNIT',Path(d)/'service'):
            self.assertEqual(gpu.permanent_state(),'not_installed')
            self.assertFalse(gpu.permanent_available())

    def test_unavailable_does_not_fall_back_to_pkexec(self):
        with patch.object(gpu,'permanent_state',return_value='update_required'),patch.object(gpu.shutil,'which') as which:
            with self.assertRaisesRegex(ValueError,'update required'):
                gpu.request_fan_control({'operation':'unlock_admin','confirmed':True,'remember_admin':True})
            which.assert_not_called()

    def test_permanent_socket_replaces_pkexec(self):
        with patch.object(gpu,'permanent_state',return_value='ready'),patch.object(gpu,'session_request',return_value={'ok':True}) as req,patch.object(gpu.shutil,'which') as which:
            self.assertTrue(gpu.request_fan_control({'operation':'unlock_admin','confirmed':True,'remember_admin':True})['ok'])
            self.assertEqual(req.call_args.args[0],'permanent')
            which.assert_not_called()

    def test_client_rejects_non_root_peer(self):
        fake=Mock()
        with patch.object(gpu.socket,'socket',return_value=fake),patch.object(gpu,'peer_uid',return_value=1000):
            with self.assertRaisesRegex(ValueError,'not owned'): gpu.PermanentSession()
            fake.close.assert_called_once()

    def test_socket_auth_identifies_real_peer(self):
        a,b=socket.socketpair()
        try: self.assertEqual(gpu.peer_uid(a),os.getuid())
        finally: a.close(); b.close()

    def test_allowlist_rejects_unknown_operation_and_accepts_unlock(self):
        a,b=socket.socketpair()
        code="import sys,socket;sys.path.insert(0,sys.argv[1]);import gpu_cooling as g;g.serve_admin_session(socket.socket(fileno=int(sys.argv[2])))"
        proc=subprocess.Popen([sys.executable,'-I','-c',code,str(ROOT),str(b.fileno())],pass_fds=(b.fileno(),),stderr=subprocess.PIPE)
        b.close(); a.settimeout(5)
        try:
            with a.makefile('rb') as f:
                # Split the request; service must handle partial socket frames.
                a.sendall(b'{"operation":')
                a.sendall(b'"arbitrary_shell"}\n')
                self.assertIn('not permitted',json.loads(f.readline())['error'])
                a.sendall(b'{"operation":"unlock_admin"}\n')
                self.assertEqual(json.loads(f.readline())['idle_timeout_seconds'],7200)
                a.sendall(b'{"operation":"static_status"}\n')
                self.assertTrue(json.loads(f.readline())['ok'])
            a.shutdown(socket.SHUT_WR)
            self.assertEqual(proc.wait(timeout=5),0)
        finally:
            a.close()
            if proc.poll() is None: proc.kill();proc.wait()
            proc.stderr.close()

    def test_permanent_service_entrypoint_rejects_wrong_peer(self):
        a,b=socket.socketpair()
        proc=subprocess.Popen([sys.executable,'-I',str(ROOT/'gpu_cooling.py'),'--permanent-session',str(os.getuid()+1)],stdin=b,stdout=b,stderr=subprocess.PIPE)
        b.close()
        try: self.assertEqual(proc.wait(timeout=5),1)
        finally:
            a.close()
            if proc.poll() is None: proc.kill();proc.wait()
            proc.stderr.close()

    def test_script_has_narrow_service_configuration(self):
        s=(ROOT/'permanent-gpu-auth.sh').read_text()
        for snippet in ('SocketMode=0600','SocketUser=$uid','Accept=yes','MaxConnections=1','NoNewPrivileges=yes','ProtectHome=yes','ProtectSystem=strict','--permanent-session $uid','disable --now','/var/lib/system-harbour-gpu/gpu_cooling.py','StandardInput=socket','RestrictAddressFamilies=AF_UNIX'):
            self.assertIn(snippet,s)
        for snippet in ('NOPASSWD','steamos-readonly','chmod 777','sudoers'):
            self.assertNotIn(snippet,s)

    def test_ui_and_install_include_new_service(self):
        s=(ROOT/'interface.html').read_text()
        self.assertIn('Permanent GPU authorisation (optional)',s)
        self.assertIn('permanent-gpu-auth.sh" revoke',s)
        self.assertIn('permanent-gpu-auth.sh" install',s)
        self.assertIn('Other programs running as your account',s)
        self.assertIn('permanent-gpu-auth.sh',(ROOT/'install.sh').read_text())
