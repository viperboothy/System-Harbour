"""The rollback writer format is independent of public version ordering."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import app_updates
import github_releases
import maintenance
from game_profiles import default_profile
from test_github_releases import release

BETAS = {n: f'1.9.0-beta.{n}' for n in range(38, 48)}
MODERN = ('1.9.0-rc.1', '1.9.0', '2.0.0-beta.1', '2.0.0-beta.2', '2.0.0-beta.10', '2.0.0-rc.2', '2.0.0')


class CommandLineRecovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg=Path(tmp.name)
        self.dest=self.cfg/'app'
        self.dest.mkdir()
        for name in maintenance.FILES+maintenance.EXTRAS:
            shutil.copyfile(Path(__file__).with_name(name),self.dest/name)
        self.pointer=self.dest/maintenance.INTERRUPTED
        self.old=maintenance.snapshot(self.dest,self.cfg)
        self.prefs=self.cfg/'controls.json'
        self.prefs.write_bytes(b'{"setupCompleted":true}')
        (self.dest/'README.md').write_bytes(b'current notes')
        (self.dest/'desktop_preferences.py').write_bytes(b'pass  # local fixture')

    def test_abrupt_stop_leaves_recovery_pointer_for_guarded_and_legacy_installations(self):
        program="""
from pathlib import Path
import os,sys,maintenance as m
dest=Path(sys.argv[1])
copy=m.atomic_copy
def interrupt(src,target):
    copy(src,target)
    os._exit(37)
