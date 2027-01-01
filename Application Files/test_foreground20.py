"""The user and helper sides of a bounded GPU check, using only disposable fixtures."""
from pathlib import Path
import select
import shutil
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import gpu_cooling as gpu
import test_static_test as static


class ConflictStatus(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required for the fan report UI')
    def test_unavailable_conflict_status_never_records_all_clear(self):
        html=Path(__file__).with_name('interface.html').read_text()
        observation=html[html.index('async function observeFanResponse('):html.index('function gpuResult(')]
        baseline=next(line for line in html.splitlines() if line.startswith("$('gpuBaseline').onclick="))
        source="""
const assert=require('node:assert/strict'),fields={},reports=[];
const $=id=>fields[id]??={},card={pci:'demo',temperatures:{junction:50},rpm:1500,duty:40};
let reads=0,fanResponseGeneration=1,gpuControlBusy=false,staticActive=false,baselineBusy=false;
const selectedGPU=()=>card,publishFanReport=data=>reports.push(data),gpuButtons=()=>{},appendLog=()=>{};
const api=async()=>{reads++;return {gpus:[card],cooling_conflicts:null}};
"""+observation+baseline+"""
(async()=>{
 await observeFanResponse('demo',card,'reset',null,{},1,null);
 await $('gpuBaseline').onclick();
 assert.match($('gpuResponse').textContent,/could not be checked/i);
 assert.match($('gpuBaselineStatus').textContent,/could not be checked/i);
 assert.equal(reports.length,2);
 assert.equal(reads,2);
 for(const report of reports){
  assert.equal(report.samples.length,1);
  assert.equal(report.samples[0].conflicts,null);
 }
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        subprocess.run(['node','-e',source],check=True,timeout=5)

    def test_active_inactive_and_unavailable_are_distinct(self):
        for state,expected in (('active',True),('refreshing',True),('inactive',False),('failed',False),
                               ('',None),('unreadable',None)):
            with self.subTest(state=state):
                runner=Mock(return_value=Mock(stdout=state,returncode=0 if expected else 3))
                self.assertIs(gpu.lact_active(runner),expected)
        self.assertIsNone(gpu.lact_active(Mock(side_effect=subprocess.TimeoutExpired('fixture',5))))

    def test_missing_service_status_refuses_before_apply_even_with_stop_approval(self):
        import test_conflict_manager
        f=test_conflict_manager.ConflictManagerTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        with patch.object(gpu,'cooling_conflicts',return_value=[]),patch.object(gpu,'lact_active',return_value=None),\
                patch.object(gpu.Path,'is_dir',return_value=True):
            with self.assertRaisesRegex(ValueError,'LACT'):
                gpu.managed_apply('0000:03:00.0','apply',test_conflict_manager.POINTS,True,f.runner,apply=f.apply)
            f.apply.assert_not_called()
            f.runner.assert_not_called()

    def test_recovery_continues_to_check_actual_competitors(self):
        with patch.object(gpu,'operation_path',return_value=Mock()),patch.object(gpu.Path,'is_dir',return_value=True),\
                patch.object(gpu,'cooling_conflicts',return_value=[]) as active,patch.object(gpu,'lact_active',return_value=None):
            reset=Mock(return_value={'ok':True})
            gpu.managed_apply('0000:03:00.0','factory_reset',apply=reset)
            reset.assert_called_once()
            active.return_value=['coolercontrold']
            with self.assertRaisesRegex(ValueError,'competing'):
                gpu.managed_apply('0000:03:00.0','factory_reset',apply=reset)
            reset.assert_called_once()


class ForegroundStop(unittest.TestCase):
    def setUp(self):
        self.f=static.StaticDiagnosticTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.request=dict(pci=self.f.f.pci,confirmed=True,operation='static_test',points=40,check_id='test_1')
        self.stop=dict(self.request,operation='cancel_check')

    def test_only_current_check_and_gpu_can_cancel_without_waiting_for_curve_lock(self):
        def apply(*args,cancelled,**kwargs):
            self.assertTrue(gpu.CURVE_LOCK.locked())
            for extra in (dict(check_id='test_0'),dict(pci='0000:05:00.0')):
                self.assertFalse(gpu.request_fan_control(dict(self.stop,**extra))['ok'])
            self.assertFalse(cancelled())
            self.assertTrue(gpu.request_fan_control(self.stop)['ok'])
            self.assertTrue(cancelled())
            raise ValueError('cancelled before writing')
        with patch.object(gpu,'systemwide_busy',return_value=False), \
                patch.object(gpu,'detected_conflicts',return_value=[]), \
                patch.object(gpu,'operation_path',return_value=self.f.path), \
                patch.object(gpu,'_SESSION',None),patch.object(gpu,'apply_checked',side_effect=apply):
            with self.assertRaisesRegex(ValueError,'cancelled before writing'):
                gpu.request_fan_control(self.request)
        self.assertFalse(gpu.request_fan_control(self.stop)['ok'])
        self.assertFalse(gpu._ACTIVE_CHECKS)

    def test_direct_permission_has_the_same_service_preflight(self):
        with patch.object(gpu,'systemwide_busy',return_value=False), \
                patch.object(gpu,'operation_path',return_value=self.f.path), \
                patch.object(gpu,'_SESSION',None),patch.object(gpu,'apply_checked') as apply, \
                patch.object(gpu,'cooling_conflicts',return_value=[]), \
                patch.object(gpu,'lact_active',return_value=None),patch.object(gpu.Path,'is_dir',return_value=True):
            with self.assertRaisesRegex(ValueError,'LACT'):
                gpu.request_fan_control(self.request)
            apply.assert_not_called()
        self.assertFalse(gpu._ACTIVE_CHECKS)

    def test_cancellation_does_not_apply_to_recovery_or_demo_or_bypass_approval(self):
        with patch.object(gpu,'_request_fan_control') as action:
            for data,demo in [(dict(self.request,operation='factory_reset'),False),
                              (self.stop,True),(dict(self.stop,confirmed=1),False),
                              (dict(self.stop,check_id=''),False),(dict(self.stop,pci='../bad'),False)]:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    gpu.request_fan_control(data,demo)
            action.assert_not_called()

    def test_response_cancellation_reports_failure_and_respects_competitors(self):
        for active in ([],['another controller']):
            reset=Mock(return_value={'ok':False,'message':'Reset failed.'})
            result=gpu.response_guard(self.f.dev,'minimum_pwm',40,{'ok':True},
                lambda:active,lambda _:self.f.obs(),lambda _:None,reset,cancelled=lambda:True)
            self.assertFalse(result['ok'])
            if active:
                reset.assert_not_called()
                self.assertEqual(result['response_check']['status'],'conflict')
            else:
                reset.assert_called_once()
                self.assertEqual(result['response_check']['status'],'cancelled')
                self.assertIn('Reset failed',result['message'])

    def test_cancel_before_approved_service_stop_leaves_service_alone(self):
        runner=Mock()
        with patch.object(gpu,'operation_path',return_value=self.f.path), self.assertRaisesRegex(ValueError,'cancelled'):
            gpu.managed_apply(self.f.f.pci,'static_test',40,True,runner,lambda:['lactd.service'],
                              cancelled=lambda:True)
        runner.assert_not_called()

    def test_session_half_close_cancels_running_verification_and_returns_recovery(self):
        # Run the actual session protocol as a normal child with temporary
        # data, no sockets, no authorisation prompt and no hardware paths.
        fixture=r"""
import sys,time
sys.path.insert(0,sys.argv[1])
import gpu_cooling as gpu
from test_static_test import StaticDiagnosticTests
f=StaticDiagnosticTests()
f.setUp()
def check(pci,operation,points,conflicts,*,cancelled,**kwargs):
    def pause(seconds):
        print('sampling',file=sys.stderr,flush=True)
        until=time.monotonic()+4
        while not cancelled():
            if time.monotonic()>until: raise OSError('cancel did not arrive')
            time.sleep(.01)
    return gpu.static_test(f.dev,f.path,points,f.writer,conflicts,lambda _:f.obs(),
                           pause,f.reset,cancelled=cancelled)
gpu.systemwide_busy=lambda:False
gpu.operation_path=lambda *_:f.path
gpu.managed_apply=lambda pci,op,points,stop,apply,cancelled:apply(pci,op,points,lambda:[])
gpu.apply_checked=check
try:
    gpu.serve_admin_session()
    f.reset.assert_called_once_with(f.dev)
finally:
    f.doCleanups()
"""
        with subprocess.Popen([sys.executable,'-IB','-c',fixture,str(Path(__file__).resolve().parent)],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0) as proc:
            with patch.object(gpu,'_SESSION',proc),patch.object(gpu,'_SESSION_IDLE_SECONDS',0):
                def cancel_during_sample(*args,**kwargs):
                    def stop():
                        if select.select([proc.stderr],[],[],0)[0]:
                            self.assertEqual(proc.stderr.readline(),b'sampling\n')
                            self.assertTrue(gpu.request_fan_control(self.stop)['ok'])
                        return kwargs['cancelled']()
                    return original(*args,cancelled=stop)
                original=gpu.session_request
                with patch.object(gpu,'operation_path',return_value=self.f.path), \
                        patch.object(gpu,'systemwide_busy',return_value=False), \
                        patch.object(gpu,'permanent_available',return_value=False), \
                        patch.object(gpu.shutil,'which',return_value='/unused'), \
                        patch.object(gpu,'session_request',side_effect=cancel_during_sample):
                    result=gpu.request_fan_control(self.request)
                self.assertFalse(result['ok'])
                self.assertFalse(result['admin_session'])
                self.assertIsNone(gpu._SESSION)
                self.assertEqual(result['response_check']['status'],'cancelled')
                self.assertTrue(result['response_check']['recovery']['ok'])
            self.assertEqual(proc.wait(timeout=3),0,proc.stderr.read().decode())
