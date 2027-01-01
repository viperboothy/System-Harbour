"""A6 detector behaviour on explicit fixture observations. No process or device scans."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch

import game_profiles as g
import maintenance
import portable
import reliability


class Extended(TestCase):
    def setUp(self):
        home=TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root=Path(home.name)
        self.c=portable.PortableController(config=self.root,demo=True)
        self.c.action('startup')
        self.readings=self.c.live_readings()
        self.snapshot=Mock(return_value=self.readings)
        self.p=g.GameProfiles(self.c,self.snapshot)
        self.p.save(dict(profiles={n:g.default_profile() for n in ('Default','Game','Other','Resume','Modes','USB')},
                         games={'10':'Game','25':'Other'},applications={'exe:/games/one':'Game','exe:/editor':'Other'},
                         desktop='Default',enabled=True))
        self.c.action=Mock(wraps=self.c.action)

    def rules(self,**rules):
        return self.p.automation_edit(dict(operation='edit_rules',rules=rules,revision=self.p.revision))

    def test_profile_revision_must_be_exact_when_supplied(self):
        self.assertEqual(self.p.revision,1)
        original=self.p.path.read_bytes()
        state={**self.p.state(),'enabled':False}
        for revision in (True,1.0,'1',0,2):
            with self.subTest(revision=revision), self.assertRaisesRegex(ValueError,'Refresh'):
                self.p.save({**state,'profile_revision':revision},expected_revision=revision)
            self.assertEqual(self.p.path.read_bytes(),original)
        self.assertTrue(self.p.state()['enabled'])
        self.c.action.assert_not_called()
        self.assertFalse(self.p.save(state,expected_revision=1)['enabled'])
        with self.assertRaisesRegex(ValueError,'Refresh'):
            self.p.save(state,expected_revision=state['profile_revision'])
        state.pop('profile_revision')
        self.assertTrue(self.p.save({**state,'enabled':True})['enabled'])

    def step(self,ids=(),apps=(),samples=2):
        for _ in range(samples):
            self.p.tick(ids,apps)
        return self.p.state()

    def test_environment_hint_is_exact(self):
        for env in ({},{'XDG_CURRENT_DESKTOP':'notgamescope'},{'GAMESCOPE_WAYLAND_DISPLAY':'wayland-1'}):
            self.assertFalse(g.gamescope_session(env))
        self.assertTrue(g.gamescope_session({'XDG_SESSION_DESKTOP':'Gamescope'}))

    def test_setup_or_recovery_and_shutdown_pause_direct_and_scheduled_switches(self):
        for attr,value,clear in (('startup_blocked','Review settings',''),('setup_pending',True,False)):
            setattr(self.c,attr,value)
            with self.assertRaises(ValueError):self.p.apply('Game',automatic=True)
            self.assertIsNone(self.step(['10'])['active'])
            setattr(self.c,attr,clear)
        self.p.close()
        with self.assertRaises(ValueError):self.p.apply('Game',automatic=True)
        self.assertIsNone(self.step(['10'])['active'])
        self.c.action.assert_not_called()

    def test_optional_timeout_reported_without_replay_or_cooling(self):
        self.c.action.side_effect=g.subprocess.TimeoutExpired('fixture',1)
        status=self.step(['10'],samples=4)
        self.assertEqual(status['active'],'Game')
        self.assertIn('unavailable',status['status'])
        self.c.action.assert_called_once()
        self.assertEqual(self.c.action.call_args.args[0],'sync_rgb')
        self.assertTrue(self.c.action.call_args.args[1]['rgb_only'])

    def test_resume_game_hold_and_session_precedence(self):
        with patch.object(g,'sleep_time',return_value=1) as gap,patch.object(g,'gamescope_session',return_value=True):
            self.rules(gamescope='Modes',resume='Resume',nonsteam=['exe:/games/one'])
            self.assertIsNone(self.step(samples=1)['active'])
            self.assertEqual(self.step()['active'],'Modes')
            gap.return_value=5
            self.assertEqual(self.step()['trigger'],'resume')
            self.assertEqual(self.step(apps=['exe:/games/one'])['trigger'],'nonsteam')
            info=self.step(['10','25'])
            self.assertEqual(info['active'],'Game')
            self.assertIn('Multiple',info['status'])
            self.assertIsNone(info['decision'])
            self.assertEqual(self.step(['25'])['trigger'],'game')
            self.p.set_hold('Other')
            gap.return_value=90
            self.assertEqual(self.step(['10'])['active'],'Other')
            self.p.resume()
            self.assertEqual(self.step()['active'],'Modes')
        self.assertTrue(self.c.action.called)
        for call in self.c.action.call_args_list:
            self.assertIn(call.args[0],('sync_rgb','apply'))
            if call.args[0]=='sync_rgb':
                self.assertTrue(call.args[1]['rgb_only'])
            else:
                self.assertEqual(call.args[1]['target'],'sync')

    def test_fresh_selected_readings_only(self):
        devices=self.p.connections()
        self.assertTrue(devices)
        key=next(iter(devices))
        self.rules(devices={key:'USB'})
        self.assertEqual(self.step()['active'],'USB')
        self.snapshot.return_value={'busy':True,'stale':True}
        self.assertEqual(self.step()['active'],'USB')
        self.assertIn('unavailable',self.p.detection_reason)
        self.assertEqual(self.step(['10'])['active'],'Game')
        self.assertEqual([c.args[0] for c in self.c.action.call_args_list],['sync_rgb','apply']*2)
        with self.assertRaisesRegex(ValueError,'fresh readings'):
            self.rules(devices={key:'Other'})
        self.snapshot.return_value={'readings':{}}
        self.assertEqual(self.step()['active'],'Default')
        self.snapshot.return_value=self.readings
        with patch('game_profiles.time.time',return_value=10**12):
            self.assertIsNone(self.p.connections())
        self.c.devices.extend(list(self.c.devices))
        self.assertFalse(self.p.connections())

    def test_rename_and_delete_keep_rules_honest(self):
        self.rules(resume='Other',gamescope='Other',nonsteam=['exe:/editor'])
        with patch.object(g,'gamescope_session',return_value=True):
            self.step()
            before=self.c.action.call_count
            self.p.organise('rename','Other','New',self.p.revision)
            self.assertEqual(self.step()['automation']['gamescope'],'New')
            self.assertEqual(self.p.active,'New')
            self.assertEqual(self.c.action.call_count,before)
            data=self.p.state()
            del data['profiles']['New'],data['games']['25'],data['applications']['exe:/editor']
            self.assertNotIn('automation',self.p.save(data))

    def test_rules_validate_and_ordinary_saves_do_not_inject_or_drop(self):
        self.rules(gamescope='Modes')
        self.p.save({**self.p.state(),'automation':{'resume':'Other'}})
        self.assertEqual(self.p.state()['automation'],{'gamescope':'Modes'})
        for bad in [dict(startup='Game'),dict(resume='Absent'),dict(nonsteam=['exe:/no']),
                    dict(launchers=['exe:/editor']),dict(launchers=['exe:/../bad']),
                    dict(devices={'usb:1':'Game'}),dict(devices={'liquidctl-'+'0'*32:'Game'}),
                    dict(cooling=True)]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.rules(**bad)
        self.c.action.assert_not_called()

    def test_local_schedule_outranks_session_not_game(self):
        self.rules(gamescope='Modes')
        with patch.object(g,'scheduled_profile',return_value='Other'),patch.object(g,'gamescope_session',return_value=True):
            self.assertEqual(self.step()['trigger'],'schedule')
            self.assertEqual(self.step(['10'])['active'],'Game')
            self.assertEqual(self.step()['active'],'Other')

    def test_examples_are_unused_copies_and_never_enable_cooling_or_displays(self):
        other=self.p.data['profiles']['Default']
        for example,(rgb,lcd,template,effect,usage,preference) in g.EXAMPLES.items():
            params=dict(operation='add_example',name=example,example=example,revision=self.p.revision)
            result=self.p.automation_edit(params)
            with self.assertRaises(ValueError):self.p.automation_edit(params)
            with self.assertRaises(ValueError):self.p.automation_edit({**params,'revision':self.p.revision})
            profile=result['profiles'][example]
            self.assertEqual((profile['brightness'],profile['off'],profile['effect']),(rgb,rgb==0,effect))
            self.assertEqual(profile['presentation'],dict(brightness=lcd,template=template,monitoring=usage))
            self.assertIs(profile['brightnessEnabled'],False)
            self.assertIs(profile['displayEnabled'],False)
            self.assertNotIn('display',profile)
            self.assertEqual(profile['cooling']['preset'],preference)
            self.assertFalse(any(profile['cooling'][k] for k in ('gpu','caseFans','radiator')))
        self.assertEqual(other,self.p.data['profiles']['Default'])
        self.c.action.assert_not_called()
        self.assertIn('presentation',g.GameProfiles(self.c).state()['profiles']['Desktop'])
        data=self.p.state()
        del data['profiles']['Desktop']['presentation']
        self.assertIn('presentation',self.p.save(data)['profiles']['Desktop'])
        self.p.automation_edit(dict(operation='edit_presentation',revision=self.p.revision,name='Desktop',presentation=None))
        self.assertNotIn('presentation',self.p.state()['profiles']['Desktop'])

    def test_extended_writer_rollback_guard_for_profiles_and_restore(self):
        for extension in ['presentation','automation']:
            data=self.p.state()
            if extension=='presentation':data['profiles']['Other']=g.example_profile('Cinema')
            else:data['automation']={'gamescope':'Game'}
            for filename in ('game-profiles.json','pending-restore.json'):
                path=self.root/filename
                pending=dict(schema=1,demo=False,profiles=data,controls={})
                path.write_text(json.dumps(data if filename.startswith('game') else pending))
                with self.subTest(extension=extension,filename=filename),self.assertRaisesRegex(ValueError,'2.0 automation'):
                    maintenance.check_profile_compatibility(self.root,'1.9.0-beta.44')
                maintenance.check_profile_compatibility(self.root,'2.0.0-beta.1')
                path.unlink()
            backup=reliability.validate_backup(dict(schema=1,demo=True,profiles=data,controls={}),True)
            self.assertFalse(backup['profiles']['enabled'])

    def test_comparisons_distinguish_games_with_a_shared_profile_and_exclude_overlaps(self):
        self.rules(nonsteam=['exe:/games/one'])
        first=self.step(['10'])['decision']['game_ref']
        second=self.step(apps=['exe:/games/one'])['decision']['game_ref']
        self.assertNotEqual(first,second)
        self.assertRegex(second,'^[0-9a-f]{32}$')
        self.assertNotIn('game_ref',self.step(['10'],['exe:/games/one'])['decision'])
        self.assertNotIn('game_ref',self.step(apps=['exe:/editor'])['decision'])
        self.assertEqual(self.step(['10'])['decision']['game_ref'],first)

    def test_exact_launcher_exclusion_without_children(self):
        for pid,exe in [('12','/games/client'),('13','/games/playing')]:
            child=self.root/pid;child.mkdir()
            (child/'environ').write_bytes(b'SteamAppId=25\0')
            (child/'exe').symlink_to(exe)
        self.assertEqual(g.running_games(self.root,ignored=['exe:/games/client']),{'25'})
        self.assertEqual(g.running_games(self.root,pid=12,ignored=['exe:/games/client']),set())
        self.assertEqual(g.running_games(self.root,pid=12),{'25'})

    def test_stale_unrelated_device_cannot_suppress_a_good_assignment(self):
        devices=self.p.connections()
        kraken=self.readings['readings']['nzxt-kraken']['device']
        key=next(k for k,v in devices.items() if v==kraken)
        other=next(k for k in devices if k!=key)
        self.rules(devices={key:'USB'})
        self.readings['readings']['nzxt-fan-hub']['ok']=False
        self.assertEqual(self.p.connections(),{key:kraken})
        self.assertIsNone(self.p.connections({key,other}))
        self.assertEqual(self.step()['active'],'USB')
        self.readings['readings']['nzxt-kraken']['device']='Different'
        self.assertIsNone(self.p.connections({key}))
        self.assertEqual(self.step()['active'],'USB')
        self.assertIn('unavailable',self.p.detection_reason)

    def test_wake_consumed_even_during_overlap(self):
        with patch.object(g,'sleep_time',return_value=1) as gap:
            self.rules(resume='Resume')
            gap.return_value=55
            self.assertIsNone(self.step(['10','25'])['decision'])
            self.assertEqual(self.step()['active'],'Default')


class AutomationUI(TestCase):
    def test_edits_remain_pinned_and_refresh_only_uses_active_presentation(self):
        from test_dashboard20 import HTML,check_js,shutil
        if not shutil.which('node'):self.skipTest('Node required')
        code=HTML.split('/* Begin automation */')[1].split('let profilePinned=')[0]
        stage='function stageAutomaticProfile'+HTML.split('function stageAutomaticProfile')[1].split('function renderGameProfiles')[0]
        check_js("""