m.atomic_copy=interrupt
m.rollback(dest,dest.parent,sys.argv[2])
"""
        for legacy in (False,True):
            if legacy:
                (self.dest/'controller.py').write_bytes(b'pass  # legacy launcher without the guard')
                (self.dest/maintenance.LEGACY_BENCHMARK).write_bytes(b'pass')
            before={p.name:p.read_bytes() for p in self.dest.iterdir()}
            result=subprocess.run([sys.executable,'-EsB','-c',program,str(self.dest),self.old.name],
                         cwd=Path(__file__).parent,env=dict(HOME=str(self.cfg),PATH=os.defpath),timeout=10)
            self.assertEqual(result.returncode,37)
            self.assertTrue(self.pointer.is_file())
            if legacy:self.assertFalse((self.dest/'controller.py').exists())
            with self.assertRaisesRegex(ValueError,'interrupted'):
                maintenance.rollback(self.dest,self.cfg,self.old.name)
            maintenance.recover_update(self.dest,self.cfg)
            self.assertEqual({p.name:p.read_bytes() for p in self.dest.iterdir()},before)
            self.assertEqual(self.prefs.read_bytes(),b'{"setupCompleted":true}')

    def test_interrupted_recovery_retains_new_tool_and_marker_for_retry(self):
        current_tool=(self.dest/'maintenance.py').read_bytes()
        (self.dest/'maintenance.py').write_bytes(b'pass  # earlier maintenance without recover')
        previous=maintenance.snapshot(self.dest,self.cfg)
        expected={p.name:p.read_bytes() for p in self.dest.iterdir()}
        (self.dest/'maintenance.py').write_bytes(current_tool)
        (self.dest/'README.md').write_bytes(b'partial install')
        maintenance._mark_rollback(self.dest,previous)
        copy=maintenance.atomic_copy
        def fail(src,dst):
            if dst.name=='permanent-gpu-auth.sh':raise OSError('disk full')
            copy(src,dst)
        with patch.object(maintenance,'atomic_copy',side_effect=fail),self.assertRaisesRegex(OSError,'disk full'):
            maintenance.recover_update(self.dest,self.cfg)
        self.assertEqual(self.pointer.read_text().strip(),previous.name)
        self.assertEqual((self.dest/'maintenance.py').read_bytes(),current_tool)
        maintenance.recover_update(self.dest,self.cfg)
        self.assertEqual({p.name:p.read_bytes() for p in self.dest.iterdir()},expected)
        self.assertEqual(self.prefs.read_bytes(),b'{"setupCompleted":true}')

    def test_late_copy_failure_and_mismatched_copy_restore_exact_runtime(self):
        before={p.name:p.read_bytes() for p in self.dest.iterdir()}
        copy=maintenance.atomic_copy
        for wrong in (False,True):
            def fail(src,dst):
                copy(src,dst)
                if src.parent==self.old and dst.name=='README.md':
                    if wrong:dst.write_bytes(b'changed while copying')
                    else:raise OSError('interrupted')
            with patch.object(maintenance,'atomic_copy',side_effect=fail),self.assertRaises((ValueError,OSError)):
                maintenance.rollback(self.dest,self.cfg,self.old.name)
            self.assertEqual({p.name:p.read_bytes() for p in self.dest.iterdir()},before)

    def test_bad_manifest_duplicate_checksum_and_pending_marker_refused(self):
        file=self.old/'manifest.json'
        before=file.read_text()
        file.write_text('{"controller.py":"'+('a'*64)+'",'+before[1:])
        with self.assertRaises(ValueError):maintenance.rollback(self.dest,self.cfg,self.old.name)
        self.assertFalse(self.pointer.exists())
        file.write_text(before)
        self.pointer.symlink_to(self.cfg/'missing')
        with self.assertRaises(ValueError):maintenance.rollback(self.dest,self.cfg,self.old.name)
        self.assertTrue(self.pointer.is_symlink())


class WriterFormats(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.config = Path(home.name)
        self.app = self.config / 'app'
        self.pointer = self.app / 'liquidctl-envs/current'
        self.pointer.parent.mkdir(parents=True)
        patcher = patch.object(maintenance, 'paths', return_value=(self.app, self.config, None, None))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.profile = dict(default_profile(), brightness=0, off=True)
        self.store = dict(profiles={'Default': self.profile}, games={}, desktop='Default', enabled=False)

    def put(self, file, data):
        path = self.config / (file + '.json')
        path.write_text(json.dumps(data))
        return path

    def check(self, version):
        maintenance.check_profile_compatibility(self.config, version)

    def test_supported_writer_preserves_independent_choices(self):
        self.profile.update(individualLighting={'sdk:ram1': {'policy': 'custom', 'mode': 'Off',
                                                           'color': 'ffff00', 'brightness': 0}},
                            brightnessEnabled=False)
        self.store.update(foreground_only=True, auto_static=True, auto_brightness=True)
        self.put('startup-profile', dict(enabled=True, name='Default', desktop=True))
        self.put('storage-limit', 0)
        self.put('pending-restore', dict(schema=1, profiles=self.store, controls={}, demo=False))
        self.put('game-profiles', self.store)
        before = {p: p.read_bytes() for p in self.config.glob('*.json')}
        for managed in (False, True):
            if managed:
                self.pointer.write_text('build-example1')
            for version in (*MODERN, *(BETAS[n] for n in range(44 if managed else 42, 48))):
                with self.subTest(version=version, managed=managed):
                    self.check(version)
                    self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_driver_boundary_including_broken_pointer(self):
        self.pointer.symlink_to(self.app / 'missing')
        for n in range(38, 44):
            with self.subTest(n=n), self.assertRaisesRegex(ValueError, 'managed liquidctl'):
                self.check(BETAS[n])
        self.assertTrue(self.pointer.is_symlink())

    def test_each_earlier_writer_boundary(self):
        self.profile['brightnessEnabled'] = False
        for first, change, reason in (
            (39, lambda: None, 'Kraken'),
            (40, lambda: self.profile.update(individualLighting={'sdk:ram1': {'policy': 'leave'}}), 'individual'),
            (41, lambda: self.store.update(foreground_only=True), 'foreground'),
            (42, lambda: self.put('storage-limit', 10), 'storage history limit'),
            (44, lambda: self.pointer.write_text('build-example1'), 'managed liquidctl'),
        ):
            with self.subTest(first=first):
                change()
                self.put('game-profiles', self.store)
                with self.assertRaisesRegex(ValueError, reason):
                    self.check(BETAS[first-1])
                self.check(BETAS[first])

    def test_missing_legacy_version_is_never_promoted(self):
        self.put('storage-limit', 0)
        with self.assertRaisesRegex(ValueError, 'storage history limit'):
            self.check(None)

    def test_unrecognised_versions_cannot_declare_compatibility(self):
        for version in ('', False, 9, [], 'v2.0.0', '2.0.0-alpha.1', '2.0.0-rc.0',
                        '2.0.0-beta.01', '2.0.0-beta.1234567890', '1.9.0-beta.044',
                        '1.9.0-rc.01', '1.9.0-beta.99', '1.9.1', '2.0.1', '2.1.0', '9.0.0', '2.0.0\n'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                self.check(version)

    def test_unknown_profile_or_pending_format_refused(self):
        for name, data in [('game-profiles', dict(self.store, schema=99)),
                           ('pending-restore', dict(schema=99, profiles=self.store))]:
            path = self.put(name, data)
            for version in (*MODERN, BETAS[44], BETAS[38]):
                with self.subTest(version=version, name=name), self.assertRaises(ValueError):
                    self.check(version)
            path.unlink()

    def test_staged_restores_must_be_valid_for_the_live_configuration(self):
        backup=dict(schema=1,profiles=self.store,demo=False,controls={})
        for bad in (dict(backup,demo=True),dict(backup,demo=0),dict(backup,controls=[]),
                    dict(backup,controls={'unknownOption':True}),dict(backup,approval=True),
                    dict(backup,workspace={'schema':99}),dict(schema=1,profiles=self.store),
                    dict(profiles=self.store,future=True)):
            pending=self.put('pending-restore',bad)
            original=pending.read_bytes()
            for version in (BETAS[38],BETAS[44],'2.0.0-beta.1','2.0.0'):
                with self.subTest(version=version,keys=list(bad)),self.assertRaises(ValueError):
                    self.check(version)
                self.assertEqual(pending.read_bytes(),original)
        self.put('pending-restore',backup)
        for version in (BETAS[38],BETAS[44],'2.0.0-rc.1'):
            self.check(version)

    def test_older_launcher_cannot_bypass_first_run_pause(self):
        pending=self.config/'setup-pending'
        pending.write_bytes(b'1\n')
        launch=self.put('startup',dict(initialize=False,openrgb=False))
        for prefs in ({},{'setupCompleted':1},{'setupCompleted':False}):
            self.put('controls',prefs)
            self.check('2.0.0-beta.1')
            with self.assertRaisesRegex(ValueError,'setup'):self.check(BETAS[44])
        self.put('controls',dict(setupCompleted=True))
        self.check(BETAS[44])
        self.assertEqual(pending.read_bytes(),b'1\n')
        launch.unlink()
        with self.assertRaisesRegex(ValueError,'setup'):self.check(BETAS[44])
        pending.write_bytes(b'malformed')
        with self.assertRaisesRegex(ValueError,'setup'):self.check(BETAS[44])

    def test_earlier_writers_cannot_hide_a_pending_recovery_reminder(self):
        warning=dict(acknowledged=False,operation='static_hold',revision='b'*32,time=450)
        file=self.put('gpu-recovery-'+'a'*64,warning)
        for target in (None,BETAS[38],BETAS[39]):
            with self.subTest(target=target),self.assertRaisesRegex(ValueError,'GPU recovery'):
                self.check(target)
        for target in (BETAS[40],BETAS[44],'2.0.0-rc.1'):
            self.check(target)
        file.write_text(json.dumps(dict(warning,acknowledged=True)))
        self.check(BETAS[39])
        file.write_text(json.dumps(warning)[:-1]+',"acknowledged":true}')
        for target in (BETAS[38],BETAS[44]):
            with self.subTest(target=target),self.assertRaisesRegex(ValueError,'GPU recovery'):
                self.check(target)

    def test_legacy_writer_cannot_misread_the_desktop_flag_as_a_named_target(self):
        self.put('startup-profile',dict(enabled=True,desktop=1,name='Default'))
        for version in (BETAS[38],BETAS[40],BETAS[44],'1.9.0'):
            with self.subTest(version=version),self.assertRaisesRegex(ValueError,'valid startup profile'):
                self.check(version)

    def test_malformed_startup_file_cannot_reenable_legacy_defaults(self):
        for raw in [b'{',b'{"openrgb":1}',b'{"initialize":true,"initialize":false}',
                    b'{"initialize":false,"future":true}']:
            path=self.config/'startup.json'
            path.write_bytes(raw)
            with self.subTest(raw=raw),self.assertRaisesRegex(ValueError,'startup'):
                self.check('1.9.0')
            self.assertEqual(path.read_bytes(),raw)
            self.check('2.0.0')

    def test_alpha_is_never_a_public_release(self):
        for channel in ('stable', 'beta'):
            with patch.object(github_releases, '_read', return_value=json.dumps([release('2.0.0-alpha.9')])):
                self.assertFalse(github_releases.check_release(BETAS[44], channel)['available'])

    def test_2_snapshot_is_eligible_then_checked_again_before_restart(self):
        from test_updater39 import UpdateWorkflowTests
        fixture = UpdateWorkflowTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        version = '2.0.0-beta.3'
        snapshot = fixture.make_snapshot(version)
        with patch.object(app_updates, 'VERSION', '2.0.0-rc.1'):
            self.pointer.write_text('build-example1')
            (fixture.config / 'storage-limit.json').write_text('0')
            row, = fixture.request('snapshots')['snapshots']
            self.assertTrue(row['compatible'], row['warning'])
            self.assertTrue(fixture.rollback(snapshot, version=version)['restarting'])
            (fixture.config / 'game-profiles.json').write_text('{"schema":99}')
            self.assertEqual(fixture.manager.finish(fixture.server), 'unchanged')
