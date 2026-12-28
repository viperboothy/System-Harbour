"""Offline beta.39 updater tests. Only copied application files and isolated demo launches."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import app_updates
import github_releases
import gpu_cooling
import maintenance
from test_github_releases import release


SOURCE = Path(__file__).parent
PREVIOUS = '1.9.0-beta.38'


class UpdateWorkflowTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.app, self.config = root / 'app', root / 'settings'
        self.app.mkdir()
        self.config.mkdir()
        self.controller = SimpleNamespace(config=self.config, demo=False, startup_done=True,
                                          external_startup_done=True, pending_actions=0,
                                          radiator_boost=SimpleNamespace(active=False, recovery_ok=None))
        self.server = SimpleNamespace(controller=self.controller, monitor=SimpleNamespace(thread=None),
                                      profiles=SimpleNamespace(thread=None))
        self.manager = app_updates.Updates()
        stack.enter_context(patch('app_updates.installed_paths', return_value=(self.app, self.config)))
        self.revoked = stack.enter_context(patch('maintenance.require_revoked_gpu'))
        self.system = stack.enter_context(patch.object(gpu_cooling, 'systemwide_state', return_value='inactive'))
        stack.enter_context(patch.object(gpu_cooling, '_SESSION', None))
        self.network = stack.enter_context(patch('github_releases._read', side_effect=AssertionError('Network call')))

    def request(self, operation, **fields):
        self.assertTrue(self.manager.enter())
        try:
            return self.manager.handle(self.server, dict(operation=operation, **fields))
        finally:
            self.manager.leave()

    def write_version(self, version):
        for name in maintenance.FILES + maintenance.EXTRAS:
            data = (SOURCE / name).read_bytes()
            if name in ('cooler_adapters.py', 'reliability.py', 'interface.html'):
                data = data.replace(app_updates.VERSION.encode(), version.encode())
            (self.app / name).write_bytes(data)

    def make_snapshot(self, version=PREVIOUS):
        self.write_version(version)
        result = maintenance.snapshot(self.app, self.config)
        self.write_version(app_updates.VERSION)
        return result

    def rollback(self, snapshot, confirmed=True, version=PREVIOUS):
        return self.request('rollback', name=snapshot.name, version=version, confirmed=confirmed)

    def test_manual_by_default_bad_data_never_enables_automatic_checks(self):
        defaults = {'automatic': False, 'channel': 'beta'}
        self.assertEqual(self.request('preferences'), defaults)
        for data in ('{', '{"automatic":"yes","channel":"beta"}', '{"automatic":true,"channel":"unknown"}'):
            (self.config / 'updates.json').write_text(data)
            self.assertEqual(self.request('preferences'), defaults)
            self.assertTrue(self.request('auto_check')['skipped'])
        with self.assertRaises(ValueError):
            self.request('save_preferences', channel='stable', automatic=1)
        with self.assertRaises(ValueError):
            self.request('save_preferences', channel='unstable', automatic=True)
        self.network.assert_not_called()

    def test_automatic_check_runs_once_never_downloads_and_respects_channel(self):
        config = dict(channel='stable', automatic=True)
        self.assertEqual(self.request('save_preferences', **config), config)
        self.manager = app_updates.Updates()
        self.assertEqual(self.request('preferences'), config)
        rows = [release('14.0.0-beta.1'), release('13.0.0-rc.1'), release('10.0.0'),
                dict(release('12.0.0'), prerelease=True), dict(release('11.0.0-beta.1'), prerelease=False)]
        self.network.side_effect = None
        self.network.return_value = json.dumps(rows).encode()
        offer = self.request('auto_check')
        self.assertEqual(offer['version'], '10.0.0')
        self.assertTrue(self.request('auto_check')['skipped'])
        self.network.assert_called_once_with(github_releases._RELEASES, github_releases._METADATA_LIMIT)
        self.assertIsNone(self.manager.payload)
        self.request('save_preferences', channel='beta', automatic=False)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.request('download', version=offer['version'], sha256=offer['sha256'])
        self.assertEqual(self.request('check')['version'], '14.0.0-beta.1')
        self.assertTrue(self.request('auto_check')['skipped'])

    def test_stable_never_offers_prerelease_older_release_or_draft(self):
        self.network.side_effect = None
        self.network.return_value = json.dumps([release('14.0.0-beta.1'), release('0.9.0'),
                                                release('13.1.0', draft=True)]).encode()
        self.assertFalse(github_releases.check_release('1.9.0-beta.39', 'stable')['available'])
        with self.assertRaises(ValueError):
            github_releases.check_release('1.9.0-beta.39', 'other')

    def test_rollback_requires_listed_snapshot_real_confirmation_and_idle(self):
        previous = self.make_snapshot()
        with self.assertRaises(ValueError):
            self.rollback(previous)
        row, = self.request('snapshots')['snapshots']
        self.assertEqual(row['name'], previous.name)
        self.assertTrue(row['compatible'])
        self.assertEqual(row['version'], PREVIOUS)
        self.assertGreater(row['created'], 0)
        with self.assertRaises(ValueError):
            self.rollback(previous, confirmed=1)
        with self.assertRaises(ValueError):
            self.rollback(previous, version='1.8.0')
        with self.assertRaises(ValueError):
            self.request('rollback', name='../'+previous.name, version=PREVIOUS, confirmed=True)
        self.revoked.side_effect = ValueError('Revoke permanent GPU authorisation first.')
        with self.assertRaisesRegex(ValueError, 'Revoke'):
            self.rollback(previous)
        self.revoked.side_effect = None
        self.system.return_value = 'active'
        with self.assertRaises(ValueError):
            self.rollback(previous)
        self.assertFalse(self.manager.pending)

    def test_corrupt_future_and_incompatible_snapshots_unselectable(self):
        damaged = self.make_snapshot()
        (damaged / 'controller.py').write_text('raise SystemExit')
        future = self.make_snapshot('12.0.0')
        obsolete = self.make_snapshot('1.9.0-beta.37')
        manifest = obsolete / 'manifest.json'
        saved = json.loads(manifest.read_text())
        del saved['app_updates.py']
        manifest.write_text(json.dumps(saved))
        (obsolete / 'app_updates.py').unlink()
        linked = damaged.parent / 'snapshot-20260101-145300-1000'
        linked.symlink_to(self.app)
        rows = self.request('snapshots')['snapshots']
        self.assertEqual(len(rows), 4)
        self.assertEqual(next(row for row in rows if row['name']==obsolete.name)['version'],'1.9.0-beta.37')
        for row in rows:
            self.assertFalse(row['compatible'])
            self.assertTrue(row['warning'])
        for path in (damaged, future, obsolete, linked):
            with self.assertRaises(ValueError):
                self.rollback(path)
        self.assertFalse(self.manager.pending)

    def test_changed_after_selection_and_after_confirmation_is_rejected(self):
        previous = self.make_snapshot()
        self.request('snapshots')
        altered, manifest = previous / 'README.md', previous / 'manifest.json'
        altered.write_text('different snapshot')
        manifest.write_text(json.dumps({**json.loads(manifest.read_text()),
                                        'README.md': hashlib.sha256(altered.read_bytes()).hexdigest()}))
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.rollback(previous)
        self.request('snapshots')
        self.assertTrue(self.rollback(previous)['restarting'])
        altered.write_text('changed again')
        self.assertEqual(self.manager.finish(self.server, verify_launch=True), 'unchanged')
        self.assertIn(app_updates.VERSION, (self.app / 'cooler_adapters.py').read_text())

    def test_previous_beta_rollback_runs_demo_probe_retains_profile_and_saves_current(self):
        previous = self.make_snapshot()
        profile = self.config / 'game-profiles.json'
        from game_profiles import default_profile
        original=json.dumps(dict(profiles={'Default':default_profile()},games={},enabled=False)).encode()
        profile.write_bytes(original)
        self.request('snapshots')
        self.assertTrue(self.rollback(previous)['restarting'])
        self.assertEqual(self.manager.finish(self.server, verify_launch=True), 'installed')
        self.assertEqual(profile.read_bytes(), original)
        self.assertIn(PREVIOUS, (self.app / 'cooler_adapters.py').read_text())
        recovery, = (p for p in previous.parent.iterdir() if p != previous)
        maintenance.validate(recovery)
        self.assertIn(app_updates.VERSION, (recovery / 'cooler_adapters.py').read_text())
        self.network.assert_not_called()

    def test_rollback_refused_if_profiles_become_incompatible(self):
        from game_profiles import default_profile
        snapshot=self.make_snapshot()
        self.request('snapshots')
        profile=self.config/'game-profiles.json'
        settings=default_profile()
        settings['individualLighting']={'sdk:ram1':{'policy':'leave'}}
        profile.write_text(json.dumps(dict(profiles={'Default':settings},games={},enabled=False)))
        with self.assertRaisesRegex(ValueError,'individual lighting'):
            self.rollback(snapshot)
        self.assertFalse(self.request('snapshots')['snapshots'][0]['compatible'])
        profile.write_text('{')
        self.assertIn('unreadable',self.request('snapshots')['snapshots'][0]['warning'])

    def test_early_backend_failure_restores_original_files(self):
        self.write_version(PREVIOUS)
        (self.app / 'controller.py').write_text('raise SystemExit(1)')
        previous = maintenance.snapshot(self.app, self.config)
        self.write_version(app_updates.VERSION)
        before = {p.name: maintenance.digest(p) for p in self.app.iterdir()}
        self.request('snapshots')
        self.rollback(previous)
        self.assertEqual(self.manager.finish(self.server, verify_launch=True), 'unchanged')
        self.assertEqual(before, {p.name: maintenance.digest(p) for p in self.app.iterdir()})
