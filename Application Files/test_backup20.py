"""Legacy and workspace backups, interrupted writes and safe import with isolated files."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import game_profiles
import maintenance
import reliability as r
from test_curves20 import EXAMPLE
from test_rgb_studio20 import LOCAL
from test_lcd_studio20 import LAYOUT


class Backup(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        home=patch.dict(os.environ,dict(HOME=tmp.name,XDG_CONFIG_HOME=tmp.name))
        home.start();self.addCleanup(home.stop)
        self.profiles=dict(profiles={'Default':game_profiles.default_profile()},games={'1':'Default'},
                           applications={},desktop='Default',enabled=True,auto_brightness=True)
        self.workspace=dict(schema=2,dashboard=dict(r.dashboard_defaults(),view='compact'),
                            display=dict(layouts=[LAYOUT],links={'Default':'Example'}),
                            lighting=LOCAL,cooling=EXAMPLE)
        self.controls=dict(liveInterval='2000',gpuRememberAdmin=True,setupCompleted=True,rememberLCD=True)
        self.live=self.root/'workspace.json'
        self.pending=self.root/'pending-restore.json'
        for name,data in [('workspace.json',self.workspace),('game-profiles.json',self.profiles),
                          ('controls.json',self.controls),('startup-profile.json',dict(enabled=True,name='Default')),
                          ('startup-gpu.json',{'example':True})]:
            (self.root/name).write_text(json.dumps(data))

    def save(self):
        return r.write_backup(self.root,False,self.profiles,self.controls)

    def test_backup_contains_studios_and_layout_but_no_authority(self):
        saved=self.save()
        self.assertEqual(saved.stat().st_mode&0o777,0o600)
        value=r.read_json(saved)
        self.assertEqual(value['schema'],2)
        self.assertEqual(value['workspace'],self.workspace)
        self.assertEqual(value['controls'],dict(liveInterval='2000'))
        for field in ('enabled','auto_brightness','auto_display','auto_static'):
            self.assertIs(value['profiles'][field],False)
        self.live.write_text(json.dumps(dict(schema=2,dashboard=r.dashboard_defaults())))
        r.stage_local_backup(self.root,False,saved.name)
        with self.assertRaises(ValueError):
            maintenance.check_profile_compatibility(self.root,'1.9.0-beta.44')
        maintenance.check_profile_compatibility(self.root,'2.0.0-rc.1')
        self.assertIn('restored',r.apply_pending(self.root,False))
        self.assertEqual(self.pending.exists(),False)
        self.assertEqual(r.WorkspaceSettings(self.root,False).data,self.workspace)
        self.assertEqual(r.read_json(self.root/'game-profiles.json')['games'],{'1':'Default'})
        self.assertFalse(r.startup_settings(self.root,False)['enabled'])
        self.assertFalse((self.root/'startup-gpu.json').exists())
        self.assertEqual(r.apply_pending(self.root,False),'')
        self.assertEqual(self.live.stat().st_mode&0o777,0o600)

    def test_legacy_restore_preserves_dashboard_bytes_and_never_crosses_modes(self):
        old=dict(schema=1,demo=False,profiles=self.profiles,controls=self.controls)
        before=self.live.read_bytes()
        with self.assertRaises(ValueError):r.stage_backup(self.root,True,old)
        r.stage_backup_text(self.root,False,json.dumps(old))
        r.apply_pending(self.root,False)
        self.assertEqual(self.live.read_bytes(),before)
        self.assertEqual(r.read_json(self.root/'controls.json'),{'liveInterval':'2000'})

    def test_strict_import_and_staged_copy_on_replacement(self):
        source=r.read_json(self.save())
        r.stage_backup(self.root,False,source)
        before=self.pending.read_bytes()
        for change in (dict(schema=True),dict(schema=1),dict(schema=3),dict(demo=0),dict(approved=True),
                       dict(workspace=dict(self.workspace,schema=3)),
                       dict(workspace=dict(self.workspace,cooling=dict(EXAMPLE,confirmed=True)))):
            with self.subTest(change=change),self.assertRaises(ValueError):
                r.stage_backup_text(self.root,False,json.dumps(dict(source,**change)))
        for s in ('{',' '*6300000,'{"a":1,"a":0}','{"schema":1,'+json.dumps(source)[1:]):
            with self.assertRaises(ValueError):r.stage_backup_text(self.root,False,s)
        self.assertEqual(before,self.pending.read_bytes())
        r.stage_backup_text(self.root,False,json.dumps(dict(source,controls={})))
        original,=(self.root/'backups').glob('settings-before-*/pending-restore.json')
        self.assertEqual(original.read_bytes(),before)
        self.assertNotEqual(before,self.pending.read_bytes())

    def test_corrupt_originals_survive_recovery_and_failed_restore_rolls_back_exactly(self):
        saved=self.save()
        r.stage_local_backup(self.root,False,saved.name)
        self.live.write_bytes(b'unknown layout')
        (self.root/'controls.json').write_bytes(b'broken')
        original={p:p.read_bytes() for p in self.root.glob('*.json')}
        write=r.ManagedRGB.atomic_json
        def fail(path,value):
            if path==self.live:raise OSError('disk full')
            write(path,value)
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=fail),self.assertRaises(OSError):
            r.apply_pending(self.root,False)
        for file,data in original.items():self.assertEqual(file.read_bytes(),data)
        r.apply_pending(self.root,False)
        self.assertEqual(r.read_json(self.live),self.workspace)
        for name in ('workspace.json','controls.json'):
            self.assertTrue(any(p.read_bytes()==original[self.root/name] for p in
                                (self.root/'backups').glob('settings-before-*/'+name)))

    def test_partial_success_cannot_enable_startup_or_finish_a_restore(self):
        self.assertTrue(r.stage_local_backup(self.root,False,self.save().name))
        original={p:p.read_bytes() for p in self.root.glob('*.json')}
        write=r.ManagedRGB.atomic_json
        for target in ('startup-profile.json','controls.json','game-profiles.json','workspace.json'):
            with self.subTest(target=target):
                for path,data in original.items():path.write_bytes(data)
                def incomplete(path,value):
                    write(path,dict(enabled=True,name='Default') if path.name==target else value)
                with patch.object(r.ManagedRGB,'atomic_json',side_effect=incomplete),self.assertRaises(OSError):
                    r.apply_pending(self.root,False)
                self.assertEqual(original,{p:p.read_bytes() for p in self.root.glob('*.json')})

    def test_error_after_replacement_restores_original_before_startup_choices(self):
        r.stage_local_backup(self.root,False,self.save().name)
        original={p:p.read_bytes() for p in self.root.glob('*.json')}
        write=r.ManagedRGB.atomic_json
        def late_error(path,value):
            write(path,value)
            if path.name=='game-profiles.json':raise OSError('late write error')
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=late_error),self.assertRaises(OSError):
            r.apply_pending(self.root,False)
        self.assertEqual(original,{p:p.read_bytes() for p in self.root.glob('*.json')})
        self.assertIn('Backup restored',r.apply_pending(self.root,False))

    def test_changed_pending_file_survives_a_restore_in_progress(self):
        r.stage_local_backup(self.root,False,self.save().name)
        original={p:p.read_bytes() for p in self.root.glob('*.json') if p!=self.pending}
        write=r.ManagedRGB.atomic_json
        newer=dict(r.read_json(self.pending),controls={})
        def restage(path,value):
            write(path,value)
            if path==self.live:write(self.pending,newer)
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=restage),self.assertRaisesRegex(ValueError,'changed'):
            r.apply_pending(self.root,False)
        self.assertEqual(newer,r.read_json(self.pending))
        self.assertEqual(original,{p:p.read_bytes() for p in self.root.glob('*.json') if p!=self.pending})
        self.assertIn('Backup restored',r.apply_pending(self.root,False))
        self.assertEqual({},r.read_json(self.root/'controls.json'))

    def test_failed_staging_does_not_replace_an_existing_reviewed_request(self):
        r.stage_local_backup(self.root,False,self.save().name)
        original=self.pending.read_bytes()
        newer=dict(r.read_json(self.pending),controls={})
        with patch.object(r.ManagedRGB,'atomic_json',return_value=None),self.assertRaises(OSError):
            r.stage_backup(self.root,False,newer)
        self.assertEqual(original,self.pending.read_bytes())
        self.pending.unlink()
        with patch.object(r.ManagedRGB,'atomic_json',return_value=None),self.assertRaises(OSError):
            r.stage_backup(self.root,False,newer)
        self.assertFalse(self.pending.exists())

    def test_incomplete_rescue_copy_prevents_changes_and_keeps_pending(self):
        r.stage_local_backup(self.root,False,self.save().name)
        original={p:p.read_bytes() for p in self.root.glob('*.json')}
        read=r._local_bytes
        def incomplete(path,limit):
            if path.parent.name.startswith('.copy-'):return b''
            return read(path,limit)
        with patch.object(r,'_local_bytes',side_effect=incomplete),self.assertRaisesRegex(OSError,'recovery copy'):
            r.apply_pending(self.root,False)
        self.assertEqual(original,{p:p.read_bytes() for p in self.root.glob('*.json')})
        self.assertFalse(list((self.root/'backups').glob('settings-before-*')))

    def test_incomplete_rollback_leaves_startup_off_until_a_checked_retry(self):
        r.stage_local_backup(self.root,False,self.save().name)
        original=(self.root/'game-profiles.json').read_bytes()
        write=r.ManagedRGB.atomic_json
        undo=r._restore_bytes
        def fault(path,value):
            if path==self.live:raise OSError('disk error')
            write(path,value)
        def partial(path,data):
            if path.name=='game-profiles.json':return
            undo(path,data)
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=fault), \
                patch.object(r,'_restore_bytes',side_effect=partial),self.assertRaisesRegex(OSError,'review settings'):
            r.apply_pending(self.root,False)
        self.assertTrue(self.pending.is_file())
        self.assertFalse(r.startup_settings(self.root,False)['enabled'])
        self.assertFalse((self.root/'startup-gpu.json').exists())
        self.assertTrue(any(p.read_bytes()==original for p in
                            (self.root/'backups').glob('settings-before-*/game-profiles.json')))
        self.assertIn('Backup restored',r.apply_pending(self.root,False))
        self.assertFalse(r.read_json(self.root/'game-profiles.json')['enabled'])

    def test_staging_and_restore_hold_the_workspace_directory_lock(self):
        import fcntl
        saved=self.save()
        other=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,other)
        write=r.ManagedRGB.atomic_json
        events=[]
        def locked(path,value):
            with self.assertRaises(BlockingIOError):
                fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
            events.append(path.name)
            write(path,value)
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=locked):
            r.stage_local_backup(self.root,False,saved.name)
            r.apply_pending(self.root,False)
        self.assertEqual(events,['pending-restore.json','startup-profile.json','game-profiles.json',
                                 'controls.json','workspace.json'])
        fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)

    def test_redirected_files_refused(self):
        source=r.read_json(self.save())
        self.pending.symlink_to(self.live)
        with self.assertRaises(ValueError):r.stage_backup(self.root,False,source)
        self.assertTrue(self.pending.is_symlink())
        with self.assertRaises(ValueError):r.apply_pending(self.root,False)
        self.pending.unlink()
        r.stage_backup(self.root,False,source)
        self.live.unlink()
        self.live.symlink_to(self.root/'controls.json')
        with self.assertRaises(ValueError):self.save()
        with self.assertRaises(ValueError):r.apply_pending(self.root,False)
        self.assertTrue(r.startup_settings(self.root,False)['enabled'])
        self.assertEqual(r.read_json(self.root/'controls.json'),self.controls)
