"""Manual experimental SDK addressing and portable presets. All devices are fakes."""
from copy import deepcopy
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import beta_features as beta
from portable import PortableController
from reliability import preset_exchange, WorkspaceSettings
from rgb_sdk import inventory, operate
from test_external import device
from test_device_lighting40 import BLUE, MASTER

PRESET=dict(name='Night',color='0011ff',effect='fixed',brightness=0,off=True,palette=['ffffff','00aaff'])
LOCAL=dict(presets=[PRESET],groups=[dict(name='Desk',targets=['sdk:ram1','sdk:ram2'])],favourites=['Night'])


class Presets(unittest.TestCase):
    def test_exchange_excludes_membership_and_retains_off(self):
        request=dict(operation='preset_exchange',category='lighting')
        text=preset_exchange({**request,'preset':PRESET})['text']
        self.assertNotIn('sdk:',text)
        self.assertEqual(PRESET,preset_exchange({**request,'text':text})['preset'])
        invalid=[text.replace('"schema": 1','"schema": 2'),text.replace('"schema": 1','"schema": true'),
                 text.replace('"schema": 1','"schema": 1,"schema":1'),' '*8193,'[1]',
                 text.replace('"lighting"','"lcd"'),text.replace('"off": true','"off": 1')]
        for value in invalid:
            with self.assertRaises(ValueError):
                preset_exchange({**request,'text':value})
        for change in [{'targets':['sdk:ram1']},{'palette':[]},{'palette':['abc']},{'palette':['123456']*17},
                       {'brightness':False},{'brightness':101},{'off':0},{'confirmed':True},{'name':'x\ny'},
                       {'effect':'command'},{'effect':[]},{'color':'#ff0000'}]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                preset_exchange({**request,'preset':{**PRESET,**change}})

    def test_private_groups_and_favourites_survive_reload(self):
        with tempfile.TemporaryDirectory() as home:
            store=WorkspaceSettings(home,True)
            store.change(dict(operation='settings_save',section='lighting',value=LOCAL,revision=0))
            self.assertEqual(WorkspaceSettings(home,True).data['lighting'],LOCAL)
            for change in [{'favourites':['unknown']},{'presets':[PRESET]*2},{'groups':LOCAL['groups']*2},
                           {'groups':[{'name':'g','targets':t} for t in [[]]]},{'auto_apply':False},
                           {'groups':[{'name':'g','targets':['sdk:ram1','sdk:ram1']}]},
                           {'groups':[{'name':'g','targets':['nzxt:unknown:sync']}]}]:
                with self.subTest(change=change),self.assertRaises(ValueError):
                    beta.validate_lighting_workspace({**LOCAL,**change})


