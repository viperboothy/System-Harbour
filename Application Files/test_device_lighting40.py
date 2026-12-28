"""Demo-only regression coverage for identity-based lighting and the temporary tray."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from beta_features import validate_devices
from game_profiles import GameProfiles, default_profile
from portable import PortableController
from rgb_sdk import inventory, operate
from test_external import device

HUB='nzxt:NZXT 2023 RGB Controller:'
RED={'policy':'custom','effect':'fixed','colors':['ff0000'],'brightness':50,'speed':'normal'}
BLUE={'policy':'custom','mode':'Static','color':'0040ff','brightness':50}
MASTER={'color':'123456','effect':'fixed','brightness':100,'off':False,'rgb_only':True}


class DeviceLightingTests(unittest.TestCase):
    def setUp(self):
        home=TemporaryDirectory()
        self.addCleanup(home.cleanup)
        c=self.controller=PortableController(config=home.name,demo=True)
        c.action('startup')
        c.action('external_scan')
        self.profiles=GameProfiles(c)
        self.rows={HUB+'led1':RED,HUB+'led2':dict(RED,colors=['00ff00']),HUB+'led3':{'policy':'leave'},
                   'sdk:ram1':BLUE,'sdk:ram2':dict(BLUE,brightness=100,color='ab5c00'),'sdk:gpu':{'policy':'follow'}}

    def apply(self,rows):
        return self.controller.action('lighting_apply',{**MASTER,'individualLighting':rows})

    def test_reload_identity_port_dimm_and_lcd(self):
        c=self.controller
        self.profiles.patch_dashboard('Default',{'individualLighting':self.rows})
        state=self.profiles.state()
        state['profiles']['Game']=default_profile()
        self.profiles.save(state)
        self.profiles.apply('Game',True)
        c.external.devices.reverse()
        c.external.devices.append({**c.external.devices[0],'key':'new'})
        p=GameProfiles(c)
        with patch.object(c,'run',wraps=c.run) as hub,patch.object(c.external,'action',wraps=c.external.action) as sdk:
            result=p.apply('Default',True)
        self.assertTrue(result['ok'])
        self.assertEqual([call.args[0] for call in hub.call_args_list],[
            ['set','led1','color','fixed','800000'],['set','led2','color','fixed','008000']])
        self.assertEqual({call.args[1]['key']:call.args[1]['color'] for call in sdk.call_args_list},
                         {'ram1':'002080','ram2':'ab5c00','gpu':'8000ff'})
        self.assertEqual(result['state']['events'][-1]['lighting'],'partial')
        self.assertNotIn('sdk:',json.dumps(result['state']['events']))
        self.assertEqual(result['state']['lighting_report']['accepted'],5)
        self.assertEqual(result['state']['lighting_report']['skipped'],1)

    def test_partial_retry_only_failed_not_skipped_or_accepted(self):
        c=self.controller
        def send(action,s):
            return [dict(ok=s['key']!='ram1',command='test',output='private device path')]
        with patch.object(c.external,'action',side_effect=send):
            j=self.apply(self.rows)
        self.assertFalse(j['ok'])
        report=j['lighting_report']
        self.assertEqual((report['state'],report['accepted'],report['failed'],report['skipped']),('partial',4,1,1))
        for secret in ('ram1','private','NZXT 2023','sdk:'): self.assertNotIn(secret,json.dumps(report))
        with patch.object(c,'run') as hub,patch.object(c.external,'action',wraps=c.external.action) as sdk:
            self.assertTrue(c.action('lighting_retry')['ok'])
            hub.assert_not_called()
            self.assertEqual([call.args[1]['key'] for call in sdk.call_args_list],['ram1'])
            with self.assertRaises(ValueError): c.action('lighting_retry')

    def test_off_undo_and_tray_do_not_save_or_touch_screen(self):
        c=self.controller
        self.profiles.patch_dashboard('Default',{'individualLighting':self.rows,'lcd_brightness':85})
        self.profiles.apply('Default',True)
        first=self.profiles.path.read_bytes()
        saved=c.master_path.read_bytes()
        self.apply({'sdk:ram2':dict(BLUE,brightness=0)})
        self.assertEqual(c.lights.last['sdk:ram2']['mode'],'Off')
        self.assertTrue(c.action('lighting_undo')['ok'])
        self.assertEqual(c.lights.last['sdk:ram2']['color'],'ab5c00')
        previous=dict(c.lights.last)
        with patch.object(c,'run',wraps=c.run) as hub:
            self.assertTrue(c.action('lighting_off')['ok'])
            with self.assertRaises(ValueError): c.action('lighting_off')
            self.assertTrue(c.action('lighting_restore')['ok'])
            self.assertTrue(all(x.args[0][1].startswith('led') for x in hub.call_args_list))
        self.assertEqual(c.lights.last,previous)
        self.assertEqual(first,self.profiles.path.read_bytes())
        self.assertEqual(saved,c.master_path.read_bytes())
        self.assertEqual(GameProfiles(c).state()['profiles']['Default']['display']['brightness'],85)

    def test_manual_change_wins_over_temporary_restore(self):
        c=self.controller
        self.apply(self.rows)
        c.action('lighting_off')
        self.apply({'sdk:ram2':dict(BLUE,color='0000ff')})
        with patch.object(c.external,'action',wraps=c.external.action) as sdk:
            c.action('lighting_restore')
        self.assertNotIn('ram2',[s.args[1]['key'] for s in sdk.call_args_list])
        self.assertEqual(c.lights.last['sdk:ram2']['color'],'000080')

    def test_unsupported_disappeared_and_duplicate_targets_never_fall_back(self):
        c=self.controller
        c.external.devices.append(dict(c.external.devices[0]))
        c.external.devices=[d for d in c.external.devices if d['key']!='ram2']
        rows={'sdk:ram1':BLUE,'sdk:ram2':BLUE,'sdk:gpu':dict(BLUE,mode='Unsupported'),
              'nzxt:Different hub:led2':RED,HUB+'led4':RED}
        with patch.object(c,'run') as hub,patch.object(c.external,'action') as sdk:
            j=self.apply(rows)
            self.assertEqual(j['lighting_report']['skipped'],5)
            hub.assert_not_called();sdk.assert_not_called()

    def test_native_brightness_original_colour_and_fixed_animation(self):
        c=self.controller
        c.external.devices[0]['modes'][0]['brightness']=True
        for level in (100,10,100):
            j=self.apply({'sdk:ram1':dict(BLUE,brightness=level),'sdk:ram2':dict(BLUE,brightness=level)})
            self.assertTrue(j['ok'])
            self.assertEqual(c.lights.last['sdk:ram1']['brightness'],level)
            self.assertEqual(c.lights.last['sdk:ram1']['color'],'0040ff')
            self.assertEqual(c.lights.last['sdk:ram2']['color'],'00061a' if level==10 else '0040ff')
        j=self.apply({'sdk:gpu':dict(BLUE,mode='Runway')})
        self.assertIn('brightness not adjustable',j['sync_summary'])

    def test_invalid_individual_data_never_writes(self):
        c=self.controller
        for row in (dict(BLUE,brightness=True),dict(BLUE,brightness=101),dict(BLUE,mode=''),
                    dict(BLUE,label='a\nb'),dict(BLUE,target='led2'),dict(BLUE,policy='invalid')):
            with patch.object(c,'run') as hub,patch.object(c.external,'action') as sdk:
                with self.assertRaises(ValueError): self.apply({HUB+'led1':RED,'sdk:ram1':row})
                hub.assert_not_called();sdk.assert_not_called()
        for bad in ('nzxt:hub:sync','nzxt:hub:led5','sdk:','__proto__'):
            with self.assertRaises(ValueError): validate_devices({bad:{'policy':'leave'}})

    def test_native_mode_level_mapping_validates_against_actual_mode(self):
        d=device()
        m=d.modes[0]
        m.brightness_min,m.brightness_max,m.brightness=240,40,200
        k=inventory([d])[0]['key']
        request={'action':'apply','key':k,'mode':'Static','color':'ff0000','brightness':25}
        operate(SimpleNamespace(devices=[d]),request,lambda *colour:colour)
        self.assertEqual(d.set_mode.call_args.args[0].brightness,190)
        self.assertEqual(m.brightness,200)
        d.set_color.assert_called_once_with((255,0,0))
        m.brightness=None
        with self.assertRaises(ValueError): operate(SimpleNamespace(devices=[d]),request,tuple)
        d.set_mode.assert_called_once()

    @unittest.skipUnless(shutil.which('node'),'Node required for UI logic')
    def test_picker_and_command_must_agree(self):
        html=Path(__file__).with_name('interface.html').read_text()
        logic=html[html.index('function lightingId('):html.index('function lightingMembers(')]
        logic+=html[html.index('function deviceLightingAvailable('):html.index('function updateDevicePreview(')]
        subprocess.run(['node','-e',logic+"""
        const assert=require('node:assert/strict'),els={},$=id=>els[id]??={};
        const hardware={selected:{'nzxt-rgb':'Hub'},rgb_targets:['led1','led2']},rgbReady=true,initialized=true;
        $('individualLightingDevice').value='nzxt:led1';
        let target='led2',deviceFocus=lightingId();
        assert.equal(deviceLightingAvailable(),false);
        target='led1';assert.equal(deviceLightingAvailable(),true);
        hardware.selected['nzxt-rgb']='New';assert.equal(deviceLightingAvailable(),false);
        const external={devices:[{key:'ram',usable:true,modes:[{name:'Static'}]}]};
        $('individualLightingDevice').value='external:ram';deviceFocus=lightingId();
        $('extMode').value='Static';$('extDevice').value='other';assert.equal(deviceLightingAvailable(),false);
        $('extDevice').value='ram';assert.equal(deviceLightingAvailable(),true);
        external.devices=[];assert.equal(deviceLightingAvailable(),false);
        """],check=True,timeout=8)
