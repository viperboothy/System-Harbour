"""Isolated profile persistence, command dispatch and recovery regressions."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from game_profiles import GameProfiles, default_profile
from reliability import (apply_pending, local_backups, save_startup, stage_backup,
                         startup_lighting, startup_settings, write_backup)


class Profiles40(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.c=SimpleNamespace(config=self.root,demo=True,startup_done=True,external_startup_done=True,
                               action=Mock(return_value={'ok':True,'sync_summary':'accepted'}),
                               profile_screen=Mock(return_value={'brightness':('accepted','')}))
        self.p=GameProfiles(self.c)
        self.server=SimpleNamespace(controller=self.c,profiles=self.p)
        self.d=self.p.state()
        self.d.update(enabled=True,auto_brightness=True,desktop='Home',games={'20':'Race','30':'Other'})
        self.d['profiles'].update(Home=default_profile(),Race=default_profile(),Other=default_profile())
        self.p.save(self.d)
        self.c.selected={'nzxt-kraken':'Mock pump'}
        self.c.kraken_initialized=True
        self.c.read_saved_lcd=lambda:None
        self.p.patch_dashboard('Race',{'capture_display':100})

    def arrive(self,*ids):
        for _ in range(2): self.p.tick(ids)

    def test_corruption_blocks_saves_and_startup_then_explicit_salvage(self):
        save_startup(self.root,True,{'name':'Home','enabled':True},self.d['profiles'])
        damaged=json.loads(self.p.path.read_text())
        damaged['profiles']['Other']['brightness']=101
        damaged['applications']={'exe:/test':'Other','exe:/valid':'Home'}
        raw=json.dumps(damaged).encode()
        self.p.path.write_bytes(raw)
        p=self.server.profiles=GameProfiles(self.c)
        self.assertEqual(p.state()['recovery'],{'invalid':['Other'],'valid':3})
        self.assertFalse(p.data['enabled'])
        self.assertFalse(startup_lighting(self.server)['selected'])
        for op in (lambda:p.save(self.d),lambda:p.patch_dashboard('Default',{'lighting':{'off':True}}),
                   lambda:p.apply('Default'),lambda:p.recover(False)):
            with self.assertRaises(ValueError): op()
        self.assertEqual(p.path.read_bytes(),raw)
        p.recover(True)
        archived=next((self.root/'demo-backups').glob('original-profiles-*.json'))
        self.assertEqual(archived.read_bytes(),raw)
        self.assertEqual(archived.stat().st_mode&0o777,0o600)
        self.assertFalse(startup_settings(self.root,True)['enabled'])
        restored=GameProfiles(self.c)
        self.assertIsNone(restored.recovery)
        self.assertEqual(restored.data['games'],{'20':'Race'})
        self.assertEqual(restored.data['applications'],{'exe:/valid':'Home'})
        self.assertEqual(restored.data['profiles']['Race']['display']['brightness'],100)
        self.assertFalse(restored.data['auto_brightness'])
        self.c.action.assert_not_called()

    def test_duplicate_names_are_preserved_byte_for_byte_during_restore(self):
        backup=write_backup(self.root,True,self.p.data,{})
        raw=b'{"profiles":{"A":null,"A":{"effect":"fixed","off":true,"brightness":0,"color":"aaaabb"}},"games":{},"enabled":false}'
        self.p.path.write_bytes(raw)
        self.assertTrue(GameProfiles(self.c).recovery)
        stage_backup(self.root,True,json.loads(backup.read_text()))
        apply_pending(self.root,True)
        self.assertEqual(next((self.root/'demo-backups').glob('original-profiles-*')).read_bytes(),raw)

    def test_invalid_json_backup_restore_preserves_original(self):
        backup=write_backup(self.root,True,self.p.data,{})
        self.p.path.write_bytes(b'{"broken":')
        damaged=GameProfiles(self.c)
        with self.assertRaises(ValueError): damaged.recover(True)
        stage_backup(self.root,True,json.loads(backup.read_text()))
        self.assertIn('Damaged profiles',apply_pending(self.root,True))
        self.assertIn('Race',GameProfiles(self.c).data['profiles'])
        self.assertEqual(next((self.root/'demo-backups').glob('original-profiles-*')).read_bytes(),b'{"broken":')

    def test_file_replacement_symlink_and_stale_client_blocked(self):
        with self.assertRaisesRegex(ValueError,'Refresh'):
            self.p.save(self.d,expected_revision=0)
        self.p.path.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'changed on disk'):
            self.p.save(self.d)
        original=self.root/'other.json'
        self.p.path.rename(original)
        self.p.path.symlink_to(original)
        p=GameProfiles(self.c)
        self.assertTrue(p.recovery)
        with self.assertRaises(ValueError): p.save(self.d)
        self.assertEqual(original.read_bytes(),b'{}')

    def test_inactive_edit_does_not_replay_lighting_or_cancel_screen(self):
        self.arrive('20')
        before=self.p.state()
        for manual in (False,True):
            if manual:
                self.p.apply('Home')
                before=self.p.state()
            d=self.p.state()
            d['profiles']['Other']['off']=not d['profiles']['Other']['off']
            self.p.save(d)
            self.arrive('20')
            for key in ('events','active','trigger','display_status','status','switch_revision'):
                self.assertEqual(self.p.state()[key],before[key])
        self.assertEqual(self.c.action.call_count,2)
        self.assertEqual(self.c.profile_screen.call_count,1)
        self.assertTrue(self.c.action.call_args.args[1]['rgb_only'])

    def test_inactive_save_preserves_outstanding_retry(self):
        self.c.profile_screen.side_effect=[{'brightness':('busy','Busy')},{'brightness':('accepted','')}]
        self.arrive('20')
        d=self.p.state()
        d['profiles']['Other']['color']='123456'
        self.p.save(d)
        self.p.tick(['20'])
        self.assertEqual(self.p.display_status['state'],'accepted')
        self.assertEqual(self.p.display_status['retries'],1)
        self.assertEqual(self.c.action.call_count,1)

    def test_overlap_resolves_without_replaying_commands(self):
        self.arrive('20')
        self.arrive('20','30')
        self.assertIn('Multiple',self.p.status)
        self.arrive('20')
        self.assertNotIn('Multiple',self.p.status)
        self.assertEqual(self.c.action.call_count,1)
        self.assertEqual(self.c.profile_screen.call_count,1)

    def test_startup_desktop_follows_current_selection(self):
        save_startup(self.root,True,{'name':'Home','desktop':True,'enabled':True},self.d['profiles'])
        self.p.save({**self.p.state(),'desktop':'Other'})
        self.p.startup_pending=True
        self.assertEqual(startup_lighting(self.server)['name'],'Other')
        self.arrive()
        self.assertEqual(self.p.trigger,'startup')
        self.assertEqual(self.c.action.call_count,1)

    def test_manual_hold_and_explicit_resume(self):
        self.arrive('20')
        self.p.apply('Other')
        self.p.set_hold('Other')
        self.arrive()
        self.assertEqual(self.p.active,'Other')
        self.p.resume()
        self.p.tick([])
        self.assertEqual(self.p.active,'Other')
        self.p.tick([])
        self.assertEqual(self.p.active,'Home')
        self.assertIsNone(self.p.hold)

    def test_timed_hold_expires_and_observes_debounce(self):
        self.arrive('20')
        with patch('game_profiles.time.time',return_value=100) as clock:
            for value in (99,100,True,86401+100):
                with self.assertRaises(ValueError): self.p.set_hold('Race',value)
            self.p.set_hold('Race',200)
            self.arrive()
            self.assertEqual(self.p.active,'Race')
            clock.return_value=200
            self.arrive()
            self.assertEqual(self.p.active,'Home')

    def test_first_device_edit_backs_up_then_merges_without_losing_unknown_targets(self):
        for device in ('ram1','absent'):
            self.p.patch_dashboard('Race',{'individualLighting':{'sdk:'+device:{'policy':'leave'}}})
        backups=local_backups(self.root,True)
        self.assertEqual(len(backups),1)
        old=json.loads((self.root/'demo-backups'/backups[0]['name']).read_text())
        self.assertNotIn('individualLighting',old['profiles']['profiles']['Race'])
        self.p.save(self.d)
        self.p=GameProfiles(self.c)
        self.arrive('20')
        devices=self.c.action.call_args.args[1]['individualLighting']
        self.assertEqual(set(devices),{'sdk:ram1','sdk:absent'})
        self.assertEqual(self.p.state()['profiles']['Race']['display']['brightness'],100)

    def test_partial_success_survives_event_history(self):
        from beta_features import lighting_report
        report=lighting_report([{'target':'Port 1','state':'accepted'},
                                {'target':'Port 2','state':'skipped','reason':'Unavailable'}])
        self.c.action.return_value={'ok':True,'lighting_report':report}
        self.arrive('20')
        self.assertEqual(self.p.events[0]['lighting'],'partial')
        self.assertEqual(self.p.events[0]['lighting_report']['skipped'],1)
        self.assertEqual(self.p.state()['lighting_report'],report)
        self.assertIn('partly applied',self.p.status)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_anonymous_copy_drops_device_identities_and_reasons(self):
        html=Path(__file__).with_name('interface.html').read_text()
        logic=html[html.index('function screenEventLines('):html.index('let displayedRevision')]
        subprocess.run(['node','-e',logic+"""
const assert=require('assert');
const event={time:1,target:'Private',trigger:'manual',lighting:'partial',lighting_report:{
 accepted:1,failed:1,targets:[{target:'secret',state:'failed',reason:'/user'}]}};
const report=screenEventLines([event],true)[0];
assert.match(report,/1 accepted, 0 skipped, 1 failed/);
assert.doesNotMatch(report,/private|secret|user/i);
assert.match(screenEventLines([event],false)[0],/secret failed/);
"""],check=True,timeout=10)
