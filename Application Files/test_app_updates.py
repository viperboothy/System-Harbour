"""Exercise updates with isolated app folders, a synthetic ZIP and no hardware or network."""
from contextlib import ExitStack
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import app_updates as updates
import controller
import gpu_cooling as gpu
import maintenance
from test_update_package import archive, release_files, VERSION as NEXT


class UpdateTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.dest, self.cfg = self.root / 'app', self.root / 'config'
        self.dest.mkdir()
        self.cfg.mkdir()
        self.files = maintenance.FILES + maintenance.EXTRAS
        for name in self.files:
            shutil.copyfile(Path(__file__).with_name(name), self.dest / name)
        (self.cfg / 'profiles.json').write_text('user profile')
        (self.dest / 'window-venv').mkdir()
        self.original = {n: (self.dest / n).read_bytes() for n in self.files}
        self.payload = archive(release_files())
        self.selected = dict(version=NEXT, sha256=hashlib.sha256(self.payload).hexdigest())
        self.offer = dict(available=True, size=len(self.payload), tag='v'+NEXT, **self.selected)
        self.check = stack.enter_context(patch('github_releases.check_release', return_value=self.offer))
        self.download = stack.enter_context(patch('github_releases.download_release', return_value=self.payload))
        stack.enter_context(patch('app_updates.installed_paths', return_value=(self.dest,self.cfg)))
        self.system = stack.enter_context(patch.object(gpu,'systemwide_state',return_value='inactive'))
        stack.enter_context(patch.object(gpu,'_SESSION',None))
        self.c = SimpleNamespace(demo=False,startup_done=True,external_startup_done=True,pending_actions=0,
                                 radiator_boost=SimpleNamespace(active=False,recovery_ok=None))
        self.server = SimpleNamespace(controller=self.c,profiles=SimpleNamespace(thread=None),
                                      monitor=SimpleNamespace(thread=None))
        self.manager = updates.Updates()

    def send(self,op,**data):
        self.assertTrue(self.manager.enter())
        try:
            return self.manager.handle(self.server,dict(operation=op,**data))
        finally:
            self.manager.leave()

    def stage(self):
        self.send('check')
        self.assertTrue(self.send('download',**self.selected)['ready'])

    def install(self):
        return self.send('install',confirmed=True,**self.selected)

    def unchanged(self):
        self.assertEqual(self.original,{n:(self.dest / n).read_bytes() for n in self.files})
        self.assertEqual((self.cfg / 'profiles.json').read_text(),'user profile')

    def test_confirmed_install_only_after_shutdown_with_snapshot_and_rollback(self):
        self.stage()
        self.assertTrue(self.install()['restarting'])
        self.unchanged()
        self.assertFalse(self.manager.enter())
        self.assertEqual(self.manager.finish(self.server),'installed')
        self.assertTrue((self.dest / 'window-venv').is_dir())
        self.assertEqual((self.cfg / 'profiles.json').read_text(),'user profile')
        self.assertIn(NEXT,(self.dest / 'interface.html').read_text())
        snapshot, = (self.cfg / 'app-rollbacks').glob('snapshot-*')
        maintenance.validate(snapshot)
        maintenance.rollback(self.dest,self.cfg,snapshot.name)
        self.assertEqual((self.dest / 'controller.py').read_bytes(),self.original['controller.py'])

    def test_reject_demo_foreign_fields_stale_offer_and_missing_confirmation(self):
        self.c.demo=True
        with self.assertRaises(ValueError): self.send('check')
        self.c.demo=False
        with self.assertRaises(ValueError): self.send('check',url='file:///untrusted')
        self.check.assert_not_called()
        self.send('check')
        with self.assertRaises(ValueError): self.install()
        with self.assertRaises(ValueError): self.send('download',version='0.1.0',sha256=self.selected['sha256'])
        self.download.assert_not_called()
        self.stage()
        with self.assertRaises(ValueError): self.send('install',confirmed=1,**self.selected)
        self.send('check')
        with self.assertRaises(ValueError): self.install()
        self.assertFalse(self.manager.pending)
        self.unchanged()

    def test_network_error_or_corrupt_bytes_do_not_replace_files(self):
        self.send('check')
        self.download.side_effect=ValueError('offline')
        with self.assertRaisesRegex(ValueError,'offline'): self.send('download',**self.selected)
        self.download.side_effect=None
        self.download.return_value=b'damaged'
        with self.assertRaises(ValueError): self.send('download',**self.selected)
        self.assertIsNone(self.manager.payload)
        self.unchanged()

    def test_block_active_unverified_or_racing_cooling(self):
        self.stage()
        for state in ['active','activating','deactivating','failed','unknown']:
            self.system.return_value=state
            with self.assertRaises(ValueError): self.install()
        self.system.return_value='inactive'
        with patch.object(gpu,'_SESSION',Mock(poll=Mock(return_value=None))), patch.object(gpu,'session_request') as heartbeat:
            with self.assertRaises(ValueError): self.install()
            heartbeat.assert_not_called()
        with gpu.CURVE_LOCK:
            with self.assertRaises(ValueError): self.install()
        self.c.radiator_boost.active=True
        with self.assertRaises(ValueError): self.install()
        self.c.radiator_boost.active=False
        self.manager.enter()
        with self.assertRaises(ValueError): self.install()
        self.manager.leave()
        self.assertFalse(self.manager.pending)
        self.install()
        self.system.return_value='active'
        self.assertEqual(self.manager.finish(self.server),'unchanged')
        self.unchanged()

    def test_failed_mid_install_restores_all_files(self):
        self.stage()
        self.install()
        replace=os.replace
        def simulate_failure(src,dst):
            if Path(src).parent.name.startswith('.update-') and Path(dst).name=='controller.py':
                raise OSError('simulated replacement failure')
            return replace(src,dst)
        with patch('app_updates.os.replace',side_effect=simulate_failure):
            self.assertEqual(self.manager.finish(self.server),'unchanged')
        self.unchanged()

    def test_no_install_if_workers_are_still_running(self):
        with self.assertRaises(ValueError): self.manager.finish(self.server)
        self.stage()
        self.install()
        self.server.monitor.thread=Mock(is_alive=Mock(return_value=True))
        self.assertEqual(self.manager.finish(self.server),'unchanged')
        self.unchanged()

    def test_archive_checked_again_before_writes(self):
        self.stage()
        self.install()
        self.manager.payload=b'not the approved release'
        self.assertEqual(self.manager.finish(self.server),'unchanged')
        self.unchanged()

    def test_restart_preserves_cli_and_never_uses_an_update_supplied_command(self):
        args=SimpleNamespace(cli='/path with spaces/bin/tool',browser=False,no_browser=False)
        with patch('controller.subprocess.Popen') as start:
            controller.restart_after_update('installed',args)
            self.assertEqual(start.call_args.args[0],[controller.sys.executable,str(controller.ROOT/'controller.py'),
                                                      '--update-result','installed','--cli',args.cli])
            self.assertTrue(start.call_args.kwargs['start_new_session'])

    def test_loopback_endpoint_requires_token_origin_and_selection(self):
        server=controller.Server(('127.0.0.1',0),controller.Handler)
        server.token='test';server.controller=self.c;server.updates=self.manager
        thread=threading.Thread(target=server.serve_forever)
        thread.start()
        def post(data,token='test',origin=None):
            client=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=4)
            try:
                client.request('POST','/api/updates',json.dumps(data),{'Content-Type':'application/json',
                    'X-Controller-Token':token,'Origin':origin or f'http://127.0.0.1:{server.server_port}'})
                response=client.getresponse()
                return response.status,json.loads(response.read())
            finally:
                client.close()
        try:
            check={'operation':'check'}
            self.assertEqual(post(check,token='other')[0],403)
            self.assertEqual(post(check,origin='https://example.com')[0],403)
            self.check.assert_not_called()
            self.assertEqual(post(check),(200,self.offer))
            self.assertEqual(post(dict(operation='download',**self.selected))[0],200)
            self.assertEqual(post(dict(operation='install',**self.selected))[0],400)
            self.assertEqual(post(dict(operation='install',confirmed=True,**self.selected))[0],200)
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
            self.assertTrue(server.updates.pending)
            self.unchanged()
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
