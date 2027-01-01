"""Real controller request handling over byte buffers. No socket, GUI or device access."""
import io
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import app_updates
import controller
import game_profiles
import reliability
from beta_features import ThermalLighting
from desktop_preferences import DesktopPreferences
from portable import PortableController
from rgb_install import DriverPreparation


class Stream:
    def __init__(self,raw):
        self.request=io.BytesIO(raw)
        self.output=bytearray()
        self.timeout=None

    def settimeout(self,value):self.timeout=value
    def gettimeout(self):return self.timeout
    def makefile(self,mode,*args):return self.request
    def sendall(self,data):self.output.extend(data)


class Handler(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.c=c=PortableController(config=self.root,demo=True)
        self.closed=threading.Event()
        monitor=SimpleNamespace(sample_count=0,snapshot=c.live_readings)
        self.s=SimpleNamespace(server_port=9000,token='fixture',controller=c,
            profiles=game_profiles.GameProfiles(c),monitor=monitor,updates=app_updates.Updates(),
            desktop=DesktopPreferences(c.config,True),driver_preparation=DriverPreparation(),
            workspace=reliability.WorkspaceSettings(c.config,True),
            thermal_lighting=ThermalLighting(),shutdown=self.closed.set)
        self.addCleanup(self.s.profiles.close)
        self.addCleanup(c.lights.finish_identify)
        self.addCleanup(c.finish_lcd_test)

    def send(self,path,data=None,expected=200,*,token='fixture',origin='http://127.0.0.1:9000',
             host='127.0.0.1:9000',extra=()):
        method='GET' if data is None else 'POST'
        body=b'' if data is None else data if isinstance(data,bytes) else json.dumps(data).encode()
        headers=[f'{method} {path} HTTP/1.1','Host: '+host,'Connection: close']
        if token is not None:headers.append('X-Controller-Token: '+token)
        if data is not None:
            headers+=['Content-Type: application/json','Content-Length: '+str(len(body))]
            if origin is not None:headers.append('Origin: '+origin)
        headers.extend(extra)
        stream=Stream(('\r\n'.join(headers)+'\r\n\r\n').encode('latin-1')+body)
        controller.Handler(stream,('127.0.0.1',9001),self.s)
        meta,raw=bytes(stream.output).split(b'\r\n\r\n',1)
        self.assertEqual(int(meta.split()[1]),expected,raw[:160])
        self.assertIn(b'Cache-Control: no-store',meta)
        self.assertIn(b"frame-ancestors 'none'",meta)
        self.assertIn(b'Content-Length: '+str(len(raw)).encode(),meta)
        self.assertIsNone(stream.timeout)
        self.assertEqual(self.s.updates.requests,0)
        return raw if b'text/html' in meta else json.loads(raw)

    def test_state_history_and_version_are_private(self):
        page=self.send('/')
        self.assertIn(b'System Harbour',page)
        self.send('/',expected=403,host='example.invalid')
        for path in ['state','version-changes','workspace','live','gpu','telemetry','profile-status',
                     'profiles','cooling-tools/status','desktop','reliability','validation-history']:
            with self.subTest(path=path):self.send('/api/'+path,expected=404,token=None)
        self.assertEqual(self.send('/api/version-changes')['version'],app_updates.VERSION)
        self.assertTrue(self.send('/api/state')['demo'])

    def test_invalid_commands_do_not_enter_controller(self):
        with patch.object(self.c,'action') as action:
            for extra in [['Transfer-Encoding: chunked'],['Content-Length: 2'],['Content-Type: text/plain']]:
                self.send('/api/action',b'{}',400,extra=extra)
            for kw in [dict(token=None),dict(token='other'),dict(token='é'),dict(origin=None),
                       dict(origin='https://example.invalid'),dict(extra=['X-Controller-Token: fixture'])]:
                self.send('/api/action',dict(action='startup'),403,**kw)
            for raw in [b'{"value":NaN}',b'{"value":1e400}',b'{',b'[]',b'{"action":"status","action":"startup"}',
                        b'{"action":"startup","settings":{"confirmed":false,"confirmed":true}}']:
                self.send('/api/action',raw,400)
            action.assert_not_called()

    def test_legacy_save_omits_revision_but_supplied_revision_must_be_integer(self):
        p=self.s.profiles
        d=p.state()
        self.assertEqual(d.pop('profile_revision'),0)
        for value in (False,0.0,'0',None):
            with self.subTest(value=value):
                self.send('/api/profiles',dict(operation='save',state={**d,'profile_revision':value}),400)
                self.assertFalse(p.path.exists())
        self.send('/api/profiles',dict(operation='save',state=d))
        self.assertEqual(p.revision,1)
        self.assertTrue(p.path.is_file())

    def test_demo_startup_is_idempotent_and_profile_keeps_controls_separate(self):
        p=self.s.profiles
        p.startup_pending=True
        d=p.state()
        d['profiles']['Chosen']={**game_profiles.default_profile(),'color':'123456'}
        self.send('/api/profiles',dict(operation='save',state=d))
        self.send('/api/reliability',dict(operation='startup_save',settings=dict(name='Chosen',enabled=True)))
        self.send('/api/action',dict(action='startup'))
        self.assertFalse(getattr(self.s,'startup_lighting_attempted',False))
        self.send('/api/action',dict(action='external_startup'))
        self.assertEqual(p.state()['active'],'Chosen')
        self.assertEqual(self.c.profile['sync']['colors'],['123456'])
        revision=p.state()['switch_revision']
        result=self.send('/api/reliability',dict(operation='startup_apply'))
        self.assertEqual(result['state']['switch_revision'],revision)
        self.assertEqual(self.send('/api/live')['readings']['nzxt-kraken']['values']['pump'],2100)
        self.send('/api/profiles',dict(operation='save',state=d),400)
        self.send('/api/action',dict(action='quit'))
        self.assertTrue(self.closed.wait(1))

    def test_shared_telemetry_pausing_and_unavailable_host(self):
        monitor=controller.LiveMonitor(self.c,.05)
        self.addCleanup(monitor.close)
        self.s.monitor=monitor
        self.send('/api/monitor',dict(enabled=False),403,token=None)
        self.assertTrue(monitor.enabled)
        self.send('/api/monitor',dict(enabled=False))
        self.assertFalse(monitor.enabled)
        self.assertTrue(self.send('/api/live')['stale'])
        self.s.host_reader=Mock()
        self.s.host_reader.snapshot.return_value=None
        self.assertTrue(self.send('/api/telemetry')['stale'])
        self.s.host_reader.snapshot.assert_called_once_with(fresh=False)
        self.send('/api/gpu',expected=503)
        self.s.host_reader.snapshot.assert_called_with(fresh=True)
        self.s.host_reader.snapshot.return_value=controller.host_readings(self.s)
        data=self.send('/api/telemetry')
        self.assertTrue(data['demo'])
        self.assertEqual(data['profiles']['profiles'],self.s.profiles.state()['profiles'])
        self.assertEqual(data['gpu_devices'][0]['features'],{'monitoring':'monitoring only'})
        self.assertEqual(data['monitor_samples'],monitor.sample_count)

    def test_telemetry_only_omits_known_library_and_refreshes_on_edits_or_events(self):
        def get(*headers):
            return self.send('/api/telemetry',extra=headers)['profiles']
        def reference(frame):
            return 'X-Harbour-Library: '+frame['library_revision']
        p=self.s.profiles
        first=get()
        known=reference(first)
        for headers in [(),(known,known),('X-Harbour-Library: invalid',)]:
            self.assertEqual(get(*headers)['profiles'],first['profiles'])
        p.status='New status'
        frame=get(known)
        self.assertEqual(frame['status'],p.status)
        self.assertIn('hold',frame)
        self.assertIn('decision',frame)
        for key in ('profiles','games','applications','events'):
            self.assertNotIn(key,frame)
        first['profiles']['Edited']=game_profiles.default_profile()
        p.save(first)
        changed=get(known)
        self.assertIn('Edited',changed['profiles'])
        self.assertNotEqual(reference(changed),known)
        p._event('unchanged',report={'targets':[{'result':'skipped'}]})
        event=get(reference(changed))
        self.assertEqual(len(event['events']),1)
        self.assertNotIn('events',get(reference(event)))
        local=p.state()
        local['events'][0]['lighting_report']['targets'][0]['result']='modified'
        local['profiles']['Edited']['cooling']['preset']='modified'
        self.assertEqual(get()['events'],event['events'])
        self.assertEqual(get()['profiles'],event['profiles'])

    def test_status_never_triggers_a_board_scan(self):
        with (patch.object(self.c,'demo',False),
              patch('cooling_tools.motherboard_channels',return_value=[dict(id='board')]) as channels,
              patch('cooling_tools.motherboard_temperatures',return_value=[dict(temp=31)]) as temps):
            self.assertIn('radiator',self.send('/api/cooling-tools/status'))
            channels.assert_not_called();temps.assert_not_called()
            result=self.send('/api/cooling-tools')
            self.assertEqual(result['motherboard'],[dict(id='board')])
            self.assertEqual(result['board_temperatures'],[dict(temp=31)])
            channels.assert_called_once();temps.assert_called_once()

    def test_wizard_and_restore_use_the_deployed_api_shapes(self):
        url='/api/reliability'
        with patch('subprocess.Popen',side_effect=AssertionError('No demo dependency installation')):
            status=self.send(url,dict(operation='setup_state'))
            self.assertFalse(status['can_prepare'] or status['can_remove'] or status['job']['active'])
            self.send(url,dict(operation='prepare_driver',factory_verified=True,confirmed=True,attempt='0'*32),400)
            self.assertTrue(self.send(url,dict(operation='setup_backup',confirmed=True))['saved'])
            w=self.send('/api/workspace')
            dashboard=dict(w['settings']['dashboard'],minutes=60,refresh=5000)
            request=dict(operation='settings_save',section='dashboard',revision=w['revision'],value=dashboard)
            saved=self.send(url,request)
            self.assertEqual(saved['settings']['dashboard'],dashboard)
            self.send(url,request,400)
            self.send('/api/action',dict(action='startup_preferences',settings=dict(initialize=False,openrgb=False)))
            self.send('/api/action',dict(action='control_preferences',settings=dict(setupCompleted=True)))
            path=Path(self.send(url,dict(operation='backup'))['path'])
            self.assertEqual(path.parent,self.root/'demo-backups')
            text=path.read_text()
            self.assertEqual(json.loads(text)['workspace']['dashboard'],dashboard)
            self.send(url,dict(operation='restore_file',text=text),400)
            result=self.send(url,dict(operation='restore_file',text=text,confirmed=True))
        self.assertEqual(json.loads(Path(result['path']).read_text())['schema'],2)
        self.assertFalse((self.root/'pending-restore.json').exists())

    def test_individual_lighting_rechecks_eligibility(self):
        from test_device_lighting40 import MASTER,BLUE
        for action in ['startup','external_startup','external_scan']:
            self.send('/api/action',dict(action=action))
        ticket=self.send('/api/action',dict(action='sync_rgb',settings={**MASTER,'individualLighting':{'sdk:ram1':BLUE}}))
        settings=dict(id='sdk:ram1',confirmed=True,generation=ticket['lighting_generation'])
        command=dict(action='lighting_identify',settings=settings)
        with patch.object(self.c.external,'action') as sdk:
            self.s.profiles.data['enabled']=True
            self.send('/api/action',command,400)
            self.s.profiles.data['enabled']=False
            with patch.object(self.c,'_lcd_test',object()):
                self.send('/api/action',command,400)
            with patch.object(self.s.thermal_lighting,'state',return_value={'active':True}):
                self.send('/api/action',command,400)
            sdk.assert_not_called()
        with patch('beta_features.threading.Timer'):
            self.send('/api/action',command)
            self.assertTrue(self.c.lights.finish_identify()['ok'])

    def test_update_confirmation_and_restart_gate_without_real_install(self):
        import test_app_updates
        fixture=test_app_updates.UpdateTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.s.controller=fixture.c
        self.s.updates=fixture.manager
        url='/api/updates'
        self.send(url,dict(operation='check'),403,token=None)
        self.send(url,dict(operation='check'),403,origin='https://example.invalid')
        fixture.check.assert_not_called()
        self.assertEqual(self.send(url,dict(operation='check')),fixture.offer)
        self.assertTrue(self.send(url,dict(operation='download',**fixture.selected))['ready'])
        self.send(url,dict(operation='install',**fixture.selected),400)
        self.assertTrue(self.send(url,dict(operation='install',confirmed=True,**fixture.selected))['restarting'])
        self.assertTrue(self.closed.wait(1))
        self.send(url,dict(operation='check'),409)
        fixture.unchanged()

    def test_timeline_opt_in_out_through_controller(self):
        url='/api/reliability'
        query=dict(operation='health_timeline',source='fixture')
        state=self.send(url,dict(query,action='read'))
        self.assertEqual(state['days'],0)
        self.send(url,dict(query,action='save',days=7,revision=state['revision']),400)
        enabled=self.send(url,dict(query,action='save',days=1,revision=state['revision'],confirmed=True))
        self.send(url,dict(query,action='sample',revision=enabled['revision'],
                           group='game',metrics={'rpm':0,'cpu':42},game='a'*32))
        self.assertEqual(len(self.send(url,dict(query,action='read'))['rows']),1)
        self.send(url,dict(query,action='clear',confirmed=True))
        self.assertEqual(self.send(url,dict(query,action='read')),state)

    def test_only_the_reviewed_diagnostic_can_be_saved(self):
        url='/api/reliability'
        save=dict(operation='diagnostic_save',confirmed=True)
        self.send(url,save,400)
        first=self.send(url,dict(operation='diagnostic_report'))
        self.c.scanned=not first['discovery']['completed']
        second=self.send(url,dict(operation='diagnostic_report'))
        self.assertNotEqual(first,second)
        self.send(url,dict(save,confirmed=False,reviewed=second),400)
        self.send(url,dict(save,reviewed=first),400)
        self.send(url,dict(save,reviewed=dict(second,extra='private')),400)
        self.assertEqual(list(self.root.rglob('system-harbour-diagnostic-*.json')),[])
        result=self.send(url,dict(save,reviewed=second))
        path=Path(result['path'])
        self.assertTrue(path.is_relative_to(self.root))
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assertEqual(json.loads(path.read_text()),second)
        # Older front ends only have a confirmation flag. Never store a supplied payload.
        legacy=Path(self.send(url,dict(save,report=dict(second,extra='private')))['path'])
        self.assertEqual(json.loads(legacy.read_text()),second)

    def test_diagnostic_rejects_redirected_local_folder(self):
        other=self.root/'other'
        other.mkdir()
        redirect=self.root/'redirect'
        redirect.symlink_to(other,target_is_directory=True)
        report=reliability.diagnostic_report(self.c)
        with self.assertRaises(ValueError):
            reliability.save_diagnostic(redirect,True,report)
        (self.root/(reliability.prefix(True)+'diagnostics')).symlink_to(other,target_is_directory=True)
        with self.assertRaises(ValueError):
            reliability.save_diagnostic(self.root,True,report)
        self.assertFalse(list(other.iterdir()))

    def test_diagnostic_limits_values_as_well_as_keys(self):
        inv={'os':'SteamOS','kernel':'6.15','cpu':'AMD Ryzen 7','memory_gib':{'private':'value'},
             'motherboard':{'board_name':'Example serial: private','board_version':'1.0'},
             'gpu':[{'name':'user:private','vendor':'AMD','driver':'amdgpu'},None],
             'storage':[{'model':'Disk token private','bytes':'private'},
                        {'model':'SSD','bytes':512},{'model':'private\u202e','bytes':True}],
             'coolers':[{'name':v} for v in ('12:34:56:78:9A:BC','a'*32,'private\t','NZXT Elite')]}
        with patch('reliability.inventory',return_value=inv):
            report=self.send('/api/reliability',dict(operation='diagnostic_report'))
        self.assertNotIn('private',json.dumps(report))
        self.assertEqual(report['cpu'],'AMD Ryzen 7')
        self.assertIsNone(report['memory_gib'])
        self.assertEqual([d['bytes'] for d in report['storage']],[None,512,None])
        self.assertEqual([d['name'] for d in report['coolers']],['Omitted']*3+['NZXT Elite'])
        self.assertEqual(report['gpu'],[dict(name='Omitted',vendor='AMD',driver='amdgpu')])

    def test_optional_inventory_errors_do_not_prevent_a_limited_report(self):
        c=SimpleNamespace(demo=False,devices=[],binary=None,external=None)
        with (patch('hardware_inventory.read',return_value='MemTotal:'),
              patch('hardware_inventory.motherboard',side_effect=OSError('private')),
              patch('pathlib.Path.glob',side_effect=OSError('private')),
              patch('gpu_cooling.gpus',side_effect=ValueError('private')),
              patch('platform.freedesktop_os_release',side_effect=OSError('private')),
              patch('platform.release',return_value='fixture')):
            report=reliability.diagnostic_report(c)
        self.assertEqual(report['gpu'],[])
        self.assertIsNone(report['memory_gib'])
        self.assertNotIn('private',json.dumps(report))
        self.assertEqual(report['kernel'],'fixture')

    def test_demo_lighting_and_legacy_status(self):
        self.send('/api/action',dict(action='startup'))
        settings=dict(target='led3',effect='fixed',colors=['881234'],speed='normal')
        self.send('/api/action',dict(action='apply',settings=dict(settings,target='missing')),400)
        self.assertTrue(self.send('/api/action',dict(action='apply',settings=settings))['ok'])
        self.assertTrue(self.send('/api/action',dict(action='status'))['ok'])


class IsolatedFixtures(unittest.TestCase):
    def test_bounded_service_dispatch_with_a_split_stream(self):
        import gpu_cooling as gpu
        connection=Mock()
        connection.recv.side_effect=[b'{"operation":',b'"unrecognised"}\n',
                                     b'{"operation":"unlock_admin"}\n{"operation":"static_status"}\n',b'']
        with (patch('signal.signal'),patch('select.select',return_value=([connection],[],[])),
              patch.object(gpu,'managed_apply',side_effect=AssertionError('Unexpected control request')),
              patch.object(gpu,'systemwide_start',side_effect=AssertionError('Unexpected service request'))):
            gpu.serve_admin_session(connection)
        replies=[json.loads(call.args[0]) for call in connection.sendall.call_args_list]
        self.assertEqual(len(replies),3)
        self.assertIn('not permitted',replies[0]['error'])
        self.assertEqual(replies[1]['idle_timeout_seconds'],7200)
        self.assertTrue(replies[2]['ok'])

    def test_previous_version_rollback_files_without_launch(self):
        import test_updater39
        fixture=test_updater39.UpdateWorkflowTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        previous=fixture.make_snapshot()
        profile=fixture.config/'game-profiles.json'
        data=dict(profiles={'Default':game_profiles.default_profile()},games={},enabled=False)
        original=json.dumps(data).encode()
        profile.write_bytes(original)
        fixture.request('snapshots')
        self.assertTrue(fixture.rollback(previous)['restarting'])
        self.assertEqual(fixture.manager.finish(fixture.server,verify_launch=False),'installed')
        self.assertEqual(profile.read_bytes(),original)
        self.assertIn(test_updater39.PREVIOUS,(fixture.app/'cooler_adapters.py').read_text())
        recovery,=(p for p in previous.parent.iterdir() if p!=previous)
        app_updates.maintenance.validate(recovery)
        self.assertIn(app_updates.VERSION,(recovery/'cooler_adapters.py').read_text())
        fixture.network.assert_not_called()
