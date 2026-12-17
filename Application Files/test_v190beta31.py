"""Startup profile selection, one-time sequencing, and dashboard regression tests."""
import json
import shutil
import subprocess
import tempfile
import unittest
import threading
import http.client
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles,default_profile
from reliability import startup_lighting,save_startup,startup_settings
from portable import PortableController
from controller import Server, Handler

HTML=Path(__file__).with_name('interface.html').read_text()

class StartupProfileTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.c=SimpleNamespace(config=Path(tmp.name),demo=False,startup_done=False,external_startup_done=False,action=Mock(return_value={'ok':True,'sync_summary':'RGB accepted'}))
        self.p=GameProfiles(self.c)
        d=self.p.state()
        d['profiles']['Chosen']={**default_profile(),'color':'abcdef','cooling':{**default_profile()['cooling'],'preset':'quiet'}}
        d['profiles']['Game']={**default_profile(),'color':'123456'}
        d.update(enabled=True,games={'123':'Game'},desktop='Default')
        self.p.save(d)
        self.p.startup_pending=True
        self.s=SimpleNamespace(controller=self.c,profiles=self.p)
        save_startup(self.c.config,False,{'name':'Chosen','enabled':True},d['profiles'])
    def ready(self):
        self.c.startup_done=True;self.c.external_startup_done=True

    def test_wait_for_hardware_and_run_once(self):
        self.assertTrue(startup_lighting(self.s)['pending'])
        self.assertFalse(getattr(self.s,'startup_lighting_attempted',False))
        self.p.tick([]);self.p.tick([]);self.c.action.assert_not_called()
        self.ready();r=startup_lighting(self.s)
        self.assertTrue(r['selected']);self.assertEqual(r['state']['active'],'Chosen')
        self.assertEqual(r['state']['profiles']['Chosen']['cooling']['preset'],'quiet')
        self.assertFalse(self.p.startup_pending)
        self.c.action.assert_called_once_with('sync_rgb',{'color':'abcdef','brightness':100,'effect':'fixed','off':False,'rgb_only':True})
        startup_lighting(self.s);self.assertEqual(self.c.action.call_count,1)

    def test_game_auto_does_not_immediately_overwrite_startup(self):
        self.ready();startup_lighting(self.s)
        self.p.tick([]);self.p.tick([]);self.assertEqual(self.p.state()['active'],'Chosen')
        self.p.tick(['123']);self.p.tick(['123']);self.assertEqual(self.p.state()['active'],'Game')
        self.p.tick([]);self.p.tick([]);self.assertEqual(self.p.state()['active'],'Default')
        self.assertEqual(self.c.action.call_count,3)
        self.assertTrue(all(x.args[0]=='sync_rgb' and x.args[1]['rgb_only'] for x in self.c.action.call_args_list))
        # Idempotent startup queries return latest active state; they do not
        # reapply the startup profile after a game/desktop switch.
        self.assertEqual(startup_lighting(self.s)['state']['active'],'Default')
        self.assertEqual(self.c.action.call_count,3)

    def test_startup_without_automation_selects_saved_profile(self):
        d=self.p.state();d['enabled']=False;self.p.save(d);self.ready()
        r=startup_lighting(self.s)
        self.assertEqual(r['state']['active'],'Chosen')
        self.assertFalse(r['state']['enabled'])
        self.assertTrue(r['selected'])

    def test_disabled_or_deleted_startup_profile_does_not_write(self):
        for desired in (False,True):
            save_startup(self.c.config,False,{'name':'Chosen','enabled':desired},self.p.state()['profiles']) if 'Chosen' in self.p.state()['profiles'] else None
            if desired:
                d=self.p.state();del d['profiles']['Chosen'];self.p.save(d)
            self.ready();r=startup_lighting(SimpleNamespace(controller=self.c,profiles=self.p))
            self.assertFalse(r['selected']);self.c.action.assert_not_called()
            if desired:self.assertIn('no longer exists',r['message'])
        self.assertFalse(self.p.startup_pending)

    def test_partial_or_failed_lighting_still_loads_desired_dashboard(self):
        self.ready();self.c.action.side_effect=ValueError('backend unavailable')
        r=startup_lighting(self.s)
        self.assertTrue(r['selected']);self.assertFalse(r['ok'])
        self.assertEqual(r['state']['active'],'Chosen')
        self.assertIn('fans unchanged',r['state']['cooling_status'])
        self.assertIsNone(r['state']['lighting_dashboard'])
        self.assertFalse(self.p.startup_pending)

    def test_startup_after_actual_demo_initialisation_over_http(self):
        with tempfile.TemporaryDirectory() as folder:
            c=PortableController(config=folder,demo=True);p=GameProfiles(c);p.startup_pending=True
            d=p.state();d['profiles']['Chosen']={**default_profile(),'color':'123456'};p.save(d)
            save_startup(folder,True,{'name':'Chosen','enabled':True},d['profiles'])
            server=Server(('127.0.0.1',0),Handler);server.controller=c;server.profiles=p;server.token='test-token'
            thread=threading.Thread(target=server.serve_forever);thread.start()
            def post(path,data):
                conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                try:
                    conn.request('POST',path,json.dumps(data),{'Content-Type':'application/json','X-Controller-Token':'test-token','Origin':f'http://127.0.0.1:{server.server_port}'})
                    response=conn.getresponse();self.assertEqual(response.status,200);return json.loads(response.read())
                finally:conn.close()
            try:
                post('/api/action',{'action':'startup'})
                self.assertFalse(getattr(server,'startup_lighting_attempted',False))
                post('/api/action',{'action':'external_startup'})
                self.assertEqual(p.state()['active'],'Chosen')
                self.assertEqual(c.profile['sync']['colors'],['123456'])
                prev=p.state()['switch_revision']
                r=post('/api/reliability',{'operation':'startup_apply'})
                self.assertEqual(r['state']['active'],'Chosen');self.assertEqual(p.state()['switch_revision'],prev)
            finally:server.shutdown();thread.join();server.server_close()

    def test_ui_startup_loads_profile_even_if_automation_disabled(self):
        if not shutil.which('node'):self.skipTest('Node required')
        stage=HTML[HTML.index('function stageAutomaticProfile('):HTML.index('function renderGameProfiles(')]
        load=HTML[HTML.index('async function runStartupLighting('):HTML.index("$('backupCreate').onclick")]
        js='''const assert=require('assert');const els={gameProfileSelect:{value:'Default'},startupProfileStatus:{textContent:''},profileCoolingStatus:{}};const $=id=>els[id]??={};let controlPrefsReady=true,gameState={},gameProfilesLoaded=false,lastSeenSwitchRevision=0;const staged=[];function updateProfileSelection(){}function stageDashboardProfile(p,auto){staged.push(p.cooling.preset);assert.equal(auto,true)}function applyDashboardLightingResult(){}function renderGameProfiles(){}function addNotification(){};async function api(){return {message:'Startup selected',selected:true,ok:true,state:{active:'Chosen',enabled:false,switch_revision:1,profiles:{Chosen:{cooling:{preset:'quiet'}}},cooling_status:'fans unchanged'}}}
        '''+stage+load+'''(async()=>{await runStartupLighting();assert.equal(els.gameProfileSelect.value,'Chosen');assert.deepEqual(staged,['quiet']);assert.equal(els.profileCoolingStatus.textContent,'fans unchanged');})().catch(e=>{console.error(e);process.exit(1)})'''
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)

    def test_selecting_startup_profile_autosaves_explicit_opt_in(self):
        if not shutil.which('node'):self.skipTest('Node required')
        fn=HTML[HTML.index('function saveStartupPreference('):HTML.index('async function runStartupLighting(')]
        js='''const assert=require('assert');const els={startupProfileName:{value:'Chosen'},startupProfileEnabled:{checked:false},startupProfileStatus:{},startupProfileSave:{}};const $=id=>els[id];let startupSaveQueue=Promise.resolve(),startupSavePending=0,startupSettingNames=['Default','Chosen'];let calls=[];async function api(path,data){calls.push(data.settings);}
        '''+fn+'''(async()=>{els.startupProfileName.onchange();await startupSaveQueue;assert.deepEqual(calls,[{name:'Chosen',enabled:true}]);els.startupProfileEnabled.checked=false;els.startupProfileEnabled.onchange();await startupSaveQueue;assert.deepEqual(calls[1],{name:'Chosen',enabled:false});})().catch(e=>{console.error(e);process.exit(1)})'''
        r=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