class SDK(unittest.TestCase):
    def setUp(self):
        self.d=device()
        self.d.leds=[1,2]
        self.d.set_colors=Mock()
        self.req=dict(action='apply',mode='Static',color='001122',key=inventory([self.d])[0]['key'],
                      led_colors=['ff0000','00ff00'])

    def apply(self):
        return operate(SimpleNamespace(devices=[self.d]),self.req,lambda *args:args)

    def test_complete_vector(self):
        self.apply()
        self.d.set_color.assert_not_called()
        self.d.set_colors.assert_called_once_with([(255,0,0),(0,255,0)])

    def test_wrong_layout_mode_and_values_rejected_before_switch(self):
        for value in ([],['abcdef'],['abcdef']*3,['abcdef','bad'],None,[None,True]):
            self.req['led_colors']=value
            with self.assertRaises(ValueError): self.apply()
        self.req['led_colors']=['abcdef']*2
        self.d.modes[0].color_mode.name='MODE_SPECIFIC'
        with self.assertRaises(ValueError): self.apply()
        self.d.modes[0].color_mode.name='PER_LED'
        self.d.modes.append(deepcopy(self.d.modes[0]))
        with self.assertRaises(ValueError): self.apply()
        self.d.set_mode.assert_not_called()
        self.d.set_colors.assert_not_called()

    def test_mode_changed_led_layout_no_colour_write(self):
        self.d.set_mode.side_effect=lambda *a,**kw:self.d.leds.pop()
        with self.assertRaises(ValueError): self.apply()
        self.d.set_colors.assert_not_called()
        self.d.set_color.assert_not_called()

    def test_reenumeration_during_mode_switch_stops_the_second_command(self):
        for per_led in (False,True):
            for case in ('removed','duplicate','replaced','moved','overlap','mode'):
                with self.subTest(per_led=per_led,case=case):
                    target=deepcopy(self.d)
                    other=device(location='i2c:2')
                    client=SimpleNamespace(devices=[target,other])
                    def switch(*args,**kwargs):
                        if case=='removed':client.devices.pop(0)
                        elif case=='duplicate':client.devices.append(device())
                        elif case=='replaced':client.devices[0]=deepcopy(self.d)
                        elif case=='moved':client.devices.reverse()
                        elif case=='overlap':client.devices.append(device('NZXT Kraken'))
                        elif case=='mode':target.modes.pop(0)
                    target.set_mode.side_effect=switch
                    request={**self.req}
                    if not per_led:request.pop('led_colors')
                    with self.assertRaises(ValueError):operate(client,request,lambda *x:x)
                    target.set_mode.assert_called_once()
                    target.set_color.assert_not_called()
                    target.set_colors.assert_not_called()
                    other.set_mode.assert_not_called()
                    other.set_color.assert_not_called()

    def test_duplicate_mode_rejected_before_any_single_colour_write(self):
        self.req.pop('led_colors')
        self.d.modes.append(deepcopy(self.d.modes[0]))
        with self.assertRaises(ValueError):self.apply()
        self.d.set_mode.assert_not_called()
        self.d.set_color.assert_not_called()

    def test_reordered_named_leds_with_unchanged_count_need_new_review(self):
        self.d.leds=[SimpleNamespace(name='left'),SimpleNamespace(name='right')]
        self.d.set_mode.side_effect=lambda *a,**kw:self.d.leds.reverse()
        with self.assertRaisesRegex(ValueError,'LED'):self.apply()
        self.d.set_colors.assert_not_called()

    def test_disconnect_after_final_colour_command_is_not_confirmed(self):
        client=SimpleNamespace(devices=[self.d])
        self.d.set_colors.side_effect=lambda *args:client.devices.clear()
        with self.assertRaisesRegex(ValueError,'partly applied'):
            operate(client,self.req,lambda *x:x)
        self.d.set_colors.assert_called_once()

    def test_capability_is_bounded(self):
        self.d.leds=list(range(257))
        self.assertFalse(inventory([self.d])[0]['modes'][0].get('per_led'))
        self.d.leds=[1]
        self.d.set_colors=None
        self.assertFalse(inventory([self.d])[0]['modes'][0].get('per_led'))


class ExactManualTarget(unittest.TestCase):
    def setUp(self):
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        c=self.c=PortableController(config=home.name,demo=True)
        c.action('startup')
        c.action('external_scan')
        self.settings={**MASTER,'led_confirmed':True,'led_colors':['ff0000','0000ff']*4,
                       'individualLighting':{'sdk:ram1':dict(BLUE,mode='Direct')}}

    def test_zero_siblings_and_lcd_untouched_blackout_restores_exact_vector(self):
        c=self.c
        with patch.object(c.external,'action',wraps=c.external.action) as sdk, patch.object(c,'run') as usb:
            self.assertTrue(c.action('lighting_apply',self.settings)['ok'])
            wire=sdk.call_args.args[1]
            self.assertEqual(wire['led_colors'],['800000','000080']*4)
            self.assertTrue(c.action('lighting_off')['ok'])
            self.assertNotIn('led_colors',sdk.call_args.args[1])
            self.assertTrue(c.action('lighting_restore')['ok'])
            self.assertEqual(sdk.call_args.args[1],wire)
            self.assertEqual({call.args[1]['key'] for call in sdk.call_args_list},{'ram1'})
            usb.assert_not_called()

    def test_interrupted_blackout_keeps_restore_without_claiming_current_state(self):
        c=self.c
        self.assertTrue(c.action('lighting_apply',self.settings)['ok'])
        original=deepcopy(c.lights.last['sdk:ram1'])
        with patch.object(c.external,'action',side_effect=OSError('Timeout after partial send')):
            report=c.action('lighting_off')
        self.assertFalse(report['ok'])
        self.assertTrue(report['can_restore_lighting'])
        self.assertFalse(report['can_retry_lighting'])
        self.assertNotIn('sdk:ram1',c.lights.last)
        self.assertEqual(c.lights.dark,{'sdk:ram1':original})
        with patch.object(c.external,'action',wraps=c.external.action) as sdk,patch.object(c,'run') as usb:
            devices=c.external.devices
            c.external.devices=devices[1:]
            self.assertFalse(c.action('lighting_restore')['ok'])
            sdk.assert_not_called()
            c.external.devices=list(reversed(devices))
            self.assertTrue(c.action('lighting_restore')['ok'])
            sdk.assert_called_once_with('external_apply',original)
            usb.assert_not_called()
        self.assertFalse(c.lights.dark)

    def test_consent_or_count_or_mode_changed(self):
        c=self.c
        for changes in [{'led_confirmed':1},{'rgb_only':False},{'led_colors':['ffffff']},
                        {'individualLighting':{'sdk:ram1':BLUE}},
                        {'individualLighting':{'sdk:ram1':dict(BLUE,mode='Direct',brightness=0)}},
                        {'individualLighting':{'sdk:ram1':dict(BLUE,mode='Direct'),'sdk:ram2':BLUE}}]:
            with self.subTest(changes=changes),patch.object(c.external,'action') as sdk:
                with self.assertRaises(ValueError): c.action('lighting_apply',{**self.settings,**changes})
                sdk.assert_not_called()
        for action in ['external_apply','sync_rgb']:
            with self.assertRaises(ValueError): c.action(action,self.settings)

    def test_manual_stop_blocks_studio_and_wake(self):
        self.c.external.stopped_by_user=True
        report=self.c.action('lighting_apply',self.settings)
        self.assertFalse(report['ok'])
        self.assertIsNone(self.c.lights.resume(report['lighting_generation']))


