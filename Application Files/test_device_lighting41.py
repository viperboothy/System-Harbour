"""Simulated Identify cancellation, restoration and opt-in resume handoff."""
import json
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from app_updates import require_idle
from portable import PortableController
from test_device_lighting40 import BLUE, HUB, MASTER, RED


class LightingSafety(unittest.TestCase):
    def setUp(self):
        home=TemporaryDirectory()
        self.addCleanup(home.cleanup)
        c=self.c=PortableController(config=home.name,demo=True)
        c.action('startup')
        c.action('external_startup')
        c.action('external_scan')
        self.addCleanup(c.lights.finish_identify)
        self.rows={HUB+'led1':RED,'sdk:ram1':BLUE,'sdk:ram2':{'policy':'leave'}}

    def select(self):
        return self.c.action('sync_rgb',{**MASTER,'individualLighting':self.rows})

    def identify(self,key=HUB+'led1'):
        return self.c.action('lighting_identify',{'id':key,'confirmed':True,'generation':self.c.lights.generation})

    def test_requires_consent_ready_device_and_session_restore_point(self):
        c=self.c
        self.assertEqual(c.action('lighting_identify_targets')['targets'],[])
        self.select()
        eligible=c.action('lighting_identify_targets')['targets']
        self.assertEqual({x['id'] for x in eligible},{HUB+'led1','sdk:ram1'})
        with patch.object(c,'run') as hub,patch.object(c.external,'action') as sdk:
            with self.assertRaises(ValueError): c.action('lighting_identify',{'id':'sdk:ram1'})
            with self.assertRaises(ValueError): self.identify('sdk:ram2')
            with self.assertRaises(ValueError): self.identify(HUB+'led2')
            hub.assert_not_called();sdk.assert_not_called()

    def test_changes_during_countdown_cancel_stale_request(self):
        self.select()
        old=self.c.action('lighting_identify_targets')['targets'][0]
        self.select()
        with patch.object(self.c,'run') as hub,patch.object(self.c.external,'action') as sdk:
            with self.assertRaisesRegex(ValueError,'Lighting changed'):
                self.c.action('lighting_identify',{'id':old['id'],'generation':old['generation'],'confirmed':True})
            hub.assert_not_called();sdk.assert_not_called()

    def test_automatic_restore_uses_original_exact_command(self):
        c=self.c
        self.select()
        profile=c.path.read_bytes()
        with patch.object(c,'run',wraps=c.run) as hub,patch('beta_features.threading.Timer') as timer:
            self.assertTrue(self.identify()['active'])
            delay,callback=timer.call_args.args
            self.assertEqual(delay,3)
            timer.return_value.start.assert_called_once()
            with self.assertRaisesRegex(ValueError,'lighting test'): require_idle(SimpleNamespace(controller=c))
            callback(*timer.call_args.kwargs['args'])
            done=c.action('lighting_identify_status')
            self.assertFalse(done['active'])
            self.assertTrue(done['ok'])
            self.assertIn('Check the physical light',done['message'])
            self.assertEqual([x.args[0] for x in hub.call_args_list],[
                ['set','led1','color','fixed','008080'],['set','led1','color','fixed','800000']])
            self.assertEqual(profile,c.path.read_bytes())
            self.assertEqual(json.loads(profile)['led1']['colors'],['800000'])

    def test_manual_override_and_old_timer_cannot_replace_a_newer_choice(self):
        c=self.c
        ticket=self.select()['lighting_generation']
        with patch.object(c.external,'action',wraps=c.external.action) as sdk,patch('beta_features.threading.Timer') as timer:
            self.identify('sdk:ram1')
            first=timer.call_args
            self.assertIsNone(c.lights.resume(ticket))
            c.action('lighting_apply',{**MASTER,'individualLighting':{'sdk:ram1':dict(BLUE,brightness=100)}})
            self.assertFalse(c.action('lighting_identify_status')['active'])
            self.assertEqual(sdk.call_args.args[1]['color'],'0040ff')
            self.identify('sdk:ram1')
            count=sdk.call_count
            first.args[1](*first.kwargs['args'])
            self.assertEqual(sdk.call_count,count)
            self.assertTrue(c.action('lighting_identify_status')['active'])
            self.assertTrue(c.action('lighting_identify_cancel')['ok'])
            self.assertEqual(sdk.call_args.args[1]['color'],'0040ff')
            c.action('lighting_identify_cancel')
            self.assertEqual(sdk.call_count,count+1)

    def test_disconnected_device_does_not_redirect_restore(self):
        c=self.c
        self.select()
        with patch('beta_features.threading.Timer'): self.identify('sdk:ram1')
        c.external.devices=c.external.devices[1:]
        with patch.object(c.external,'action') as sdk:
            result=c.action('lighting_identify_cancel')
            self.assertFalse(result['ok'])
            self.assertIn('Restore failed',result['message'])
            sdk.assert_not_called()
            self.assertNotIn('sdk:ram1',c.lights.last)

    def test_only_successful_targets_resume_once_no_lcd(self):
        c=self.c
        self.select()
        with patch.object(c.external,'action',return_value=[{'ok':False}]):
            ticket=self.select()['lighting_generation']
        with patch.object(c,'run',wraps=c.run) as hub,patch.object(c.external,'action') as sdk:
            result=c.lights.resume(ticket)
            self.assertGreater(result['lighting_generation'],ticket)
            self.assertIsNone(c.lights.resume(ticket))
            sdk.assert_not_called()
            self.assertEqual([x.args[0] for x in hub.call_args_list],[['set','led1','color','fixed','800000']])

    def test_api_rechecks_switching_and_other_tests(self):
        import http.client
        import threading
        from controller import Handler,Server
        from beta_features import ThermalLighting
        from game_profiles import GameProfiles
        ticket=self.select()['lighting_generation']
        c=self.c
        server=Server(('127.0.0.1',0),Handler)
        server.controller=c
        server.profiles=GameProfiles(c)
        server.thermal_lighting=ThermalLighting()
        server.token='demo-test'
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':0.03})
        thread.start()
        def post():
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            try:
                data={'action':'lighting_identify','settings':{'id':'sdk:ram1','confirmed':True,'generation':ticket}}
                conn.request('POST','/api/action',json.dumps(data),
                             {'Content-Type':'application/json','X-Controller-Token':server.token,
                              'Origin':f'http://127.0.0.1:{server.server_port}'})
                reply=conn.getresponse()
                reply.read()
                return reply.status
            finally:conn.close()
        try:
            with patch.object(c.external,'action') as sdk:
                server.profiles.data['enabled']=True
                self.assertEqual(post(),400)
                server.profiles.data['enabled']=False
                c._lcd_test=object()
                self.assertEqual(post(),400)
                c._lcd_test=None
                with patch.object(server.thermal_lighting,'state',return_value={'active':True}):
                    self.assertEqual(post(),400)
                sdk.assert_not_called()
            with patch('beta_features.threading.Timer'):
                self.assertEqual(post(),200)
                self.assertTrue(c.lights.finish_identify()['ok'])
        finally:
            server.shutdown();thread.join();server.server_close()

    def test_manual_operations_cancel_resume(self):
        c=self.c
        for op in ('lighting_off','external_scan','external_stop','initialize','scan'):
            ticket=self.select()['lighting_generation']
            c.action(op)
            self.assertIsNone(c.lights.resume(ticket),op)
