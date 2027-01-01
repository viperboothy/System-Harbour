"""A5 lighting-independent layout storage and session brightness coverage."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import game_profiles as profiles
import test_profile_display39 as lcd_fixtures
from reliability import WorkspaceSettings, preset_exchange

LAYOUT=dict(name='Example',template='dual',primary='cpu',secondary='gpuHotspot',font='sans-serif',
    size=96,x=0,y=0,accent='#77ff99',text='#ffffff',background='#000000',gauge=True,graph=False,
    rotation=0,caption='',day=75,night=0,start='21:00',end='06:15')


class Designs(unittest.TestCase):
    def test_templates_round_trip_without_targets_or_upload_permission(self):
        request=dict(operation='preset_exchange',category='display')
        self.assertEqual(len(profiles.LCD_TEMPLATES),10)
        for template in profiles.LCD_TEMPLATES:
            layout={**LAYOUT,'template':template}
            data=preset_exchange({**request,'preset':layout})
            self.assertEqual(preset_exchange({**request,'text':data['text']})['preset'],layout)
            self.assertEqual(json.loads(data['text'])['type'],'display')

    def test_import_refuses_unsafe_or_future_values(self):
        for field,value in [('template','unsupported'),('x',91),('y',False),('size',145),('rotation',45),
                            ('primary','bad'),('secondary','!'),('font','url(test)'),('accent','red'),
                            ('background','#fff'),('text',False),('graph',1),('gauge',0),('image','x'),
                            ('caption','a\nb'),('device','test'),('auto_static',True),('start','24:00'),
                            ('start','06:15'),('day',True),('night',-1)]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                profiles.validate_lcd_layout({**LAYOUT,field:value})

    def test_local_links_dont_modify_game_profiles(self):
        with TemporaryDirectory() as root:
            store=WorkspaceSettings(root,True)
            data=dict(layouts=[LAYOUT],links={'Racing':'Example'})
            store.change(dict(operation='settings_save',section='display',value=data,revision=0))
            self.assertEqual(WorkspaceSettings(root,True).data['display'],data)
            self.assertFalse((Path(root)/'demo-game-profiles.json').exists())
            with self.assertRaises(ValueError):
                profiles.validate_lcd_workspace({**data,'links':{'missing':'Unknown'}})
            with self.assertRaises(ValueError):
                profiles.validate_lcd_workspace({**data,'layouts':[LAYOUT,dict(LAYOUT,name='example')]})

    def test_wrapping_and_daytime_schedule(self):
        for now,value in [('20:59',75),('21:00',0),('00:00',0),('06:14',0),('06:15',75)]:
            self.assertEqual(profiles.brightness_at(LAYOUT,now),value)
        self.assertEqual(profiles.brightness_at({**LAYOUT,'start':'01:30'},'02:34'),0)
        self.assertEqual(profiles.brightness_at({**LAYOUT,'start':'01:30'},'12:34'),75)


class Brightness(unittest.TestCase):
    def setUp(self):
        f=self.fixture=lcd_fixtures.ScreenSwitchingTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.p,self.c=f.p,f.c
        f.arrive('123')
        self.request=dict(operation='brightness_schedule',name='Truck',confirmed=True,
                          device=self.c.selected['nzxt-kraken'],revision=self.p.revision,
                          day=75,night=0,start='21:00',end='06:15')
        self.c.run.reset_mock()

    def test_limits_zero_consent_selection(self):
        for change in ({'confirmed':1},{'day':-1},{'night':101},{'day':True},{'start':'06:15'},
                       {'name':'Racing'},{'revision':False},{'revision':0},{'device':'Other'},{'image':'x'}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.p.brightness_schedule({**self.request,**change})
        self.c.run.assert_not_called()

    def test_brightness_only_no_duplicate_writes(self):
        self.assertTrue(self.p.brightness_schedule(self.request)['brightness_scheduled'])
        self.c.run.assert_not_called()
        with self.p.apply_lock:
            for stamp in ['20:59','20:59','21:00','00:03','06:15']:
                self.p._run_brightness_schedule(stamp)
        self.assertEqual(self.fixture.lcd_commands(),[['brightness','75'],['brightness','0'],['brightness','75']])
        self.assertFalse(profiles.GameProfiles(self.c).state()['brightness_scheduled'])
        self.assertFalse(self.p.brightness_schedule({'operation':'stop_brightness_schedule'})['brightness_scheduled'])
        self.assertEqual(self.c.lcd_saved_path.read_bytes(),self.fixture.before)

    def test_manual_display_change_stops(self):
        self.p.brightness_schedule(self.request)
        self.c.lcd_edit_id+=1
        self.p.tick(['123'])
        self.assertFalse(self.p.state()['brightness_scheduled'])
        self.c.run.assert_not_called()

    def test_late_startup_block_prevents_scheduled_brightness_and_display_retry(self):
        self.p.brightness_schedule(self.request)
        self.c.startup_blocked='Review settings before automatic switching.'
        self.c.lcd_reconnect_id+=1
        self.p.tick(['123'])
        self.assertFalse(self.p.state()['brightness_scheduled'])
        with self.assertRaises(ValueError):self.p.brightness_schedule(self.request)
        self.c.run.assert_not_called()

    def test_exit_during_screen_command_prevents_queued_rgb(self):
        def interrupted(*args,**kwargs):
            self.p.closed.set()
            raise profiles.subprocess.TimeoutExpired('fixture',1)
        with patch.object(self.c,'profile_screen',side_effect=interrupted),patch.object(self.c,'action') as action:
            with self.assertRaises(ValueError):self.p.apply('Truck',automatic=True)
        action.assert_not_called()

    def test_hold_and_pending_start_and_lost_opt_in(self):
        self.p.brightness_schedule(self.request)
        self.assertFalse(self.p.set_hold('Truck')['brightness_scheduled'])
        with self.assertRaises(ValueError):self.p.brightness_schedule(self.request)
        self.p.resume()
        self.p.startup_pending=True
        with self.assertRaises(ValueError):self.p.brightness_schedule(self.request)
        self.p.startup_pending=False
        self.fixture.config(auto_brightness=False)
        self.fixture.arrive('123')
        with self.assertRaises(ValueError):
            self.p.brightness_schedule({**self.request,'revision':self.p.revision})

    def test_reconnect_or_sleep_ends_schedule(self):
        self.p.brightness_schedule(self.request)
        self.c.lcd_reconnect_id+=1
        self.p.tick(['123'])
        self.assertFalse(self.p.state()['brightness_scheduled'])
        self.assertNotIn(['brightness','75'],self.fixture.lcd_commands())
        self.assertNotIn(['brightness','0'],self.fixture.lcd_commands())
        self.p.brightness_schedule(self.request)
        with patch.object(profiles,'sleep_time',return_value=profiles.sleep_time()+6):
            self.p.tick(['123'])
        self.assertFalse(self.p.state()['brightness_scheduled'])

    def test_busy_or_failure_does_not_retry(self):
        self.p.brightness_schedule(self.request)
        with patch.object(self.c,'profile_screen',return_value={'brightness':('failed','')}) as command:
            self.p.tick(['123']);self.p.tick(['123'])
            self.assertEqual(command.call_count,1)
        self.assertFalse(self.p.state()['brightness_scheduled'])


class Canvas(unittest.TestCase):
    def source(self):
        from test_dashboard20 import HTML
        return HTML.split('/* Begin lcd */')[-1].split('/* End lcd */')[0]

    def check(self,code):
        from test_dashboard20 import check_js,shutil
        if not shutil.which('node'):self.skipTest('Node required')
        check_js(code,self.source().split('const screenInputs=')[0])

    def test_templates_measurements_and_unavailable_fps(self):
        self.check("""