class StudioBrowserLogic(unittest.TestCase):
    def run_logic(self,code):
        from test_dashboard20 import HTML, check_js, shutil
        if not shutil.which('node'):
            self.skipTest('Node required')
        body=HTML.split('/* Begin rgb */')[-1].split('const defaultRgbLook=')[0]
        check_js("""
const hw={selected:{'nzxt-rgb':'hub'},rgb_targets:['sync','led1','led2'],rgb_effects:['off','fixed','breathing']};
const ram={key:'first',type:'DRAM',usable:true,name:'Memory',led_count:4,modes:[
 {name:'Static',color:true,per_led:true},{name:'Off',color:false},{name:'Rainbow',color:false}]};
const other={...ram,key:'other'};
const devices={devices:[ram,other],connection_status:'Demo'};
const look={color:'0000ff',brightness:25,off:false,effect:'fixed'};
"""+code,body)

    def test_members_stay_explicit_and_excluded(self):
        self.run_logic("""
const rows=studioCandidates(hw,devices,true,{'sdk:first':{policy:'custom'},'nzxt:hub:led1':{policy:'leave'}});
const v=studioSelection(rows,['sdk:first','sdk:other','nzxt:hub:led1','nzxt:hub:led2','sdk:missing'],look);
assert.deepEqual(Object.keys(v.rows),['sdk:first']);assert.equal(v.skipped.length,4);
assert.equal(rows.find(r=>r.key==='sdk:first').count,4);
const shifted=studioCandidates(hw,{...devices,devices:[ram,ram]},true,{});
assert.equal(studioSelection(shifted,['sdk:first'],look).accepted.length,0);
""")

    def test_compatibility_filter_and_zero(self):
        self.run_logic("""
const rows=studioCandidates(hw,devices,true,{});
const v=studioSelection(rows,['sdk:first','nzxt:hub:led1'],{...look,effect:'rainbow'});
assert.equal(v.accepted.length,1);assert.equal(v.skipped.length,1);
assert.equal(v.rows['sdk:first'].mode,'Rainbow');
assert.match(v.accepted[0],/fixed/);
for(const arg of [{off:true},{brightness:0}]){
 const result=studioSelection(rows,['sdk:first','nzxt:hub:led2'],{...look,...arg});
 assert.equal(result.rows['sdk:first'].mode,'Off');
 assert.equal(result.rows['nzxt:hub:led2'].effect,'off');
 assert.equal(result.rows['nzxt:hub:led2'].brightness,0);
}
assert.equal(rgbScaled('ff0040',50),'#800020');
""")
