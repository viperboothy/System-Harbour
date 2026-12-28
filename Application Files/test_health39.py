"""Local trend store and read-only workload preview using synthetic samples."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest import TestCase, mock

from game_profiles import default_profile
from reliability import health_trends, session_hint, validate_backup


class TrendPersistence(TestCase):
    def setUp(self):
        storage = tempfile.TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.config = Path(storage.name)
        self.file = self.config / 'health-trends.json'
        self.clock = 1000 * 86400

    def request(self, action, source='test-card', demo=False, **extra):
        return health_trends(self.config, demo, dict(operation='health_trends',
                             action=action, source=source, **extra), now=self.clock)

    def enable(self, days=7, demo=False):
        return self.request('save',days=days,confirmed=True,demo=demo)['revision']

    def sample(self, revision, metrics=None, **kwargs):
        return self.request('sample',revision=revision, group='idle',
                            metrics={'rpm':0} if metrics is None else metrics, **kwargs)

    def test_disabled_until_confirmed_with_manual_deletion(self):
        self.assertEqual(self.request('read')['days'],0)
        with self.assertRaises(ValueError): self.sample('0')
        with self.assertRaises(ValueError): self.request('save',days=7,confirmed=1)
        self.assertFalse(self.file.exists())
        revision = self.enable()
        self.sample(revision)
        with self.assertRaises(ValueError): self.request('clear',confirmed=False)
        self.assertTrue(self.file.exists())
        self.assertEqual(self.request('clear',confirmed=True)['days'],0)
        self.assertFalse(self.file.exists())
        with self.assertRaises(ValueError): self.sample(revision)

    def test_separate_gpu_and_demo_data_throttle_and_valid_zero(self):
        revision = self.enable()
        result=self.sample(revision,{'rpm':0,'gpuHotspot':30})
        self.assertEqual(result['rows'][0]['metrics']['rpm'],[0,1])
        self.assertNotIn('test-card',self.file.read_text())
        self.clock+=30
        self.sample(revision,{'rpm':1200})
        self.clock+=30
        day = self.sample(revision, {'rpm':500})['rows'][0]
        self.assertEqual(day['metrics'],{'rpm':[250,2],'gpuHotspot':[30,1]})
        self.assertFalse(self.request('read',source='other-GPU')['rows'])
        self.assertEqual(self.request('read',demo=True)['days'],0)
        demo_revision=self.enable(demo=True)
        self.sample(demo_revision,{'rpm':790},demo=True)
        self.assertEqual(self.request('read')['rows'][0],day)

    def test_retention_expiry_reduction_and_revocation(self):
        revision = self.enable(90)
        self.sample(revision)
        self.clock+=10*86400
        self.assertTrue(self.request('read')['rows'])
        next_revision = self.enable(7)
        self.assertFalse(self.request('read')['rows'])
        with self.assertRaises(ValueError): self.sample(revision)
        self.sample(next_revision)
        self.clock+=6*86400
        self.assertEqual(len(self.request('read')['rows']),1)
        self.clock+=86400
        self.assertFalse(self.request('read')['rows'])
        self.assertEqual(json.loads(self.file.read_text())['rows'],[])
        self.enable(0)
        self.assertFalse(self.file.exists())

    def test_reject_bad_values_oversized_files_and_symlinks(self):
        rev = self.enable()
        for m in ({'rpm':True},{'gpuHotspot':float('nan')},{'gpuDuty':101},
                  {'gpuLoad':-1},{'pump':None},{'profile':'private'},{}):
            with self.assertRaises(ValueError): self.sample(rev,m)
        for days in (True,-1,91,'30',30.0):
            with self.assertRaises(ValueError): self.enable(days)
        self.file.write_text(' '*(2*1024*1024+1))
        with self.assertRaises(ValueError): self.request('read')
        self.request('clear',confirmed=True)
        other=self.config/'other'
        other.write_text('preserve')
        self.file.symlink_to(other)
        with self.assertRaises(ValueError): self.request('clear',confirmed=True)
        self.assertEqual(other.read_text(),'preserve')

    def test_session_indication_is_bounded_and_demo_separate(self):
        with mock.patch.dict('os.environ',{},clear=True):
            self.assertIn('unavailable',session_hint())
        with mock.patch.dict('os.environ',{'DESKTOP_SESSION':'gamescope'},clear=True):
            self.assertIn('unconfirmed',session_hint())
            self.assertEqual(session_hint(True),'Demo session')
        with mock.patch.dict('os.environ',{'XDG_CURRENT_DESKTOP':'KDE'},clear=True):
            self.assertIn('Desktop',session_hint())

    def test_import_cannot_authorise_profile_display(self):
        profiles={'profiles':{'Default':default_profile()},'enabled':True,'games':{},
                  'desktop':'Default','auto_display':True,'auto_brightness':True}
        imported=validate_backup(dict(schema=1,demo=False,profiles=profiles,controls={}),False)
        for key in ('enabled','auto_display','auto_brightness'):
            self.assertIs(imported['profiles'][key],False)


class WorkloadAdvice(TestCase):
    def script(self, code, interactive=False):
        if not shutil.which('node'):
            self.skipTest('Node required')
        html=Path(__file__).with_name('interface.html').read_text()
        end='// In-memory, preview-only simulator:' if interactive else 'const healthTrends='
        js=html[html.index('const trendLabels='):html.index(end)]
        if interactive:
            js="const elements={},$=id=>elements[id]??={textContent:'',value:'rpm',replaceChildren(){}};"+js
        proc=subprocess.run(['node','-e','const assert=require("node:assert/strict");'+js+code],
                            capture_output=True,text=True,timeout=10)
        self.assertEqual(proc.returncode,0,proc.stderr)

    def test_comparable_windows_and_missing_readings(self):
        self.script(r"""
        const base={gpuPCI:'card',gpuLoad:15,cpuLoad:10,rpm:0};
        const run=Array.from({length:21},(_,i)=>({...base,t:i*3}));
        assert.equal(trendWindowSummary(run.slice(0,-1)),null);
        assert.equal(trendWindowSummary(run.filter(r=>r.t<=18||r.t>=30)),null);
        const idle=trendWindowSummary(run);
        assert.equal(idle.group,'idle');assert.equal(idle.metrics.rpm,0);
        assert(!('liquid' in idle.metrics));
        assert.equal(trendWindowSummary(run.map(r=>({...r,gpuLoad:90}))).group,'high');
        assert.equal(trendWindowSummary(run.map(r=>({...r,game:true}))).group,'game');
        const mixed=trendWindowSummary(run.map((r,i)=>i?{...r,gpuLoad:null}:r));
        assert.equal(mixed.group,'mixed');assert(!('gpuLoad' in mixed.metrics));
        const days=[{date:'2026-01-01',group:'idle',metrics:{rpm:[30,5]}},
                    {date:'2026-01-02',group:'idle',metrics:{rpm:[60,6]}},
                    {date:'2026-01-01',group:'game',metrics:{rpm:[200,2]}}];
        const lines=trendComparison(days,'rpm');
        assert.equal(lines.length,2);assert.match(lines[0],/\+30.0/);
        assert(!lines[1].includes('since'));
        """)

    def test_preview_stops_on_missing_inputs_activity_or_warning(self):
        self.script(r"""
        const sample={gpuHotspot:38,gpuLoad:15,cpuLoad:10,rpm:700,gpuDuty:40};
        assert.equal(trendCalibrationIssue(sample,true,false,false),'');
        for(const bad of [{gpuDuty:null},{gpuHotspot:70},{gpuMemory:90},{gpuLoad:50},{rpm:-1}])
          assert(trendCalibrationIssue({...sample,...bad},true,false,false));
        for(const state of [[false,false,false],[true,true,false],[true,false,true]])
          assert(trendCalibrationIssue(sample,...state));
        """)

    def test_controller_free_preview_and_zero_hardware_api_calls(self):
        self.script(r"""
        const hardware={selected:{'nzxt-kraken':'fixture'}},gameState={enabled:true,trigger:'game'},
              document={hidden:false},gpuRecoveryNeeded=new Map(),detectedGPUFeatures={};
        const staticActive=false,systemwideActive=false,systemwideState='inactive',systemwideBusy=false,
              gpuControlBusy=false,cpuBoostActive=false,busy=false,telemetryTransportFailed=false,
              krakenReady=true,krakenFound=true;
        const card={pci:'A',fan_control:{suggested:[[30,30],[85,100]]}};
        let row={t:100,gpuPCI:'A',gpuHotspot:44,rpm:750,gpuLoad:7,gpuDuty:36,cpuLoad:4};
        function selectedGPU(){return card}
        function gpuCurveValid(){return true}
        function healthObservations(){return []}
        function lactApprovalState(){return {}}
        function fanObservation(){return null}
        function latestMonitoring(){return row}
        const operations=[];
        async function api(path,data){
          assert.equal(path,'/api/reliability');assert.equal(data.operation,'health_trends');
          operations.push(data.action);return {days:0,revision:'0',session:'Fixture',rows:[]};
        }
        (async()=>{
          observeHealthTrends(row,{cpu_percent:3,rss_bytes:10485760},0);
          await Promise.resolve();
          $('trendPreview').onclick();
          for(let i=1;i<=20;i++){
            row={...row,t:100+i*3};
            observeHealthTrends(row,{cpu_percent:3,rss_bytes:10485760},i*3);
          }
          assert.match($('trendWorkload').textContent,/Game profile/);
          assert.match($('trendPreviewResult').textContent,/750 RPM/);
          assert.match($('trendPreviewResult').textContent,/No settings applied/);
          assert.match($('trendPerformance').textContent,/60 monitor attempts/);
          assert.deepEqual(operations,['read']);
          $('trendPreview').onclick();
          $('trendCancel').onclick();
          assert.equal(healthTrends.preview,null);
          $('trendPreview').onclick();
          observeHealthTrends(null);
          assert.equal(healthTrends.preview,null);
          assert($('trendPreview').disabled);
          assert.equal(healthTrends.window.length,0);
          assert.match($('trendWorkload').textContent,/unavailable/);
        })().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>clearTimeout(healthTrends.stale));
        """,interactive=True)

    def test_compatibility_and_insufficient_observation(self):
        self.script(r"""
        const history=[{t:0,hidden:false,cpu:1,memory:30,polls:4},
          {t:3,hidden:false,cpu:3,memory:40,polls:6},
          {t:30,hidden:true,cpu:1,memory:20,polls:10}];
        const summary=trendPerformance(history);
        assert.match(summary,/Visible · 2% CPU · 35 MiB · — monitor/);
        assert.match(summary,/Hidden · 1% CPU · 20 MiB · — monitor/);
        assert.equal(trendPerformance([]),'');
        assert(!trendPerformance(history).includes('NaN'));
        assert.equal(trendCalibrationIssue(null,false,false,false).includes('Waiting'),true);
        """,interactive=True)
