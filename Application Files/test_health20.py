"""Private timeline and local session comparisons, using only synthetic observations."""
import json
import stat
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import reliability as r


class SessionHistory(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.folder=self.root/'demo-session-reports'
        self.folder.mkdir()
        self.report=dict(schema=1,demo=True,title='Fixture',samples=[dict(t=1,cpu=56)],events=[],statistics={})

    def test_unreadable_or_disappearing_reports_do_not_hide_valid_history(self):
        from system_monitor import save_session_report
        valid=save_session_report(self.root,self.report,True)
        (self.folder/'system-harbour-session-broken.json').symlink_to(self.root/'missing')
        for i,raw in enumerate(('['*1200, 'bad json',json.dumps(dict(self.report,started=float('inf'))),
                                json.dumps(dict(self.report,schema=True)),json.dumps(dict(self.report,demo=False)))):
            (self.folder/f'system-harbour-session-{i}.json').write_text(raw)
        rows=r.history(self.root,True)
        self.assertEqual([row['file'] for row in rows],[valid.name])
        self.assertFalse(rows[0]['summary']['custom_cooling_validated'])
        json.dumps(rows,allow_nan=False)

    def test_failed_folder_redirect_does_not_expose_history_from_another_directory(self):
        target=self.root/'separate'
        self.folder.rename(target)
        (target/'system-harbour-session-valid.json').write_text(json.dumps(self.report))
        self.folder.symlink_to(target,target_is_directory=True)
        self.assertEqual(r.history(self.root,True),[])

    def test_large_readings_and_invalid_time_ranges_cannot_break_summary(self):
        summary=r.validation_summary(dict(samples=[dict(t=1,gpuHotspot=10**1000)]))
        self.assertEqual(summary['thermal']['gpuHotspot']['result'],'not measured')
        with self.assertRaises(ValueError):
            r.validation_summary(dict(samples=[dict(t=-1e308),dict(t=1e308)]))


class Timeline(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source='Internal selection /private/path'
        self.time=1700092810
        self.key='0'

    def send(self,action='read',demo=True,**fields):
        data=dict(action=action,source=self.source,operation='health_timeline')
        if action in ('sample','save'):data['revision']=self.key
        return r.health_timeline(self.root,demo,{**data,**fields},now=self.time)

    def enable(self,days=7):
        self.key=self.send()['revision']
        result=self.send('save',days=days,confirmed=True)
        self.key=result['revision']
        return result

    def sample(self,**extras):
        return self.send('sample',**dict(dict(group='game',metrics={'cpu':46.18,'rpm':0,'power':72},game='f'*32),**extras))

    def test_consent_revisions_and_deletion_do_not_touch_other_data(self):
        self.assertEqual(self.send(),dict(rows=[],revision='0',days=0))
        self.assertFalse(list(self.root.iterdir()))
        for days,confirmed in [(1,False),(7,1),(True,True),(30,True)]:
            with self.assertRaises(ValueError):
                self.send('save',days=days,confirmed=confirmed)
        with self.assertRaises(ValueError):self.sample()
        old=self.enable()['revision']
        self.sample()
        self.enable(1)
        with self.assertRaises(ValueError):self.sample(revision=old)
        with self.assertRaises(ValueError):self.send('clear',confirmed=False)
        for name in ['demo-storage-history.json','demo-health-trends.json','sensor-timeline.json']:
            (self.root/name).write_text('retained')
        self.assertEqual(self.send('clear',confirmed=True)['days'],0)
        self.assertEqual([p.read_text() for p in self.root.iterdir()],['retained']*3)
        with self.assertRaises(ValueError):self.sample()
        with self.assertRaisesRegex(ValueError,'preferences changed'):self.send('save',days=7,confirmed=True)
        self.assertFalse(self.enable()['rows'])

    def test_private_means_preserve_zero_and_isolate_devices(self):
        self.enable()
        row=self.sample()['rows'][0]
        self.assertEqual(row['metrics']['rpm'],0)
        self.assertNotIn('source',row)
        self.assertNotEqual(row['game'],'f'*32)
        self.assertFalse(self.send(demo=False)['rows'])
        self.assertFalse(self.send(source='other')['rows'])
        for file in self.root.iterdir():
            self.assertEqual(stat.S_IMODE(file.stat().st_mode),0o600)
            self.assertNotIn(self.source,file.read_text())
            self.assertNotIn('f'*32,file.read_text())
        self.time+=59
        self.assertFalse(self.sample()['rows'])
        self.time+=1
        self.assertEqual(self.sample()['rows'][0]['game'],row['game'])
        self.time+=61
        other=self.sample(game='e'*32)['rows'][0]
        self.assertNotEqual(other['game'],row['game'])
        self.assertEqual(len(self.send()['rows']),3)
        self.send('clear',confirmed=True)
        self.enable()
        self.assertNotEqual(self.sample()['rows'][0]['game'],row['game'])

    def test_long_gap_and_rolling_expiry_across_slots(self):
        self.enable()
        start=self.time
        for i in range(36):
            self.time=start+i*21600
            self.sample()
        rows=self.send()['rows']
        self.assertEqual(len(rows),28)
        self.assertEqual(rows[0]['t'],start+8*21600)
        self.assertEqual(len(self.enable(1)['rows']),4)
        self.time+=86400
        self.assertEqual(self.send()['rows'],[])
        self.assertEqual(len(list(self.root.iterdir())),1)
        self.sample()
        self.time+=500*86400
        self.sample()
        self.assertEqual(len(self.send()['rows']),1)

    def test_extension_after_a_long_pause_cannot_retain_expired_minutes(self):
        self.enable(1)
        self.sample()
        self.time+=2*86400
        # A second window may still hold an earlier revision with no read
        # between a long suspension and the new retention selection.
        self.assertEqual(self.send('save',days=7,confirmed=True)['rows'],[])
        self.assertFalse(list(self.root.glob('demo-sensor-timeline-*.json')))

    def test_daily_retention_and_backwards_clock_preserve_earlier_consent(self):
        import test_health39
        t=test_health39.TrendPersistence()
        t.setUp()
        self.addCleanup(t.doCleanups)
        revision=t.enable(7)
        t.sample(revision)
        before=t.file.read_bytes()
        t.clock-=1
        with self.assertRaisesRegex(ValueError,'time'):t.request('read')
        self.assertEqual(t.file.read_bytes(),before)
        with self.assertRaisesRegex(ValueError,'time'):t.sample(revision)
        self.assertEqual(t.file.read_bytes(),before)
        t.clock+=9*86400
        t.enable(90)
        self.assertFalse(t.request('read')['rows'])
        t.clock-=10*86400
        t.request('clear',confirmed=True)
        self.assertFalse(t.file.exists())

    def test_daily_edits_do_not_restore_an_old_recording_preference(self):
        import test_health39
        t=test_health39.TrendPersistence()
        t.setUp()
        self.addCleanup(t.doCleanups)
        first=t.request('save',revision='0',confirmed=True,days=7)['revision']
        t.sample(first)
        second=t.request('save',revision=first,confirmed=True,days=30)['revision']
        before=t.file.read_bytes()
        for revision in (first,True,0,None):
            with self.subTest(revision=revision),self.assertRaisesRegex(ValueError,'preferences changed'):
                t.request('save',revision=revision,confirmed=True,days=90)
            self.assertEqual(t.file.read_bytes(),before)
        t.request('clear',confirmed=True)
        with self.assertRaisesRegex(ValueError,'preferences changed'):
            t.request('save',revision=second,confirmed=True,days=7)
        self.assertFalse(t.file.exists())
        self.assertTrue(t.enable())  # old client format remains readable

    def test_daily_disable_returns_the_current_revision_for_the_next_edit(self):
        import test_health39
        t=test_health39.TrendPersistence()
        t.setUp()
        self.addCleanup(t.doCleanups)
        before=t.enable()
        t.sample(before)
        off=t.request('save',days=0,confirmed=True,revision=before)
        self.assertFalse(t.file.exists())
        self.assertEqual(off,t.request('read'))
        with self.assertRaises(ValueError):t.sample(before)
        after=t.request('save',days=7,confirmed=True,revision=off['revision'])
        self.assertFalse(after['rows'])
        self.assertNotEqual(after['revision'],before)

    def test_bad_metrics_game_and_client_time_cannot_enter_history(self):
        self.enable()
        for payload in [dict(game='private'),dict(group='idle'),dict(t=self.time),
                        dict(group='other'),dict(metrics={}),dict(metrics={'cpu':True}),
                        dict(metrics={'temp':45}),dict(metrics={'storage':40}),
                        dict(metrics={'power':float('inf')}),dict(metrics={'pump':-1}),
                        dict(metrics={'gpuLoad':100.01}),dict(metrics={'rpm':float('nan')})]:
            with self.subTest(payload=payload),self.assertRaises(ValueError):self.sample(**payload)
        self.assertFalse(self.send()['rows'])
        self.sample()
        self.time-=1
        with self.assertRaisesRegex(ValueError,'time'):self.sample()
        self.time+=1
        self.assertEqual(len(self.send()['rows']),1)

    def test_corrupt_or_redirected_file_blocks_writes(self):
        self.enable()
        self.sample()
        part=next(self.root.glob('demo-sensor-timeline-*.json'))
        data=json.loads(part.read_text())
        data[0]['metrics']['untrusted']='bad'
        part.write_text(json.dumps(data))
        with self.assertRaises(ValueError):self.send()
        self.time+=60
        with self.assertRaises(ValueError):self.sample()
        part.unlink()
        other=self.root/'private';other.write_text('never touch')
        part.symlink_to(other)
        with self.assertRaises(ValueError):self.sample()
        with self.assertRaises(ValueError):self.send('clear',confirmed=True)
        self.assertEqual(other.read_text(),'never touch')
        self.assertFalse(self.send()['days'])
        with self.assertRaisesRegex(ValueError,'Orphaned'):self.enable()
        part.unlink()
        self.send('clear',confirmed=True)
        self.assertEqual(other.read_text(),'never touch')

    def test_interruption_between_minute_and_watermark_does_not_duplicate(self):
        self.enable()
        write=r.ManagedRGB.atomic_json
        def interrupted(path,data):
            if path.name=='demo-sensor-timeline.json':raise OSError('interrupted')
            write(path,data)
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=interrupted),self.assertRaises(OSError):
            self.sample()
        self.assertFalse(self.sample()['rows'])
        self.assertEqual(len(self.send()['rows']),1)
        self.time+=60
        self.assertEqual(len(self.sample()['rows']),1)

    def test_interrupted_minute_is_counted_at_the_next_six_hour_boundary(self):
        self.enable()
        self.time=(self.time//21600+1)*21600-3
        start=self.time
        write=r.ManagedRGB.atomic_json
        def interrupted(path,data):
            if path.name=='demo-sensor-timeline.json':raise OSError('interrupted')
            write(path,data)
        with patch.object(r.ManagedRGB,'atomic_json',side_effect=interrupted),self.assertRaises(OSError):
            self.sample()
        self.time+=5
        self.assertFalse(self.sample()['rows'])
        self.time=start+59
        self.assertFalse(self.sample()['rows'])
        self.time+=1
        self.assertEqual(self.sample()['rows'][0]['t'],start+60)
        self.assertEqual([row['t'] for row in self.send()['rows']],[start,start+60])
        self.assertFalse(self.sample()['rows'])

    def test_first_utc_minute_is_throttled_even_with_a_zero_watermark(self):
        self.time=0
        self.enable()
        self.assertEqual(self.sample()['rows'][0]['t'],0)
        self.time=1
        self.assertFalse(self.sample()['rows'])
        self.time=60
        self.assertEqual(self.sample()['rows'][0]['t'],60)
        self.assertEqual(len(self.send()['rows']),2)


class Views(TestCase):
    def test_stale_trend_request_and_failed_deletion_pause_saving(self):
        import test_health39
        test_health39.WorkloadAdvice().script(r"""
const state=healthTrends;
Object.assign(state,{source:'A',loaded:'A',days:7,revision:'1',window:[{t:1}],lastSave:100});
const calls=[];
let error=false;
async function api(path,data){
 calls.push(data);
 if(error)throw Error('Storage unavailable.');
 return {days:7,revision:'2',rows:[]};
}
(async()=>{
 await requestHealthTrends('read');
 assert.deepEqual(state.window,[]);
 assert.equal(state.lastSave,0);
 $('trendDays').value='30';
 $('trendSave').onclick();
 await Promise.resolve();
 assert.equal(calls.at(-1).revision,'2');
 error=true;
 state.window=[{t:2}];
 await requestHealthTrends('clear',{confirmed:true});
 assert.equal(state.days,0);
 assert.deepEqual(state.window,[]);
 assert.match(state.lastError,/paused/i);
 assert.equal($('trendSave').disabled,true);
 assert.equal($('trendClear').disabled,false);
 error=false;
 await requestHealthTrends('read');
 assert.equal(state.lastError,'');
 assert.equal($('trendSave').disabled,false);
})().catch(e=>{console.error(e);process.exitCode=1});
""",interactive=True)

    def run_js(self,code):
        from test_dashboard20 import HTML,check_js,shutil
        if not shutil.which('node'):self.skipTest('Node required')
        helpers=HTML[HTML.index('const trendLabels='):HTML.index('function trendComparison')]
        source=HTML.split('/* Begin timeline */')[1].split('const minuteState=')[0]
        check_js(code,helpers+source)

    def test_real_minutes_no_gaps_partial_sensors_or_shared_game_labels(self):
        self.run_js(r"""
const state={enabled:true,active:'Game',debounce_samples:2,decision:{target:'Game',trigger:'nonsteam',game_ref:'A'}};
assert.equal(timelineGame(state),'A');assert.equal(timelineGame({...state,debounce_samples:1}),null);
assert.equal(timelineGame({...state,hold:{name:'Game'}}),null);assert.equal(timelineGame({...state,active:'Editing'}),null);
const series=Array.from({length:13},(_,i)=>({gameRef:'A',t:5*i,gpuLoad:50,cpuLoad:20,cpu:54,rpm:0,swapPercent:5}));
const minute=minuteMeans(series);
assert.equal(minute.group,'game');assert.equal(minute.game,'A');assert.equal(minute.metrics.rpm,0);
assert.equal(minute.metrics.swapPercent,5);assert.equal(minuteMeans(series.slice(1)),null);
assert.equal(minuteMeans(series.filter((_,i)=>i<3||i>6)),null);
series[2].rpm=null;series[7].gameRef='B';const next=minuteMeans(series);
assert.equal(next.game,null);assert.equal(next.group,'mixed');assert.ok(!('rpm' in next.metrics));
""")

    def test_session_boundaries_same_game_only_and_comparison_caveats(self):
        self.run_js(r"""
function run(t,game,load,hotspot,count=3){
 return Array.from({length:count},(_,i)=>({game,t:t+60*i,metrics:{cpuLoad:30,gpuLoad:load,gpuHotspot:hotspot,pump:1500}}));
}
const list=sessionRuns([...run(0,'A',70,74),...run(180,null,0,38),...run(360,'A',74,79),...run(540,'B',75,70),
 ...run(901,'B',44,60),...run(1400,'A',null,64),...run(1800,'A',84,79,2)]);
assert.equal(list.length,6);assert.equal(list[0].index,list[1].index);assert.notEqual(list[1].index,list[2].index);
assert.match(compareRuns(list[1],list[0]),/hotspot \+5.0 °C.*Pump 0.0 RPM/);
assert.match(compareRuns(list[1],list[0]),/Review airflow/);
assert.match(compareRuns(list[2],list[0]),/earlier session/);
assert.match(compareRuns(list[3],list[2]),/Load differs/);
assert.match(compareRuns(list[4],list[0]),/Incomplete/);
assert.match(compareRuns(list[5],list[0]),/three full minutes/);
""")

    def test_week_minutes_chart_extrema_and_csv_redaction(self):
        self.run_js(r"""
const week=Array.from({length:10080},(_,i)=>({game:'PRIVATE',t:60*(i+1),group:'game',metrics:{cpu:i===23?70:40,rpm:0}}));
const chart=minuteChart(week,'cpu',0,604800);
assert.equal(chart.count,10080);assert.equal(chart.max,70);assert.equal(chart.min,40);
assert.equal((chart.path.match(/M/g)||[]).length,380);
assert.equal(minuteChart(week,'gpuCore',0,604800),null);
const csv=minuteCSV(week.slice(0,2).concat({t:180,game:null,group:'=1+2',metrics:{cpu:'=1+3',secret:'secret'}}),true);
assert.ok(!/PRIVATE|secret|=1/.test(csv));assert.match(csv,/,demo,game,1,1,40,/);assert.match(csv,/,demo,mixed,/);
const lines=csv.trimEnd().split('\r\n');assert.equal(lines.length,4);
assert.ok(lines.every(s=>s.split(',').length===Object.keys(timelineMetrics).length+5));
""")

    def test_interruptions_missing_profile_devices_manual_stop_and_permissions(self):
        from test_dashboard20 import HTML,check_js,shutil
        if not shutil.which('node'):self.skipTest('Node required')
        helpers=HTML.split('/* Begin evidence */')[1].split('function renderEvidenceRows')[0]
        check_js("""
const edges=new Map(),link=(ok,t)=>trackHealthEdge(edges,'Kraken','Selected',ok,t);
link(true,0);link(false,1);link(false,2);link(false,3);
assert.equal(edges.get('Kraken').losses.length,1);
link(true,4);link(false,17);assert.equal(edges.get('Kraken').losses.length,1);
link(true,20);link(false,21);assert.equal(edges.get('Kraken').losses.length,2);
const s={now:25,readings:{pump:null},live:true,edges,kraken:true,hub:true,displayMatch:false,
 profile:{individualLighting:{miss:{policy:'follow'},new:{policy:'leave'},ok:{policy:'custom'}}},
 lights:[{key:'ok',ready:true}],stopped:true,devices:[{usable:false,reason:'Permission denied'}],
 ram:{accessible:false,supported:true},deps:{smartctl:'Not installed',liquidctl:'Not available'},
 service:'update_required',driver:{state:'conflict'},smbus:false,updated:true};
const rows=diagnosticReasons(s),detail=title=>rows.find(r=>r.title===title)?.detail;
assert.match(detail('Kraken interruptions'),/2 transitions/);
assert.match(detail('Active profile lighting'),/^1 included/);
assert.match(detail('OpenRGB'),/Stopped by the user/);
for(const title of ['USB access','RAM access','USB driver environment','Active profile screen','After the update','Cooler RPM','Case fan RPM','GPU authorisation','Optional components','AMD driver'])assert.ok(detail(title),title);
const paused=diagnosticReasons({...s,profile:{lightingEnabled:false},live:false,now:3700});
assert.ok(!paused.some(r=>['Kraken interruptions','Active profile lighting','Cooler RPM','Case fan RPM'].includes(r.title)));
trackHealthEdge(edges,'Kraken','Changed',false,28);assert.equal(edges.get('Kraken').losses.length,0);
""",helpers)


class Board(TestCase):
    def test_explicit_unmapped_nuvoton_snapshot_no_write_or_floating_input(self):
        from cooling_tools import motherboard_temperatures
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for i,driver in enumerate(['nct6798','nct6799','unknown']):
                folder=root/f'hwmon{i}'
                folder.mkdir()
                for name,value in [('name',driver),('temp1_input','42375'),('temp1_label','Board'),
                                   ('temp2_input','91000'),('temp2_label','CPUTIN'),
                                   ('temp3_input','71000'),('temp3_fault','1'),
                                   ('temp4_input','999999'),('temp5_input','offline'),
                                   ('temp6_input','0'),('pwm1','155')]:
                    (folder/name).write_text(value)
            before={p:p.read_bytes() for p in root.glob('*/*')}
            rows=motherboard_temperatures(root)
            self.assertEqual([v['temperature'] for v in rows],[42.4,None,None,None,None,0]*2)
            self.assertEqual(rows[0]['label'],'Board')
            self.assertTrue(all(set(v)=={'driver','channel','label','temperature'} for v in rows))
            self.assertEqual(before,{p:p.read_bytes() for p in root.glob('*/*')})
