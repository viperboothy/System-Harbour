"""Restartable migration and recovery with only private synthetic files."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from game_profiles import GameProfiles, default_profile
from portable import PortableController
import reliability as r


class WorkspaceMigration(unittest.TestCase):
    def setUp(self):
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.config=Path(home.name)
        self.path=self.config/'workspace.json'
        self.profiles=dict(profiles={'Default':dict(default_profile(),brightness=0,off=True)},
                           games={'24':'Default'},applications={'exe:/example':'Default'},
                           enabled=True,desktop='Default')
        self.files={'game-profiles.json':self.profiles,'controls.json':{'liveInterval':'2000'},
                    'storage-limit.json':0,'startup.json':{'initialize':False,'openrgb':False},
                    'startup-profile.json':{'enabled':False,'name':'Default'},
                    'lcd-display.json':{'private':'unchanged'},'updates.json':{'automatic':False,'channel':'stable'}}
        for file,data in self.files.items():
            path=self.config/file
            path.write_text(json.dumps(data)+'\n')
            path.chmod(0o600)

    def open(self):
        return r.WorkspaceSettings(self.config,False)

    def test_legacy_copy_private_before_first_write_and_repeat_is_noop(self):
        initial={p:p.read_bytes() for p in self.config.iterdir()}
        settings=self.open()
        self.assertFalse(settings.warning)
        self.assertEqual(settings.data['schema'],2)
        self.assertEqual(settings.data['dashboard']['refresh'],2000)
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        before=self.path.stat()
        self.assertEqual(self.open().data,settings.data)
        self.assertEqual(before.st_mtime_ns,self.path.stat().st_mtime_ns)
        folder,=(self.config/'backups').glob('settings-before-*')
        self.assertEqual(folder.stat().st_mode&0o777,0o700)
        for path,original in initial.items():
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual((folder/path.name).read_bytes(),original)
            self.assertEqual((folder/path.name).stat().st_mode&0o777,0o600)
            self.assertEqual(path.stat().st_mode&0o777,0o600)

    def test_demo_never_inherits_live_settings(self):
        settings=r.WorkspaceSettings(self.config,True)
        self.assertTrue(settings.fresh)
        self.assertEqual(settings.data['dashboard']['refresh'],1000)
        self.assertFalse(self.path.exists())
        self.assertFalse((self.config/'demo-backups').exists())

    def test_explicit_schema_one_layout_upgrade(self):
        self.path.write_text('{"schema":1,"dashboard":{"view":"compact"}}')
        settings=self.open()
        self.assertEqual(settings.data['dashboard']['view'],'compact')
        self.assertEqual(self.open().data,settings.data)

    def test_write_failure_stays_read_only_without_erasing_original(self):
        old=b'{"schema":1,"dashboard":{}}'
        self.path.write_bytes(old)
        with patch('desktop_preferences.atomic_text',side_effect=OSError('full')):
            settings=self.open()
        self.assertTrue(settings.warning)
        self.assertEqual(self.path.read_bytes(),old)
        self.assertFalse(self.open().warning)

    def test_invalid_unknown_and_repeated_fields_require_explicit_recovery(self):
        for raw in ('{','{"schema":3}','{"schema":true,"dashboard":{}}',
                    '{"schema":2,"schema":1,"dashboard":{}}',
                    '{"schema":1,"dashboard":{"refresh":0}}'):
            self.path.write_text(raw)
            settings=self.open()
            self.assertTrue(settings.warning)
            for approved in (False,1):
                with self.assertRaises(ValueError):
                    settings.change(dict(operation='settings_defaults',revision=0,confirmed=approved))
            self.assertEqual(self.path.read_text(),raw)
            settings.change(dict(operation='settings_defaults',revision=0,confirmed=True))
            self.assertFalse(self.open().warning)
            self.assertTrue(any(p.read_text()==raw for p in
                                (self.config/'backups').glob('settings-before-*/workspace.json')))

    def test_damaged_profiles_preserved_and_startup_suppressed(self):
        original=self.config/'game-profiles.json'
        original.write_text('{"broken":')
        self.assertTrue(self.open().warning)
        self.assertFalse(self.path.exists())
        self.assertEqual(original.read_text(),'{"broken":')
        c=PortableController(config=self.config,demo=True)
        c.startup_blocked='Check configuration'
        profiles=GameProfiles(c)
        r.save_startup(self.config,True,{'enabled':True,'name':'Default'},profiles.data['profiles'])
        with patch.object(c,'scan') as scan,patch.object(c.external,'action') as external, \
                patch.object(profiles,'apply') as apply:
            self.assertFalse(c.action('startup')['ok'])
            self.assertFalse(c.action('external_startup')['ok'])
            self.assertFalse(r.startup_lighting(SimpleNamespace(controller=c,profiles=profiles))['selected'])
            scan.assert_not_called()
            external.assert_not_called()
            apply.assert_not_called()

    def test_unreadable_preferences_after_migration_are_backed_up_before_repair(self):
        self.assertFalse(self.open().warning)
        original=self.path.read_bytes()
        damage={'controls.json':b'{"setupCompleted":true,"setupCompleted":false}',
                'startup.json':b'{"initialize":1}','setup-pending':b'bad marker'}
        for name,raw in damage.items():(self.config/name).write_bytes(raw)
        s=self.open()
        self.assertTrue(s.warning)
        self.assertEqual(set(s.state()['damaged']),set(damage))
        for payload in (dict(operation='settings_defaults',confirmed=True),
                        dict(operation='settings_repair',confirmed=1),
                        dict(operation='settings_repair',confirmed=True,files=['other'])):
            with self.assertRaises(ValueError):s.change(dict(payload,revision=0))
        request=dict(operation='settings_repair',revision=0,confirmed=True)
        with patch.object(r,'_configuration_copy',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):s.change(request)
        for name,raw in damage.items():self.assertEqual((self.config/name).read_bytes(),raw)
        repaired=s.change(request)
        self.assertTrue(repaired['warning'])
        self.assertFalse(repaired['damaged'])
        self.assertFalse(self.open().warning)
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(r.read_json(self.config/'startup.json'),dict(initialize=False,openrgb=False,lcd_repair=False))
        self.assertEqual(r.read_json(self.config/'controls.json'),{'setupCompleted':False})
        self.assertEqual((self.config/'setup-pending').read_bytes(),b'1\n')
        self.assertEqual(r.read_json(self.config/'game-profiles.json'),self.profiles)
        for name,raw in damage.items():
            self.assertTrue(any(p.read_bytes()==raw for p in (self.config/'backups').glob('settings-before-*/'+name)))

    def test_repair_refuses_replaced_data_or_newer_workspace(self):
        self.open()
        controls=self.config/'controls.json'
        controls.write_bytes(b'not json')
        s=self.open()
        controls.write_text('{"syncBrightness":"0"}')
        with self.assertRaisesRegex(ValueError,'changed'):
            s.change(dict(operation='settings_repair',revision=0,confirmed=True))
        self.assertEqual(r.read_json(controls),{'syncBrightness':'0'})
        self.path.write_text('{"invalid":1}')
        s=self.open()
        self.path.write_text('{"newer":1}')
        with self.assertRaisesRegex(ValueError,'changed'):
            s.change(dict(operation='settings_defaults',revision=0,confirmed=True))
        self.assertEqual(r.read_json(self.path),{'newer':1})

    def test_ambiguous_desktop_choice_pauses_startup_and_repairs_to_disabled(self):
        self.open()
        profile=self.config/'startup-profile.json'
        before=(self.config/'game-profiles.json').read_bytes()
        bad=b'{"enabled":true,"name":"Default","desktop":"yes"}'
        profile.write_bytes(bad)
        settings=self.open()
        self.assertEqual(settings.state()['damaged'],['startup-profile.json'])
        self.assertTrue(settings.warning)
        self.assertFalse(r.startup_settings(self.config,False)['enabled'])
        settings.change(dict(operation='settings_repair',confirmed=True,revision=0))
        self.assertFalse(self.open().warning)
        self.assertEqual(r.read_json(profile),dict(enabled=False,name='Default'))
        self.assertTrue(any(p.read_bytes()==bad for p in
                            (self.config/'backups').glob('settings-before-*/startup-profile.json')))
        self.assertEqual((self.config/'game-profiles.json').read_bytes(),before)

    def test_damaged_future_profile_enters_recovery(self):
        (self.config/'game-profiles.json').write_text(json.dumps(dict(self.profiles,schema=3)))
        profiles=GameProfiles(SimpleNamespace(config=self.config,demo=False))
        self.assertTrue(profiles.recovery)
        self.assertFalse(profiles.data['enabled'])
        with self.assertRaises(ValueError):
            profiles.save(self.profiles)

    def test_reject_symlink_and_external_mutation(self):
        target=self.config/'controls.json'
        self.path.symlink_to(target)
        settings=self.open()
        self.assertTrue(settings.warning)
        with self.assertRaises(ValueError):
            settings.change(dict(operation='settings_defaults',revision=0,confirmed=True))
        self.assertEqual(json.loads(target.read_text()),self.files[target.name])
        self.path.unlink()
        settings=self.open()
        self.path.write_text('other')
        with self.assertRaises(ValueError):
            settings.change(dict(operation='settings_save',section='dashboard',value=r.dashboard_defaults(),revision=0))
        self.assertEqual(self.path.read_text(),'other')

    def test_bad_layout_and_concurrent_save_never_erase_existing_choices(self):
        settings=self.open()
        original=self.path.read_bytes()
        def save(**changes):
            return settings.change(dict(operation='settings_save',section='dashboard',
                                        value={**r.dashboard_defaults(),**changes},revision=0))
        for invalid in (dict(view=''),dict(order=['history']*4),dict(minutes=True),dict(refresh=1.0),
                        dict(approved=True)):
            with self.assertRaises(ValueError):
                save(**invalid)
            self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(save(view='compact')['revision'],1)
        with self.assertRaisesRegex(ValueError,'changed'):
            save(view='expanded')
        self.assertEqual(self.open().data['dashboard']['view'],'compact')

    def test_interrupted_backup_restore_disables_startup_before_identity_switch(self):
        startup=self.config/'startup-profile.json'
        startup.write_text(json.dumps(dict(name='Default',enabled=True)))
        gpu=self.config/'startup-gpu.json'
        gpu.write_text('{}')
        r.stage_backup(self.config,False,dict(schema=1,profiles=self.profiles,controls={},demo=False))
        original=r.ManagedRGB.atomic_json
        def interrupt(path,data):
            if path.name=='game-profiles.json':
                raise KeyboardInterrupt
            original(path,data)
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=interrupt),self.assertRaises(KeyboardInterrupt):
            r.apply_pending(self.config,False)
        self.assertFalse(r.startup_settings(self.config,False)['enabled'])
        self.assertFalse(gpu.exists())
        self.assertIn('Backup restored',r.apply_pending(self.config,False))
        self.assertEqual(r.apply_pending(self.config,False),'')
        self.assertEqual(json.loads((self.config/'game-profiles.json').read_text())['games'],{'24':'Default'})
