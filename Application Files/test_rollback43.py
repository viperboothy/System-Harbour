"""Read-only rollback guards, exercised against disposable configuration files."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from game_profiles import GameProfiles, default_profile
import maintenance
import update_package


class RollbackCompatibility(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config=Path(tmp.name)
        self.startup=self.config/'startup-profile.json'
        self.path=self.config/'game-profiles.json'
        self.data={'profiles':{'Default':default_profile(),'Desk':default_profile()},
                   'desktop':'Desk','games':{},'enabled':False}
        self.path.write_text(json.dumps(self.data))

    def check(self,build):
        version='1.9.0-beta.'+str(build) if type(build) is int else build
        maintenance.check_profile_compatibility(self.config,version)

    def test_desktop_startup_cannot_select_stale_name(self):
        saved=json.dumps({'enabled':True,'name':'Default','desktop':True})
        self.startup.write_text(saved)
        for version in (None,'1.8.82',38,39):
            with self.subTest(version=version),self.assertRaisesRegex(ValueError,'desktop profile'):
                self.check(version)
        for version in (40,41,'1.9.0-rc.1','1.9.0'):
            self.check(version)
        self.assertEqual(self.startup.read_text(),saved)

    def test_disabled_or_named_startup_is_compatible(self):
        for settings in ({'enabled':False,'name':'Default','desktop':True},
                         {'enabled':True,'name':'Desk'},
                         {'enabled':True,'name':'Default','desktop':False}):
            self.startup.write_text(json.dumps(settings))
            self.check(39)

    def test_storage_opt_out_or_reduced_retention_survives_rollback(self):
        limit=self.config/'storage-limit.json'
        for value in ('0','10','30','false','60.0','{'):
            limit.write_text(value)
            for build in (38,39,40,41,None):
                with self.subTest(value=value,build=build),self.assertRaisesRegex(ValueError,'storage history limit'):
                    self.check(build)
            self.check(42)
            self.assertEqual(limit.read_text(),value)
        limit.write_text('60')
        self.check(41)
        self.check(39)

    def test_unreadable_ambiguous_and_unsafe_startup_files(self):
        for value in ('[', 'null', '[]', '{}', '{"enabled":true,"name":1}',
                      '{"enabled":true,"name":"Desk","desktop":"yes"}',
                      '{"enabled":false,"enabled":true,"name":"Desk"}',
                      '{"enabled":1,"name":"Desk"}', '{"enabled":true,"name":""}',
                      ' '*4097):
            self.startup.write_text(value)
            with self.assertRaisesRegex(ValueError,'valid startup profile'):
                self.check(39)
        self.startup.unlink()
        self.startup.symlink_to(self.path)
        with self.assertRaisesRegex(ValueError,'valid startup profile'):
            self.check(39)

    def test_cli_keeps_duplicate_protection_with_legacy_profile_module(self):
        legacy=SimpleNamespace(GameProfiles=GameProfiles)
        with patch.dict(sys.modules,{'game_profiles':legacy}):
            self.check(39)
            self.check(None)
            self.path.write_text('{"enabled":false,'+json.dumps(self.data)[1:])
            with self.assertRaisesRegex(ValueError,'unreadable'):
                self.check(39)

    def test_beta38_verifier_signature_and_return_value(self):
        verify=update_package._check_version
        called=[]
        def previous(files,version):
            called.append(version)
            verify(files,version)
            # beta.38 returned no version on success.
        with patch.object(update_package,'_check_version',previous):
            version=maintenance._snapshot_version(Path(__file__).parent)
        self.assertEqual(called,[version])
        from cooler_adapters import VERSION
        self.assertEqual(version, VERSION)

    def test_pre39_cannot_ignore_screen_exclusions_or_lose_opt_ins(self):
        for key in ('displayEnabled','brightnessEnabled','auto_brightness','auto_display'):
            data=json.loads(json.dumps(self.data))
            if key.startswith('auto_'):
                data[key]=True
            else:
                data['profiles']['Desk'][key]=False
            self.path.write_text(json.dumps(data))
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'Kraken'):
                self.check(38)
            self.check(39)

    def test_pending_restore_cannot_bypass_earlier_target_checks(self):
        pending=self.config/'pending-restore.json'
        self.data['profiles']['Desk']['individualLighting']={'sdk:ram1':{'policy':'leave'}}
        pending.write_text(json.dumps({'profiles':self.data}))
        with self.assertRaisesRegex(ValueError,'individual lighting'):
            self.check(39)
        self.check(40)
        self.data['auto_static']=True
        pending.write_text(json.dumps({'profiles':self.data}))
        with self.assertRaisesRegex(ValueError,'automatic picture'):
            self.check(40)
        self.check(41)
