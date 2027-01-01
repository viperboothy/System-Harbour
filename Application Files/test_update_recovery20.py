"""Local release and rollback transactions. Dummy probe, no service or network."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import app_updates
import maintenance
import test_app_updates as fixtures


class Replacement(unittest.TestCase):
    def setUp(self):
        self.case=f=fixtures.UpdateTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.marker=f.dest/maintenance.INTERRUPTED

    def prepare(self):
        self.case.stage()
        self.case.install()

    def finish(self):
        return self.case.manager.finish(self.case.server,verify_launch=True)

    def test_ambiguous_preference_cannot_opt_in_to_online_checks(self):
        f=self.case
        f.c.config=f.cfg
        (f.cfg/'updates.json').write_text('{"automatic":false,"automatic":true,"channel":"beta"}')
        self.assertTrue(f.send('auto_check').get('skipped'))
        f.check.assert_not_called()

    def test_retained_legacy_maintenance_cannot_start_replacing_the_package(self):
        self.prepare()
        with patch.object(maintenance,'_sync_directory',None),patch.object(maintenance,'snapshot') as snapshot:
            self.assertEqual(self.finish(),'unchanged')
            snapshot.assert_not_called()
        self.assertFalse(self.marker.exists())
        self.case.unchanged()

    def test_damaged_stage_never_reaches_installed_files(self):
        self.prepare()
        extract=app_updates.unpack_verified
        def faulty(payload,version,digest,directory):
            result=extract(payload,version,digest,directory)
            (directory/'game_profiles.py').write_bytes(b'pass  # corrupt copy')
            return result
        with patch.object(app_updates,'unpack_verified',side_effect=faulty),\
                patch.object(app_updates,'probe_startup',return_value=True) as probe:
            self.assertEqual(self.finish(),'unchanged')
            probe.assert_not_called()
        self.case.unchanged()
        self.assertFalse(self.marker.exists())

    def test_corruption_before_probe_triggers_verified_restoration(self):
        self.prepare()
        replace=os.replace
        def faulty(src,dst):
            replace(src,dst)
            if Path(src).parent.name.startswith('.update-') and Path(dst).name=='controller.py':
                Path(dst).write_bytes(b'pass  # short copy')
        with patch.object(os,'replace',side_effect=faulty),\
                patch.object(app_updates,'probe_startup',return_value=True) as probe:
            self.assertEqual(self.finish(),'unchanged')
            probe.assert_not_called()
        self.case.unchanged()
        self.assertFalse(self.marker.exists())

    def test_recheck_after_probe_before_releasing_marker(self):
        self.prepare()
        def faulty(dest,version):
            self.assertTrue(self.marker.exists())
            (dest/'README.md').write_bytes(b'changed during probe')
            return True
        with patch.object(app_updates,'probe_startup',side_effect=faulty):
            self.assertEqual(self.finish(),'unchanged')
        self.case.unchanged()
        self.assertFalse(self.marker.exists())

    def test_mismatched_restore_leaves_a_recoverable_pointer(self):
        self.prepare()
        replace=os.replace
        def faulty(src,dst):
            replace(src,dst)
            if Path(src).parent.name.startswith('.previous-') and Path(dst).name=='README.md':
                Path(dst).write_bytes(b'bad restoration')
        with patch.object(os,'replace',side_effect=faulty),\
                patch.object(app_updates,'probe_startup',return_value=False):
            self.assertEqual(self.finish(),'repair')
        self.assertTrue(self.marker.is_file())
        maintenance.recover_update(self.case.dest,self.case.cfg)
        self.case.unchanged()

    def test_guard_synced_before_first_replacement_and_after_completion(self):
        self.prepare()
        observed=[]
        original=maintenance._sync_directory
        def sync(path):
            if path==self.case.dest:
                observed.append((self.marker.exists(),(path/'interface.html').read_bytes()==self.case.original['interface.html']))
            original(path)
        with patch.object(maintenance,'_sync_directory',side_effect=sync),\
                patch.object(app_updates,'probe_startup',return_value=True):
            self.assertEqual(self.finish(),'installed')
        self.assertIn((True,True),observed)
        self.assertIn((True,False),observed)
        self.assertEqual(observed[-1],(False,False))
