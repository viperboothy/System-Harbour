"""First run, driver staging and removal. No real desktop, service or driver commands."""
import fcntl
import io
import json
import subprocess
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch

import app_updates
import desktop_preferences as desktop
import game_profiles
import maintenance
import portable
import reliability
import rgb_install as setup
import test_dependencies44 as drivers


class PrivateHome(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        change=patch.dict(os.environ,dict(HOME=tmp.name,XDG_CONFIG_HOME=str(self.home/'.config'),
                                         XDG_DATA_HOME=str(self.home/'.local/share')))
        change.start();self.addCleanup(change.stop)
        self.base,self.cfg,self.bin,self.apps=maintenance.paths()
        self.cfg.mkdir(parents=True)
        self.pool=self.base/'liquidctl-envs'


class FirstRun(PrivateHome):
    def load(self):
        ws=reliability.WorkspaceSettings(self.cfg,False)
        controller=SimpleNamespace(startup_path=self.cfg/'startup.json',control_preferences={},
            startup_options=dict(initialize=True,openrgb=True,lcd_repair=False),setup_pending=False)
        if controller.startup_path.exists():
            controller.startup_options.update(json.loads(controller.startup_path.read_text()))
        if (self.cfg/'controls.json').exists():
            controller.control_preferences.update(json.loads((self.cfg/'controls.json').read_text()))
        controller.save_startup=lambda options:portable.PortableController.save_startup(controller,options)
        controller.scan=Mock(side_effect=AssertionError('No unsolicited scan.'))
        ws.prepare_first_run(controller)
        return ws,controller

    def test_no_device_start_before_consent_including_relaunch(self):
        first,c=self.load()
        self.assertTrue(first.fresh and c.setup_pending)
        self.assertTrue(c.startup_done and c.external_startup_done)
        self.assertFalse(c.startup_options['initialize'] or c.startup_options['openrgb'])
        self.assertIn('paused',portable.PortableController.startup(c)[0]['output'])
        c.scan.assert_not_called()
        (self.cfg/'controls.json').write_text('{"setupCompleted":false}')
        second,c=self.load()
        self.assertFalse(second.fresh)
        self.assertTrue(c.setup_pending)
        (self.cfg/'controls.json').write_text('{"setupCompleted":true}')
        _,c=self.load()
        self.assertFalse(c.setup_pending)
        self.assertFalse((self.cfg/'setup-pending').exists())
        self.assertFalse(c.startup_options['initialize'])

    def test_existing_user_and_demo_never_overwrite_startup(self):
        path=self.cfg/'startup.json'
        original=b'{"initialize":true,"openrgb":false,"lcd_repair":true}'
        path.write_bytes(original)
        _,c=self.load()
        self.assertFalse(c.setup_pending)
        self.assertTrue(c.startup_options['lcd_repair'])
        demo=reliability.WorkspaceSettings(self.cfg,True)
        demo.prepare_first_run(c)
        self.assertFalse((self.cfg/'setup-pending').exists())
        self.assertEqual(path.read_bytes(),original)

    def test_unfinished_setup_never_runs_an_imported_profile_or_startup_target(self):
        c=portable.PortableController(config=self.cfg,demo=True)
        c.setup_pending=c.startup_done=c.external_startup_done=True
        profiles=game_profiles.GameProfiles(c)
        profiles.save({**profiles.data,'enabled':True})
        server=SimpleNamespace(controller=c,profiles=profiles)
        reliability.save_startup(self.cfg,True,dict(enabled=True,name='Default'),profiles.data['profiles'])
        with patch.object(c,'action',side_effect=AssertionError('Unexpected hardware change.')):
            profiles.tick(set());profiles.tick(set())
            self.assertIsNone(profiles.candidate)
            self.assertFalse(reliability.startup_lighting(server)['selected'])
            with self.assertRaisesRegex(ValueError,'setup'):
                profiles.apply('Default',automatic=True)
            with patch('managed_rgb.ManagedRGB.atomic_json',side_effect=OSError('storage failed')):
                with self.assertRaises(OSError):c.save_control_preferences(dict(setupCompleted=True))
            self.assertTrue(c.setup_pending)
            c.save_control_preferences(dict(setupCompleted=True))
            self.assertFalse(c.setup_pending)
            self.assertIsNone(profiles.active)
            self.assertTrue(c.startup_done and c.external_startup_done)

    def test_bad_startup_fails_closed_and_recovery_copy_keeps_bytes(self):
        _,c=self.load()
        c.startup_path.write_text('{"initialize":1}')
        ws,c=self.load()
        self.assertTrue(ws.warning)
        with self.assertRaises(ValueError):ws.rescue()
        c.startup_path.write_text('{"initialize":false}')
        ws,c=self.load()
        ws.rescue()
        copy=next((self.cfg/'backups').glob('settings-before-*/startup.json'))
        self.assertEqual(copy.read_bytes(),c.startup_path.read_bytes())
        self.assertEqual(copy.stat().st_mode&0o777,0o600)

    def test_request_allowlist_and_demo_no_process(self):
        c=portable.PortableController(config=self.cfg,demo=True)
        ws=reliability.WorkspaceSettings(self.cfg,True)
        server=SimpleNamespace(controller=c,workspace=ws,driver_preparation=setup.DriverPreparation(),
                               profiles=game_profiles.GameProfiles(c))
        with patch('subprocess.Popen') as spawn:
            self.assertFalse(reliability.setup_request(server,dict(operation='setup_state'))['can_remove'])
            for op in ('select_driver','prepare_driver','removal_review'):
                with self.assertRaises(ValueError):
                    reliability.setup_request(server,dict(operation=op,confirmed=True,factory_verified=True))
            self.assertTrue(reliability.setup_request(server,dict(operation='setup_backup',confirmed=True))['saved'])
            c.demo=False
            for options in [dict(operation='prepare_driver'),dict(operation='prepare_driver',confirmed=True,factory_verified=1),
                            dict(operation='removal_review',confirmed=True,factory_verified=True,path='any')]:
                with self.assertRaises(ValueError):reliability.setup_request(server,options)
            spawn.assert_not_called()


class LaunchChoices(PrivateHome):
    def setUp(self):
        super().setUp()
        launcher=self.home/'launcher'
        launcher.touch()
        launcher.chmod(0o700)
        self.prefs=desktop.DesktopPreferences(self.cfg,launcher=launcher)
        self.enabled=dict(login=True,tray=True,start_hidden=False)
        self.ws=reliability.WorkspaceSettings(self.cfg,False)
        self.controller=SimpleNamespace(config=self.cfg,demo=False,dashboard_lock=threading.RLock(),
            startup_options=dict(initialize=False,openrgb=False,lcd_repair=False),startup_blocked='')
        self.server=SimpleNamespace(controller=self.controller,workspace=self.ws,desktop=self.prefs,
            driver_preparation=setup.DriverPreparation(),profiles=SimpleNamespace(lock=threading.RLock()))

    def backup(self,**reviewed):
        return reliability.setup_request(self.server,dict(operation='setup_backup',confirmed=True,reviewed=reviewed))

    def test_failed_write_does_not_enable_or_remove_login(self):
        with patch.object(desktop,'atomic_text',side_effect=OSError('full')),self.assertRaises(OSError):
            self.prefs.save(self.enabled)
        self.assertFalse(self.prefs.entry.exists())
        self.prefs.save(self.enabled)
        initial=self.prefs.entry.read_bytes()
        with patch.object(desktop,'atomic_text',side_effect=OSError('full')),self.assertRaises(OSError):
            self.prefs.save(desktop.DEFAULTS)
        self.assertEqual(self.prefs.entry.read_bytes(),initial)
        self.assertEqual(self.prefs.state(),self.enabled)

    def test_login_failure_restores_original_preferences(self):
        previous=' { "tray": true, "start_hidden": true }\n'
        self.prefs.path.write_text(previous)
        write=desktop.atomic_text
        def fail_login(path,text):
            if path==self.prefs.entry:raise OSError('unavailable')
            write(path,text)
        with patch.object(desktop,'atomic_text',side_effect=fail_login),self.assertRaises(OSError):
            self.prefs.save(self.enabled)
        self.assertEqual(self.prefs.path.read_text(),previous)
        self.assertFalse(self.prefs.entry.exists())

    def test_capture_only_managed_login_and_preserve_custom_fields(self):
        self.prefs.save(self.enabled)
        content=self.prefs.entry.read_bytes()+b'X-Local-Field=custom\n'
        self.prefs.entry.write_bytes(content)
        self.prefs.save(dict(self.enabled,start_hidden=True))
        self.assertEqual(self.prefs.entry.read_bytes(),content)
        self.assertTrue(self.backup(desktop=self.prefs.state())['saved'])
        folder,=(self.cfg/'backups').glob('settings-before-*')
        self.assertEqual((folder/'setup-pending').read_bytes(),b'1\n')
        self.assertEqual((folder/'login-entry.txt').read_bytes(),content)
        self.assertEqual((folder/'login-entry.txt').stat().st_mode&0o777,0o600)
        self.prefs.entry.write_text('foreign')
        self.backup()
        self.assertEqual(len(list((self.cfg/'backups').glob('settings-before-*/login-entry.txt'))),1)
        self.assertEqual(self.prefs.entry.read_text(),'foreign')

    def test_stale_wizard_cannot_replace_new_launch_choices(self):
        for data in [dict(desktop=self.enabled),dict(startup=dict(initialize=True,openrgb=False)),
                dict(updates=dict(automatic=True,channel='stable')),dict(unreviewed=True)]:
            with self.subTest(data=data),self.assertRaises(ValueError):self.backup(**data)
        self.assertFalse(self.prefs.entry.exists())
        self.assertFalse(self.prefs.path.exists())
        self.assertTrue(self.backup(desktop=self.prefs.state(),startup=dict(initialize=False,openrgb=False),
                                   updates=app_updates.preferences(self.controller))['saved'])

    def test_redirected_or_nonregular_settings_cannot_be_used(self):
        other=self.home/'other'
        other.write_text('{"tray":true}')
        self.prefs.path.symlink_to(other)
        self.assertFalse(self.prefs.state()['tray'])
        with self.assertRaises(ValueError):self.prefs.save(self.enabled)
        self.prefs.path.unlink()
        os.mkfifo(self.prefs.path)
        self.assertFalse(self.prefs.state()['tray'])
        with self.assertRaises(ValueError):self.prefs.save(self.enabled)
        self.assertFalse(self.prefs.entry.exists())
        self.assertEqual(other.read_text(),'{"tray":true}')


class Driver(PrivateHome):
    def setUp(self):
        super().setUp()
        unprivileged=patch('os.geteuid',return_value=1000)
        unprivileged.start();self.addCleanup(unprivileged.stop)

    def prepare(self,stage=False):
        def build(folder,source,progress=None):
            drivers.SetupTests.build(folder,source)
        with patch.object(setup,'_build_dependencies',side_effect=build):
            setup.setup_liquidctl(self.base,stage=stage)
        return setup.managed_liquidctl(self.base,'prepared' if stage else 'current')

    def test_staging_switch_rollback_and_legacy_paths_preserve_installations(self):
        first=self.prepare()
        selection=setup.selection_info(self.base,first)
        second=self.prepare(True)
        self.assertTrue(second.is_file() and first.is_file())
        self.assertEqual(first,setup.managed_liquidctl(self.base))
        with self.assertRaisesRegex(ValueError,'changed'):
            setup.select_driver(self.base,'prepared',selection['selection'])
        def choose(option):
            setup.select_driver(self.base,option,setup.selection_info(self.base)['selection'])
            return setup.managed_liquidctl(self.base)
        self.assertEqual(choose('prepared'),second)
        self.assertEqual(choose('last-managed'),first)
        self.assertIsNone(choose('legacy'))
        self.assertEqual(choose('last-managed'),first)
        self.assertTrue(first.exists() and second.exists())

    def test_symlink_wrong_driver_and_root_never_applied(self):
        first=self.prepare()
        (self.pool/'prepared').symlink_to(self.pool/'current')
        for choice in ('legacy','prepared','current','/tmp/input','last-managed'):
            with self.assertRaises(ValueError):setup.select_driver(self.base,choice,setup.selection_info(self.base)['selection'])
        (self.pool/'prepared').unlink()
        with patch('os.geteuid',return_value=0),self.assertRaises(ValueError):
            setup.select_driver(self.base,'legacy',setup.selection_info(self.base)['selection'])
        self.assertEqual(first,setup.managed_liquidctl(self.base))

    def test_direct_setup_retains_previous_and_failed_selection_restores_both_markers(self):
        previous=self.prepare()
        current=self.prepare()
        ready=self.prepare(True)
        self.assertEqual(setup.managed_liquidctl(self.base,'last-managed'),previous)
        selection=setup.selection_info(self.base)
        replace=os.replace
        def failed_current(source,dest):
            if Path(dest)==self.pool/'current':raise OSError('write failed')
            return replace(source,dest)
        for choice in ('last-managed','prepared'):
            with patch.object(setup.os,'replace',side_effect=failed_current),self.assertRaises(OSError):
                setup.select_driver(self.base,choice,selection['selection'])
            self.assertEqual(setup.selection_info(self.base),selection)
            self.assertEqual(setup.managed_liquidctl(self.base),current)
            self.assertEqual(setup.managed_liquidctl(self.base,'last-managed'),previous)
            self.assertEqual(setup.managed_liquidctl(self.base,'prepared'),ready)
            self.assertFalse(list(self.pool.glob('.choice-*')))

    def test_incomplete_build_or_unreadable_pointer_never_replaces_driver(self):
        current=self.prepare()
        for stage in (False,True):
            with patch.object(setup,'_build_dependencies'),self.assertRaisesRegex(ValueError,'incomplete'):
                setup.setup_liquidctl(self.base,stage=stage)
            self.assertEqual(setup.managed_liquidctl(self.base),current)
        (self.pool/'last-managed').write_text('unknown environment')
        for kw in ({'stage':True},{'previous':True},{}):
            with patch.object(setup,'_build_dependencies') as create,self.assertRaisesRegex(ValueError,'marker'):
                setup.setup_liquidctl(self.base,**kw)
            create.assert_not_called()
            self.assertEqual(setup.managed_liquidctl(self.base),current)
        self.assertEqual((self.pool/'last-managed').read_text(),'unknown environment')

    def test_cancel_at_commit_and_offline_keep_active_and_prepared(self):
        first=self.prepare()
        second=self.prepare(True)
        def build(folder,source,progress):
            drivers.SetupTests.build(folder,source)
        def cancel(phase):
            if phase=='ready':raise InterruptedError()
        for failure in [build,OSError('offline')]:
            with patch.object(setup,'_build_dependencies',side_effect=failure),self.assertRaises(OSError):
                setup.setup_liquidctl(self.base,stage=True,progress=cancel)
            self.assertEqual(first,setup.managed_liquidctl(self.base))
            self.assertEqual(second,setup.managed_liquidctl(self.base,'prepared'))
            self.assertEqual(len(list(self.pool.glob('build-*'))),2)

    def test_bounded_worker_protocol_and_interlock(self):
        job=setup.DriverPreparation()
        progress=threading.Event()
        release=threading.Event()
        def stream():
            yield b'private output never reaches the UI\n'
            yield b'HARBOUR_SETUP download\n'
            progress.set();release.wait(3)
        fake=Mock()
        fake.stdin=io.BytesIO()
        fake.stdout=Mock()
        fake.stdout.__iter__=lambda _:stream()
        fake.wait.return_value=2
        try:
            with patch.object(setup,'platform_status',return_value={'managed_setup':True}),patch('subprocess.Popen',return_value=fake) as spawn:
                job.start()
                self.assertTrue(progress.wait(2))
                self.assertEqual(job.state()['phase'],'download')
                self.assertNotIn('private output',str(job.state()))
                self.assertEqual(spawn.call_args.args[0][:2],['/usr/bin/python3','-IB'])
                self.assertEqual(spawn.call_args.args[0][-1],'--stage-liquidctl')
                with self.assertRaises(ValueError):job.start()
                with self.assertRaisesRegex(ValueError,'changed'):job.cancel('another task')
                self.assertFalse(fake.stdin.closed)
                self.assertRegex(job.state()['attempt'],r'^[a-f0-9]{32}$')
                with self.assertRaisesRegex(ValueError,'driver preparation'):
                    app_updates.require_idle(SimpleNamespace(controller=None,driver_preparation=job))
                self.assertEqual(job.cancel(job.state()['attempt'])['phase'],'cancelling')
                self.assertTrue(fake.stdin.closed)
                spawn.assert_called_once()
        finally:
            release.set()
            if job.thread:job.thread.join(3)
        self.assertFalse(job.state()['active'])
        self.assertEqual(job.state()['phase'],'cancelled')


class Removal(PrivateHome):
    def setUp(self):
        super().setUp()
        self.base.mkdir(parents=True)
        self.apps.mkdir(parents=True)
        self.bin.mkdir(parents=True,exist_ok=True)
        for filename in maintenance.FILES+maintenance.EXTRAS:
            (self.base/filename).write_bytes(Path(__file__).with_name(filename).read_bytes())
        self.profile=self.cfg/'game-profiles.json'
        self.profile.write_text('existing settings')
        self.lock=self.cfg/'desktop-instance.lock';self.lock.touch()
        (self.bin/'nzxt-rgb-controller').write_text('nzxt-rgb-controller/controller.py')
        (self.apps/'nzxt-rgb-controller.desktop').write_text('Name=System Harbour\n')
        self.dialog=Mock()
        self.revoked=Mock()
        self.idle=Mock()
        for item in [patch.object(maintenance,'__file__',str(self.base/'maintenance.py')),
                     patch('os.geteuid',return_value=1000),patch.object(maintenance,'require_revoked_gpu',self.revoked),
                     patch.object(maintenance,'require_idle',self.idle),patch.object(maintenance,'subprocess',SimpleNamespace(run=self.dialog,SubprocessError=subprocess.SubprocessError))]:
            item.start();self.addCleanup(item.stop)

    def review(self,text='REMOVE',rc=0):
        self.dialog.return_value=SimpleNamespace(stdout=text+'\n',returncode=rc)
        result=maintenance.review_removal()
        self.assertEqual(self.profile.read_text(),'existing settings')
        self.assertTrue((self.base/'maintenance.py').exists())
        if not result:self.assertTrue((self.base/'controller.py').exists())
        return result

    def test_cancel_wrong_answer_in_use_and_service_refused(self):
        self.assertFalse(self.review('',1))
        self.assertFalse(self.review('yes'))
        with self.lock.open('r+') as handle:
            fcntl.flock(handle,fcntl.LOCK_EX)
            self.assertFalse(self.review())
        self.idle.assert_not_called()
        self.idle.side_effect=ValueError('Background status unknown.')
        self.assertFalse(self.review())
        self.idle.side_effect=None
        self.revoked.side_effect=ValueError('Revoke permanent authorisation.')
        self.assertFalse(self.review())
        self.assertFalse((self.cfg/'app-rollbacks').exists())

    def test_pending_update_reminder_and_unrecognised_launcher_block_removal(self):
        marker=self.base/maintenance.INTERRUPTED;marker.touch()
        self.assertFalse(self.review())
        marker.unlink()
        warning=self.cfg/'gpu-recovery-fixture.json'
        warning.write_text('{"acknowledged":false}')
        self.assertFalse(self.review())
        warning.write_text('bad data')
        self.assertFalse(self.review())
        warning.write_text('{"acknowledged":false,"acknowledged":true}')
        self.assertFalse(self.review())
        warning.write_text('{"acknowledged":true}')
        self.assertFalse(self.review())
        warning.unlink()
        (self.bin/'nzxt-rgb-controller').write_text('unrelated')
        self.assertFalse(self.review())

    def test_direct_removal_keeps_the_app_with_unreviewed_recovery(self):
        warning=self.cfg/('gpu-recovery-'+'b'*64+'.json')
        warning.write_text(json.dumps(dict(operation='curve_hold',revision='a'*32,acknowledged=False,time=50)))
        with self.assertRaisesRegex(ValueError,'GPU recovery'):
            maintenance.uninstall(self.base,self.cfg,self.bin,self.apps)
        self.assertTrue((self.base/'controller.py').is_file())
        self.assertTrue(warning.is_file())
        warning.write_text(json.dumps(dict(operation='curve_hold',revision='a'*32,acknowledged=True,time=70)))
        maintenance.uninstall(self.base,self.cfg,self.bin,self.apps)
        self.assertFalse((self.base/'controller.py').exists())
        self.assertTrue(warning.is_file())

    def test_stale_removal_window_does_not_remove_reinstalled_files(self):
        def change(command,**kwargs):
            if '--inputbox' in command:
                (self.base/'README.md').write_text('Updated while awaiting review.')
            return SimpleNamespace(stdout='REMOVE\n',returncode=0)
        self.dialog.side_effect=change
        self.assertFalse(self.review())
        self.assertFalse((self.cfg/'app-rollbacks').exists())

    def test_graphical_confirmation_snapshot_retention_and_reinstall(self):
        self.pool.mkdir()
        (self.pool/'current').write_text('kept')
        self.assertTrue(self.review())
        self.assertFalse((self.base/'controller.py').exists())
        self.assertTrue(all(call.args[0][0]=='/usr/bin/kdialog' for call in self.dialog.call_args_list))
        self.assertEqual((self.pool/'current').read_text(),'kept')
        self.assertFalse((self.apps/'nzxt-rgb-controller.desktop').exists())
        self.assertFalse((self.bin/'nzxt-rgb-controller').exists())
        backup,=(self.cfg/'app-rollbacks').glob('snapshot-*')
        self.assertEqual(set(maintenance.validate(backup)),set(maintenance.FILES+maintenance.EXTRAS))
        with self.assertRaisesRegex(ValueError,'unreadable profiles'):
            maintenance.rollback(self.base,self.cfg,backup.name)
        source=Path(__file__).with_name('install.sh')
        subprocess.run(['bash',str(source)],cwd=self.home,env=dict(HOME=str(self.home),PATH=os.defpath,LANG='C.UTF-8'),
                       check=True,capture_output=True,text=True,timeout=20)
        self.assertTrue((self.base/'controller.py').is_file())
        self.assertTrue((self.bin/'nzxt-rgb-controller').is_file())
        self.assertEqual(self.profile.read_text(),'existing settings')
        self.assertEqual((self.pool/'current').read_text(),'kept')