let profilePinned=true,controlPrefsReady=true,lastSeenSwitchRevision=0,busy=false,staged='';
const lcdDraftFields=new Set(),el={profileEditor:{hidden:true},lcdFile:{files:[]},gameProfileSelect:{value:'Editing'},liveInterval:{value:'2000'},profileCoolingStatus:{}};
const $=id=>el[id],selectedProfileName=()=>$('gameProfileSelect').value;
const gameState={active:'Running',enabled:true,switch_revision:3,profiles:{Running:{presentation:{monitoring:'reduced'}},Editing:{presentation:{monitoring:'detailed'}}},
 decision:{target:'Running',trigger:'nonsteam',reason:'The game is open'},debounce_samples:2,lighting_report:{accepted:1,failed:1,skipped:2,targets:[{target:'DIMM',state:'failed',reason:'missing'}]}};
function stageDashboardProfile(){staged=selectedProfileName();}
function applyDashboardLightingResult(){}
function updateProfileSelection(){}
stageAutomaticProfile(gameState);
assert.equal(staged,'');assert.equal(selectedProfileName(),'Editing');
assert.equal(viewRefresh(),5000);
const info=switchSummary(gameState,selectedProfileName());assert.match(info.heading,/Running.*Editing/);
assert.match(info.why,/Non-Steam game.*The game is open/);
assert.match(info.detail,/1 accepted, 2 skipped, 1 failed/);assert.match(info.targets,/DIMM.*missing/);
profilePinned=false;el.profileEditor.hidden=false;assert.ok(keepProfileDraft(gameState));
el.profileEditor.hidden=true;el.lcdFile.files=['draft'];assert.ok(keepProfileDraft(gameState));
el.lcdFile.files=[];lcdDraftFields.add('mode');assert.ok(keepProfileDraft(gameState));lcdDraftFields.clear();
stageAutomaticProfile(gameState,true);assert.equal(staged,'Running');
gameState.active='Editing';assert.equal(viewRefresh(),1000);gameState.active=null;assert.equal(viewRefresh(),2000);
""",code+stage)

    def test_layout_links_follow_user_changes_without_overwriting(self):
        from test_dashboard20 import HTML,check_js,shutil
        if not shutil.which('node'):self.skipTest('Node required')
        code='async function relinkScreenDesign'+HTML.split('async function relinkScreenDesign')[1].split('function screenList')[0]
        check_js("""
let screenSaving=false,screenLibrary={links:{First:'Clock',Other:'CPU'}};
function screenList(){}
async function saveWorkspace(section,next){assert.equal(section,'display');return next;}
(async()=>{
 const status={textContent:''};
 await relinkScreenDesign('duplicate','First','Copy',status);
 await relinkScreenDesign('rename','Copy','New',status);
 await relinkScreenDesign('delete','First',null,status);
 assert.deepEqual(screenLibrary.links,{Other:'CPU',New:'Clock'});
 await relinkScreenDesign('rename','New','Other',status);
 assert.deepEqual(screenLibrary.links,{Other:'CPU',New:'Clock'});assert.match(status.textContent,/unchanged/);
})().catch(e=>{console.error(e);process.exitCode=1;});
""",code)