const now=new Date(2000,1,1),row={liquid:30,rad:950,pump:1900,cpu:68,gpuCore:49,gpuLoad:0};
const value=template=>screenValues({...screenDefaults,template,primary:screenTemplates[template][0],secondary:screenTemplates[template][1]},row,now);
assert.equal(value('gaming').main,'—');
assert.match(value('gaming').sub,/0%/);
row.fps=99;assert.equal(value('gaming').main,'99 FPS');
assert.equal(value('classic').ratio,.5);
assert.equal(value('cooling').main,'1900 RPM');
assert.ok(value('dual').sub.includes('49.0°C'));
assert.equal(value('image').main,'');
assert.equal(value('gif').ratio,null);
assert.ok(value('clock').main.length);
assert.equal(screenValues(screenDefaults,null,now).ratio,null);
assert.deepEqual(Object.keys(screenTemplates),"""+json.dumps(profiles.LCD_TEMPLATES)+");")

    def test_rendering_is_bounded_and_graph_does_not_join_gaps(self):
        self.check("""
const segments=screenChart([{t:1,cpu:2},{t:11,cpu:42},{t:14,cpu:0},{t:26,cpu:102},{t:27,cpu:null},{t:28,cpu:41},{t:72,cpu:38}],'cpu',70);
assert.deepEqual(segments.map(s=>s.length),[2,1,1]);assert.equal(segments[1][0][1],439);
const calls=[];
const ctx=new Proxy({},{get:(obj,k)=>((...p)=>{assert.ok(p.every(v=>typeof v!=='number'||Number.isFinite(v)));calls.push(k);})});
const layout={...screenDefaults,x:-90,y:90,rotation:90,graph:true};
paintStudioScreen(ctx,layout,screenValues(layout,{liquid:32},new Date()),segments,{naturalWidth:200,naturalHeight:128});
for(const fn of ['drawImage','rotate','fillText','arc','stroke','restore'])assert.ok(calls.includes(fn));
""")

    def test_staging_never_uploads(self):
        studio=self.source()
        body=studio.split("$('screenStage').onclick=",1)[1].split('async function controlScreenSchedule',1)[0]
        for cmd in ('action(', 'api(', '.click(', 'queueProfilePatch(', 'auto_static', 'applyLCD'):
            self.assertNotIn(cmd,body)
        self.assertIn('target!==selectedProfileName()',body)
        self.assertIn("device!==hardware.selected?.['nzxt-kraken']",body)
        self.assertIn("media",studio.lower())
