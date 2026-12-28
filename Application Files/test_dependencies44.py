"""No network, permissions, hardware or desktop access."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

import portable
import rgb_install as setup


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.base=self.home/'.local/share/nzxt-rgb-controller'
        self.pool=self.base/'liquidctl-envs'
        self.marker=self.pool/'current'

    @staticmethod
    def build(folder,source):
        cli=folder/'bin/liquidctl'
        cli.parent.mkdir()
        cli.write_text('#!/bin/sh\nexit 0\n')
        cli.chmod(0o700)

    def prepare(self):
        with patch.object(os,'geteuid',return_value=1000),patch.object(setup,'_build_dependencies',self.build):
            setup.setup_liquidctl(self.base)
        return setup.managed_liquidctl(self.base)

    def test_old_and_current_sessions_use_distinct_directories(self):
        first=self.prepare()
        second=self.prepare()
        self.assertNotEqual(first,second)
        self.assertTrue(first.exists() and second.exists())
        with patch.object(Path,'home',return_value=self.home):
            self.assertEqual(portable.find_liquidctl(),str(second))

    def test_failed_replacement_retains_previous(self):
        before=self.prepare()
        with patch.object(os,'geteuid',return_value=1000),patch.object(setup,'_build_dependencies',side_effect=ValueError('bad package')):
            with self.assertRaisesRegex(ValueError,'bad package'):
                setup.setup_liquidctl(self.base)
        self.assertEqual(setup.managed_liquidctl(self.base),before)
        self.assertEqual(len(list(self.pool.glob('build-*'))),1)

    def test_reject_bad_pointers_and_untrusted_executables(self):
        good=self.prepare()
        good.chmod(0o777)
        self.assertIsNone(setup.managed_liquidctl(self.base))
        good.chmod(0o700)
        for name in ('../build-abcdefgh','/tmp/another','build-aaa','x'*100):
            self.marker.write_text(name)
            self.assertIsNone(setup.managed_liquidctl(self.base))
        self.marker.unlink()
        target=self.home/'pointer'
        target.write_text(good.parent.parent.name)
        self.marker.symlink_to(target)
        self.assertIsNone(setup.managed_liquidctl(self.base))

    def test_refuse_redirected_install_directory(self):
        self.base.mkdir(parents=True)
        self.pool.symlink_to(self.home,target_is_directory=True)
        with patch.object(os,'geteuid',return_value=1000),self.assertRaisesRegex(ValueError,'symbolic link'):
            setup.setup_liquidctl(self.base)

    def test_install_never_runs_as_root(self):
        with patch.object(os,'geteuid',return_value=0),self.assertRaisesRegex(ValueError,'without sudo'):
            setup.setup_liquidctl(self.base)
        self.assertFalse(self.pool.exists())

    def test_empty_module_is_not_support(self):
        fake=types.ModuleType('smbus')
        class Missing:pass
        fake.SMBus=Missing
        with patch.dict('sys.modules',{'smbus':fake}),self.assertRaises(SystemExit):
            exec(setup.SMBUS_PROBE,{})

    def test_module_check_never_opens_bus(self):
        class NeverOpen:
            def __init__(self,*args):raise AssertionError('must not open a device')
            def read_byte_data(self):raise AssertionError()
            write_byte_data=close=read_byte_data
        fake=types.ModuleType('smbus')
        fake.SMBus=NeverOpen
        with patch.dict('sys.modules',{'smbus':fake}):
            exec(setup.SMBUS_PROBE,{})

    def test_checks_filenames_digest_and_size(self):
        data=b'wheel'
        meta=json.dumps({'urls':[{'filename':'item.whl','url':'https://files.pythonhosted.org/item.whl'}]}).encode()
        spec=('item','1','item.whl',hashlib.sha256(data).hexdigest(),len(data))
        for payload in (b'wehel',b'',b'longer'):
            with patch.object(setup,'_read_pypi',side_effect=[meta,payload]),self.assertRaises(ValueError):
                setup._fetch_package(self.home,spec)
            self.assertFalse((self.home/'item.whl').exists())
        with patch.object(setup,'_read_pypi',side_effect=[meta,data]):
            self.assertEqual(setup._fetch_package(self.home,spec).read_bytes(),data)

    def test_unexpected_origins_refused_before_network(self):
        for url in ('http://pypi.org/a','https://pypi.org.example.org/a','https://user@pypi.org/a'):
            with self.assertRaises(ValueError):
                setup._read_pypi(url,'pypi.org',10)

    def test_pinned_filenames_and_versions(self):
        items=setup.STEAMOS_FILES
        self.assertEqual(len({x[0] for x in items}),len(items))
        self.assertEqual(dict(x[:2] for x in items)['liquidctl'],'1.16.0')
        for name,version,file,digest,size in items:
            self.assertEqual(file,Path(file).name)
            self.assertIn(version,file)
            self.assertRegex(digest,'^[a-f0-9]{64}$')
            self.assertTrue(0<size<20*1024*1024)

    def test_user_cli_never_promoted_by_legacy_fallback(self):
        fake=types.SimpleNamespace(binary=str(self.prepare()),sudo_fallback=True)
        with patch('portable.subprocess.run') as run:
            result=portable.PortableController.execute(fake,['--version'])
        run.assert_not_called()
        self.assertFalse(result['ok'])

    def test_previous_preserves_build_and_restores_rollback_option(self):
        import maintenance
        cli=self.prepare()
        with patch('maintenance.paths',return_value=(self.base,)):
            with self.assertRaisesRegex(ValueError,'managed liquidctl'):
                maintenance.check_profile_compatibility(self.home,'1.9.0-beta.43')
            maintenance.check_profile_compatibility(self.home,'1.9.0-beta.44')
            with patch.object(os,'geteuid',return_value=1000):
                setup.setup_liquidctl(self.base,previous=True)
            self.assertTrue(cli.exists())
            self.assertFalse(self.marker.exists())
            self.assertIsNone(setup.managed_liquidctl(self.base))
            maintenance.check_profile_compatibility(self.home,'1.9.0-beta.43')
