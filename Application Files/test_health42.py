"""Synthetic monitoring, test interlock and cooling recovery regression tests."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import cooling_tools
import gpu_cooling
import storage_health
import storage_history
import test_master_cooling as master
import test_static_test as static
import test_supervised_static as supervised
import test_v1882 as nzxt
import test_v190beta10 as smart


class StorageTests(unittest.TestCase):
    def test_denial_visible_alongside_fresh_cache(self):
        denied = dict(smart.ROW, access_denied=True, detail='Denied')
        with patch('storage_health.discover', return_value=[smart.ROW]), \
             patch('storage_health.check_drive', return_value=denied) as check, \
             patch('storage_health.shutil.which', return_value='smartctl'), \
             patch('storage_health.bus_read', return_value=smart.fixtures()), \
             patch('storage_health.trusted_system_tool', return_value=None), \
             patch('storage_health.time.time', return_value=1000):
            result = storage_health.scan()['drives'][0]
        check.assert_called_once_with(smart.ROW, 'smartctl')
        self.assertEqual(result['state'], 'observed')
        self.assertEqual(result['smart_updated'], 990)
        self.assertEqual(result['direct_detail'], 'Denied')
        self.assertTrue(result['access_denied'])

    def test_cache_does_not_hide_direct_warning(self):
        alert = dict(smart.ROW, state='attention')
        cached = dict(smart.ROW, state='observed')
        self.assertIs(storage_health.with_cached_result(alert, cached), alert)

    def test_history_policy_retention_and_privacy(self):
        with tempfile.TemporaryDirectory() as folder:
            for count, confirmed in [(30, False), (True, True), (-1, True), (10.0, True)]:
                with self.assertRaises(ValueError):
                    storage_history.set_limit(folder, False, count, confirmed)
            storage_history.set_limit(folder, False, 10, True)
            for i in range(12):
                sample = dict(checked=i, demo=False, drives=[dict(smart.ROW, serial='private')])
                storage_history.record(folder, False, sample)
            rows = storage_history.history(folder, False)
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[0]['checked'], 2)
            self.assertNotIn('serial', rows[0]['drives'][0])
            storage_history.set_limit(folder, False, 0, True)
            storage_history.record(folder, False, sample)
            self.assertEqual(storage_history.limit(folder, True), 60)
            storage_history.set_limit(folder, False, 60, True)
            self.assertEqual(storage_history.history(folder, False), [])

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_live_cache_expiry_and_clock_change(self):
        html = Path(__file__).with_name('interface.html').read_text()
        code = html[html.index('function datedStorage('):html.index('function refreshStorageAge(')]
        subprocess.run(['node', '-e', code + """
            const assert=require('node:assert/strict');
            const d={state:'observed',smart_updated:1000,direct_detail:'Denied'};
            assert.equal(datedStorage(d,1900).state,'observed');
            assert.match(datedStorage(d,1900).detail,/Denied/);
            assert.equal(datedStorage(d,1901).state,'unknown');
            assert.equal(datedStorage(d,994).state,'unknown');
            assert.equal(datedStorage({...d,state:'attention'},1901).state,'attention');
        """], check=True, timeout=10)


class CoolingTests(unittest.TestCase):
    def test_supervision_gap_recovers_exactly_once(self):
        f = supervised.SupervisedStaticTests()
        f.setUp()
        f.now = 12
        self.assertFalse(f.watch.heartbeat()['holding'])
        self.assertFalse(f.watch.tick()['holding'])
        f.reset.assert_called_once_with(f.dev)

    def test_missing_previous_memory_reading(self):
        f = supervised.SupervisedStaticTests()
        f.setUp()
        original = f.observe.return_value
        f.observe.return_value = dict(original, memory_temperature=51)
        self.assertTrue(f.watch.tick()['holding'])
        f.observe.return_value = original
        self.assertFalse(f.watch.tick()['holding'])
        f.reset.assert_called_once_with(f.dev)

    def test_malformed_readings_rejected(self):
        good = dict(hotspot=48, fan_rpm=1500, pwm_raw=100, pwm_max=255)
        self.assertFalse(gpu_cooling.invalid_idle_reading(good))
        for key, value in [('hotspot', float('nan')), ('fan_rpm', False), ('pwm_raw', 300),
                           ('pwm_max', -1), ('memory_temperature', '55'), ('utilization', 80)]:
            self.assertTrue(gpu_cooling.invalid_idle_reading({**good, key:value}))

    def test_sleep_during_idle_check_forces_factory_reset(self):
        f = static.StaticDiagnosticTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        with patch('gpu_cooling.lease_clock', side_effect=[0, 0, 15]):
            result = f.run_test()
        self.assertFalse(result['ok'])
        self.assertEqual(result['response_check']['status'], 'safety_stop')
        f.reset.assert_called_once_with(f.dev)

    def test_cancelled_before_first_command(self):
        controller = nzxt.c_fake(nzxt.RAD)
        cancel = threading.Event()
        cancel.set()
        settings = dict(group='radiator', confirmed=True, radiator_confirmed=True)
        result = cooling_tools.calibrate(controller, settings, sleep=lambda _:None, cancel=cancel)
        self.assertFalse(result['ok'])
        self.assertEqual([c.args[0] for c in controller.run.call_args_list], [['status']])

    def test_cancelled_after_first_write_recovers(self):
        controller = nzxt.c_fake(nzxt.RAD)
        cancel = threading.Event()
        settings = dict(group='radiator', confirmed=True, radiator_confirmed=True)
        with patch.object(cancel, 'wait', return_value=True):
            result = cooling_tools.calibrate(controller, settings, sleep=lambda _:None, cancel=cancel)
        self.assertFalse(result['ok'])
        self.assertTrue(result['recovery_rpm_observed'])
        self.assertEqual(controller.run.call_args_list[-2].args[0], ['set','fan','speed','100'])

    def test_close_interrupts_and_waits_for_recovery(self):
        guard = cooling_tools.FanTests()
        started, recovered = threading.Event(), threading.Event()
        def run():
            started.set()
            if guard.cancel.wait(2):
                recovered.set()
        worker = threading.Thread(target=guard.run, args=(run,))
        worker.start()
        self.assertTrue(started.wait(1))
        with self.assertRaises(ValueError):
            guard.run(run)
        guard.close()
        self.assertTrue(recovered.is_set())
        worker.join(1)
        self.assertFalse(worker.is_alive())
        with self.assertRaises(ValueError):
            guard.run(run)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_master_confirmation_and_setting_changes(self):
        master.MasterCoolingTests().run_js("""
            confirmHardwareTest=async()=>false;
            await masterCoolingApply();assert.equal(calls.length,0);
            confirmHardwareTest=async()=>{$('masterGPU').checked=false;return true};
            await masterCoolingApply();assert.equal(calls.length,0);
            centreWorking=true;confirmHardwareTest=async()=>true;
            await masterCoolingApply();assert.equal(calls.length,0);
        """)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_manual_profile_owner_can_request_cooling_review(self):
        logic = master.HTML[master.HTML.index('async function applyProfileCooling('):
                            master.HTML.index('function showProfileLighting(')]
        master.MasterCoolingTests().run_js(logic + """
            gameProfileBusy=true;
            let reviews=0;
            confirmHardwareTest=async()=>{reviews++;return true};
            await masterCoolingApply();assert.equal(reviews,0);
            await applyProfileCooling({preset:'balanced',radiator:true,caseFans:false,gpu:false,
              radiatorFloor:null,gpuFloor:null,caseFloor:null,stopTemp:26},true);
            assert.equal(reviews,1);
            assert.deepEqual(calls.map(x=>x[0]),['kraken_status','cooling']);
        """)

class MonitoringTests(unittest.TestCase):
    def test_sample_spanning_sleep_is_stale(self):
        from controller import LiveMonitor
        monitor = LiveMonitor.__new__(LiveMonitor)
        monitor.guard = threading.Lock()
        monitor.interval = 1
        monitor.result = {'readings': {}}
        monitor.sampled_at = 100
        for now in (99, 109):
            with patch('controller.monitoring_clock', return_value=now):
                self.assertTrue(monitor.snapshot()['stale'])

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_expired_poll_and_uninterrupted_write(self):
        html = Path(__file__).with_name('interface.html').read_text()
        code = html[html.index('async function api(path,'):html.index('async function action(name,')]
        code += html[html.index('function recentReport('):html.index('function driverRecommendation(')]
        subprocess.run(['node', '-e', code + """
            const assert=require('node:assert/strict'),token='fake';
            let now=1000,delay=12000,signal=null;
            Date.now=()=>now;
            async function fetch(path,options){
              now+=delay;signal=options.signal;return {ok:true,json:async()=>({})};
            }
            (async()=>{
              await assert.rejects(api('/api/gpu'),/expired/);
              await api('/api/action',{action:'test'});assert.equal(signal,undefined);
              delay=-1;await assert.rejects(api('/api/live'),/expired/);
              delay=300;const started=now;assert.equal((await api('/api/gpu')).sampleStarted,started);
            })().catch(e=>{console.error(e);process.exit(1)});
        """], check=True, timeout=10)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_like_for_like_advice_and_visibility(self):
        import test_health39
        test_health39.WorkloadAdvice().script(r"""
            const metrics={cpuLoad:10,gpuLoad:11,gpuHotspot:42,rpm:600};
            const day={group:'idle',date:'2026-02-01',metrics:{cpuLoad:[8,2],gpuLoad:[11,2],gpuHotspot:[40,2],rpm:[750,2]}};
            const now=Date.parse('2026-02-02T01:00:00Z')/1000;
            const evidence=(group='idle',m=metrics,rows=[day])=>trendEvidence({group,metrics:m},rows,now);
            assert.match(evidence(),/01\/02\/2026 UTC.*Hotspot \+2.0.*-150.0 RPM/);
            assert.equal(evidence('game'),'');
            assert.equal(evidence('idle',metrics,[{...day,date:'2026-02-02'}]),'');
            assert.equal(evidence('idle',{...metrics,cpuLoad:null}),'');
            assert.match(evidence('idle',{...metrics,gpuLoad:32}),/Load differs/);
            const split=Array.from({length:7},(_,index)=>({hidden:!!(index%2),polls:index*3,t:index*3}));
            assert.doesNotMatch(trendPerformance(split),/60 monitor attempts/);
            assert(trendCalibrationIssue({...metrics,cpuLoad:null,gpuDuty:25},true,false,false));
        """,interactive=True)

class TestApprovalScope(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_master_does_not_grant_individual_permission(self):
        master.MasterCoolingTests().run_js("""
            $('masterRadiator').checked=$('masterCase').checked=false;
            $('gpuFanConfirm').checked=false;
            let accepted=null;
            renderGPUCurve=points=>{gpuCurveValues=()=>points};
            gpuFanAction=async(op,review)=>{
              assert.equal(op,'curve_hold');
              assert.equal($('gpuFanConfirm').checked,false);
              assert(masterCurveApproved(review));
              assert(!masterCurveApproved({...review,pci:'different'}));
              assert(!masterCurveApproved({...review,points:[]}));
              accepted=review;return {ok:true,holding:true};
            };
            await masterCoolingApply();
            assert(accepted);assert(!masterCurveApproved(accepted));
            assert.equal($('gpuFanConfirm').checked,false);
        """)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_target_change_during_master_preflight(self):
        master.MasterCoolingTests().run_js("""
            const dispatch=action;
            action=async(name,settings)=>{
              const result=await dispatch(name,settings);
              if(name==='kraken_status')hardware.selected.kraken='replacement';
              return result;
            };
            await masterCoolingApply();
            assert.deepEqual(calls.map(x=>x[0]),['kraken_status']);
        """)

    def test_cancel_between_outputs_recovers_only_touched_header(self):
        import test_v1872 as fans
        device=fans.controller(fans.CASE)
        device.fan_tests=cooling_tools.FanTests()
        dispatch=device.run.side_effect
        def stop_after_first(args,role):
            if args==['set','fan1','speed','40']:
                device.fan_tests.cancel.set()
            return dispatch(args,role)
        device.run.side_effect=stop_after_first
        results=[]
        device.static_nzxt_test(fans.request('case'),results)
        self.assertTrue(any(not entry['ok'] for entry in results))
        self.assertEqual([cmd for cmd in fans.commands(device) if cmd[0]=='set'],
                         [['set','fan1','speed','40'],['set','fan1','speed','100']])

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_all_static_freezes_duty_and_available_groups(self):
        code = master.HTML[master.HTML.index('async function runStaticTests('):
                           master.HTML.index('for(const [slider,output]')]
        master.MasterCoolingTests().run_js(code + """
            let staticTestBatch=false,coolingCancelled=false;
            let ready=['gpu','radiator'];
            const staticTestAvailable=name=>ready.includes(name),staticTestReason=()=>null;
            function refreshStaticTests(){}
            $('allStaticDuty').value='45';$('gpuStaticSpeed').min='40';
            $('staticTestConfirm').checked=$('hubConfirm').checked=true;
            gpuFanAction=async()=>{
              assert.equal($('gpuStaticSpeed').value,'45');
              $('allStaticDuty').value='80';
              ready.push('case');
              return {ok:true};
            };
            await runStaticTests('all');
            assert.equal(calls.length,1);
            const [op,settings]=calls[0];
            assert.equal(op,'static_nzxt_test');assert.equal(settings.duty,45);
            assert.equal(settings.group,'radiator');
            assert.match($('staticTestStatus').textContent,/unavailable at review/);
        """)
