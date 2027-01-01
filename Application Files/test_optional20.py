"""Optional environment transactions with fake installers and local marker files only."""
import fcntl
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import external_rgb
import portable
import rgb_install as setup


class OptionalBuilds(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,dict(HOME=tmp.name,PIP_INDEX_URL='https://private.invalid'))
        env.start()
        self.addCleanup(env.stop)
        self.base=self.root/'.local/share/nzxt-rgb-controller'
        self.base.mkdir(parents=True,mode=0o700)
        self.jobs=[]
        self.fail=''
        run=patch.object(setup.subprocess,'run',side_effect=self.fake)
        self.run=run.start()
        self.addCleanup(run.stop)
        user=patch.object(setup.os,'geteuid',return_value=1000)
        user.start()
        self.addCleanup(user.stop)

    def prepare(self,kind='sdk'):
        self.env=self.base/setup.OPTIONAL_ENVS[kind]
        return setup._prepare_optional(self.env,kind,lambda _:None)

    def original(self,kind='sdk'):
        self.env=self.base/setup.OPTIONAL_ENVS[kind]
        self.env.mkdir(mode=0o700)
        (self.env/'original').write_bytes(b'keep exactly')

    def fake(self,args,**kw):
        env=kw['env']
        self.assertEqual(kw['stdin'],subprocess.DEVNULL)
        self.assertEqual(env['PIP_CONFIG_FILE'],os.devnull)
        self.assertNotIn('PIP_INDEX_URL',env)
        self.assertEqual(env['HOME'],kw['cwd'])
        self.assertLessEqual(kw['timeout'],600)
        if 'venv' in args:
            stage='create'
            self.assertEqual(args[-1],str(self.env))
            (self.env/'bin').mkdir()
        elif 'pip' in args:
            stage='install' if 'install' in args else 'check'
            for flag in ('-IB','--isolated','--no-input','--disable-pip-version-check'):
                self.assertIn(flag,args)
            if stage=='install':
                if self.env.name=='openrgb-venv':
                    self.assertIn('--require-hashes',args)
                    self.assertIn('--only-binary=:all:',args)
                    self.assertEqual(Path(args[-1]).read_text().strip(),setup.SDK_REQUIREMENT)
                elif self.env.name=='window-venv':
                    self.assertIn(setup.QT_REQUIREMENT,args)
                else:self.assertIn(setup.GENERIC_REQUIREMENT,args)
        elif setup.environment_ready(self.env):
            return subprocess.CompletedProcess(args,1)
        else:
            stage='probe'
            if '--version' not in args:self.assertIn('-IB',args)
        self.assertFalse(setup.environment_ready(self.env))
        self.jobs.append(stage)
        if stage==self.fail:
            return subprocess.CompletedProcess(args,1,stderr='do not display private resolver data')
        if self.fail=='timeout' and stage=='install':raise subprocess.TimeoutExpired(args,1)
        if self.fail=='interrupt' and stage=='check':raise KeyboardInterrupt
        return subprocess.CompletedProcess(args,0)

    def test_each_component_probes_and_keeps_previous_copy(self):
        for kind in setup.OPTIONAL_ENVS:
            with self.subTest(kind=kind):
                self.jobs.clear()
                self.original(kind)
                self.assertIn('installed',self.prepare(kind))
                self.assertEqual(self.jobs,['create','install','check','probe'])
                self.assertTrue(setup.environment_ready(self.env))
                backup,=self.base.glob(self.env.name+'.backup-*')
                self.assertEqual((backup/'original').read_bytes(),b'keep exactly')
                self.assertFalse((self.env/'original').exists())
                self.assertFalse(list(self.base.glob('.setup-*')))

    def test_failures_restore_exact_contents_at_every_phase(self):
        self.original()
        for self.fail in ['create','install','check','probe','timeout','interrupt']:
            with self.subTest(failure=self.fail):
                with self.assertRaises((ValueError,subprocess.TimeoutExpired,KeyboardInterrupt)) as error:
                    self.prepare()
                self.assertNotIn('private resolver data',str(error.exception))
                self.assertTrue(setup.environment_ready(self.env))
                self.assertEqual((self.env/'original').read_bytes(),b'keep exactly')
                self.assertFalse(list(self.base.glob('.setup-*')))

    def test_first_failure_does_not_publish_a_broken_interpreter(self):
        self.fail='probe'
        with self.assertRaises(ValueError):self.prepare()
        self.assertFalse(self.env.exists())
        self.assertTrue(setup.environment_ready(self.env))

    def test_interruption_before_and_after_move_restores_once(self):
        self.original()
        previous=self.env.with_name(self.env.name+'.backup-123')
        marker=setup._pending_path(self.env)
        for move in (False,True):
            marker.write_text(previous.name)
            marker.chmod(0o600)
            if move:
                self.env.rename(previous)
                self.env.mkdir(mode=0o700)
                (self.env/'partial').touch()
            self.assertFalse(setup.environment_ready(self.env))
            setup._recover_environment(self.env)
            setup._recover_environment(self.env)
            self.assertTrue(setup.environment_ready(self.env))
            self.assertEqual((self.env/'original').read_bytes(),b'keep exactly')

    def test_redirects_unsafe_markers_and_simultaneous_builds_blocked(self):
        self.original()
        marker=setup._pending_path(self.env)
        marker.write_text('../other-folder')
        with self.assertRaises(ValueError):self.prepare()
        marker.unlink()
        marker.symlink_to(self.env/'original')
        with self.assertRaises(ValueError):self.prepare()
        marker.unlink()
        fd=os.open(self.base,os.O_RDONLY|os.O_DIRECTORY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):self.prepare()
        finally:os.close(fd)
        (self.env/'bin').symlink_to(self.root)
        with self.assertRaises(ValueError):self.prepare()
        with patch.object(setup.os,'geteuid',return_value=0),self.assertRaises(ValueError):self.prepare()
        self.run.assert_not_called()
        self.assertEqual((self.env/'original').read_bytes(),b'keep exactly')

    def test_incomplete_sdk_and_driver_never_probed_or_run(self):
        e=external_rgb.ExternalRGB(demo=True)
        e.venv=self.base/'openrgb-venv'
        for folder,name in [(e.venv,'python'),(self.base/'venv','liquidctl')]:
            (folder/'bin').mkdir(parents=True)
            path=folder/'bin'/name
            path.touch()
            path.chmod(0o700)
            setup._pending_path(folder).write_text('new')
        self.assertFalse(e.bridge_ready())
        with self.assertRaisesRegex(ValueError,'setup'):e.sdk_request(e.venv/'bin/python',{})
        with patch.object(portable.shutil,'which',return_value=str(path)):
            self.assertIsNone(portable.find_liquidctl())
        c=SimpleNamespace(binary=str(path),sudo_fallback=False)
        self.assertFalse(portable.PortableController.execute(c,['status'])['ok'])
        (path.parent/'python').touch()
        self.assertFalse(setup.check_smbus(str(path))['ok'])
        link=self.root/'bin/liquidctl'
        link.parent.mkdir()
        link.symlink_to(path)
        c.binary=str(link)
        with patch.object(portable.shutil,'which',return_value=c.binary):
            self.assertIsNone(portable.find_liquidctl())
        self.assertFalse(portable.PortableController.execute(c,['status'])['ok'])
        self.run.assert_not_called()

    def test_preserve_old_environment_on_journal_io_failure_and_backup_collision(self):
        self.original()
        with patch.object(os,'fsync',side_effect=OSError('out of space')),self.assertRaises(OSError):
            self.prepare()
        self.assertTrue(setup.environment_ready(self.env))
        old=self.base/(self.env.name+'.backup-123')
        old.mkdir(mode=0o700)
        with patch.object(setup.time,'time_ns',return_value=123),self.assertRaises(ValueError):
            self.prepare()
        self.assertTrue(setup.environment_ready(self.env))
        self.assertEqual((self.env/'original').read_bytes(),b'keep exactly')
        self.assertFalse(list(old.iterdir()))

    def test_missing_original_does_not_promote_an_interrupted_build(self):
        self.original()
        marker=setup._pending_path(self.env)
        def interrupt(*args,**kwargs):
            prior,=self.base.glob(self.env.name+'.backup-*')
            prior.rename(self.root/'moved-away')
            raise InterruptedError
        self.run.side_effect=lambda args,**kwargs:interrupt() if 'venv' in args else self.fake(args,**kwargs)
        with self.assertRaises(ValueError):self.prepare()
        self.assertTrue(marker.is_file())
        self.assertFalse(setup.environment_ready(self.env))
        with self.assertRaises(ValueError):setup._recover_environment(self.env)
        self.assertEqual((self.root/'moved-away/original').read_bytes(),b'keep exactly')

    def test_recovery_keeps_existing_quarantine(self):
        self.original()
        marker=setup._pending_path(self.env)
        marker.write_text('new')
        old=self.base/(self.env.name+'.incomplete-789')
        old.mkdir(mode=0o700)
        with patch.object(setup.time,'time_ns',return_value=789),self.assertRaises(ValueError):
            setup._recover_environment(self.env)
        self.assertTrue(marker.is_file())
        self.assertEqual((self.env/'original').read_bytes(),b'keep exactly')
        self.assertFalse(list(old.iterdir()))

    def test_manual_image_import_is_bounded_private_and_never_executed(self):
        image=self.root/'Downloaded.AppImage'
        target=self.base/'OpenRGB.AppImage'
        target.write_bytes(b'previous')
        data=bytearray(1024**2)
        data[:6]=b'\x7fELF\x02\x01'
        data[8:11]=b'AI\x02'
        data[18:20]=b'\x3e\x00'
        for content in (b'<html>not available</html>',data[:20],bytes(len(data))):
            image.write_bytes(content)
            with self.assertRaises(ValueError):setup.import_approved_image(self.base,image)
            self.assertEqual(target.read_bytes(),b'previous')
        image.write_bytes(data)
        with patch.object(setup,'MAX_BYTES',len(data)-1),self.assertRaises(ValueError):
            setup.import_approved_image(self.base,image)
        with patch.object(os,'fsync',side_effect=OSError),self.assertRaises(OSError):
            setup.import_approved_image(self.base,image)
        self.assertEqual(target.read_bytes(),b'previous')
        self.assertFalse(list(self.base.glob('.OpenRGB-*')))
        setup.import_approved_image(self.base,image)
        self.assertEqual(target.read_bytes(),data)
        self.assertEqual(target.stat().st_mode&0o777,0o700)
        self.run.assert_not_called()

    def test_image_import_refuses_redirected_inputs_outputs_and_special_files(self):
        target=self.base/'OpenRGB.AppImage'
        other=self.root/'other'
        other.write_bytes(b'preserve')
        image=self.root/'Downloaded.AppImage'
        image.symlink_to(other)
        with self.assertRaises(ValueError):setup.import_approved_image(self.base,image)
        image.unlink()
        os.mkfifo(image)
        with self.assertRaises(ValueError):setup.import_approved_image(self.base,image)
        target.symlink_to(other)
        image.unlink()
        image.write_bytes(b'test')
        with self.assertRaises(ValueError):setup.import_approved_image(self.base,image)
        self.assertTrue(target.is_symlink())
        self.assertEqual(other.read_bytes(),b'preserve')
        self.run.assert_not_called()
