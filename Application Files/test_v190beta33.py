"""Qualified GPU auto-start: controller/backend mocks; no privileged or physical writes."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from game_profiles import GameProfiles, default_profile
from reliability import StartupGPU, save_startup, startup_gpu_signature, startup_gpu_idle, startup_gpu_target, apply_pending, stage_backup, write_backup, read_json
import gpu_cooling as gpu

PCI='0000:03:00.0'
POINTS=[[40,40],[50,50],[60,65],[70,85],[80,100]]
SPEC={'points':POINTS,'zero':False}
IDENT={'pci':PCI,'kernel':'test','device':'0x7550'}
OBS={'hotspot':40,'memory_temperature':60,'utilization':5,'fan_rpm':900,'pwm_raw':102,'pwm_max':255,'zero_rpm_enabled':False}
RAW='\n'.join(f'{i}: {t}C {d}%' for i,(t,d) in enumerate(POINTS))+'\nFAN_CURVE(hotspot temp): 30C 85C\nFAN_CURVE(fan speed): 15% 100%'

class AutoGPUStartupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        prefs={'rememberAuthorisationSelections':True,'gpuRememberAdmin':True,'authorisationDraft':{'gpuFanConfirm':True,'gpuSystemwideConfirm':True}}
        self.c=SimpleNamespace(config=Path(tmp.name),demo=False,control_preferences=prefs)
        self.p=GameProfiles(self.c)
        self.server=SimpleNamespace(controller=self.c,profiles=self.p,startup_lighting_attempted=True)
        self.p.active='Default';save_startup(self.c.config,False,{'enabled':True,'name':'Default'},self.p.state()['profiles'])
        self.s=StartupGPU(self.server,True)
        self.live=Mock(return_value={'state':'active','systemwide':True,'holding':True,'detail':{'pci':PCI,'profile':SPEC,'response_state':'matching'}})
        self.request=Mock(return_value={'ok':True,'systemwide':True,'holding':False})
        self.target=Mock(return_value=(IDENT,SPEC));self.obs=Mock(return_value=OBS.copy());self.conflicts=Mock(return_value=[])
        for target,obj in [('reliability.startup_gpu_target',self.target),('gpu_cooling.systemwide_status',self.live),('gpu_cooling.session_request',self.request),('gpu_cooling.permanent_state',Mock(return_value='ready')),('gpu_cooling.amd_device',Mock(return_value=Path('/fake'))),('gpu_cooling.curve_path',Mock(return_value=Path('/fake/curve'))),('gpu_cooling.read',Mock(return_value=RAW)),('gpu_cooling.fan_observation',self.obs),('gpu_cooling.detected_conflicts',self.conflicts),('gpu_cooling._SESSION',None)]:
            p=patch(target,obj);p.start();self.addCleanup(p.stop)

    def arm(self):
        result=self.s.arm({'confirmed':True,'pci':PCI})
        self.assertTrue(result['enabled'])
        self.request.assert_not_called()
        return result

    def new_launch(self,manual=True):
        self.live.return_value={'state':'inactive','systemwide':False}
        self.s=StartupGPU(self.server,manual)
        return self.s

    def test_one_time_start_uses_only_permanent_helper(self):
        self.arm();self.new_launch()
        r=self.s.start(True);self.assertIn('launched',r['message']);self.assertTrue(r['attempted'])
        args=self.request.call_args.args
        self.assertEqual(args[0],'permanent');self.assertIsNone(args[1])
        self.assertEqual(json.loads(args[2]),{'operation':'systemwide_start','pci':PCI,'points':SPEC,'stop_lact':False})
        self.s.start(True);self.assertEqual(self.request.call_count,1)

    def test_no_start_when_disabled_demo_or_unqualified(self):
        self.s.start(True);self.request.assert_not_called()
        self.assertFalse(self.s.state()['enabled'])
        self.c.demo=True;self.s=StartupGPU(self.server,True)
        self.assertFalse(self.s.start(True)['enabled'])
        with self.assertRaises(ValueError):self.s.arm({'confirmed':True,'pci':PCI})
        self.request.assert_not_called()

    def test_arm_needs_physical_confirmation_exact_verified_response(self):
        with self.assertRaises(ValueError):self.s.arm({'confirmed':False,'pci':PCI})
        for state in [
            {'state':'active','holding':False,'detail':{}},
            {'state':'active','holding':True,'detail':{'pci':PCI,'profile':SPEC,'response_state':'checking'}},
            {'state':'active','holding':True,'detail':{'pci':'0000:04:00.0','profile':SPEC,'response_state':'matching'}},
            {'state':'active','holding':True,'detail':{'pci':PCI,'profile':{'points':POINTS,'zero':True},'response_state':'matching'}},
        ]:
            self.live.return_value=state
            with self.assertRaises(ValueError):self.s.arm({'confirmed':True,'pci':PCI})
            self.assertFalse(self.s.state()['enabled'])
        self.request.assert_not_called()

    def test_no_login_hidden_retry_or_early_attempt(self):
        self.arm();self.new_launch(False)
        self.assertIn('manually opened',self.s.start(True)['message'])
        self.new_launch();self.assertIn('manually opened',self.s.start(False)['message'])
        self.s.start(True);self.request.assert_not_called()
        self.new_launch();self.server.startup_lighting_attempted=False
        self.assertTrue(self.s.start(True)['pending']);self.assertFalse(self.s.attempted)
        self.server.startup_lighting_attempted=True
        self.assertIn('launched',self.s.start(True)['message']);self.assertEqual(self.request.call_count,1)

    def test_skip_if_profile_modified_or_inactive_or_driver_changed(self):
        self.arm()
        self.new_launch();self.p.active='Other'
        self.assertIn('profile changed',self.s.start(True)['message'])
        self.p.active='Default';self.new_launch();self.target.return_value=({**IDENT,'kernel':'new'},SPEC)
        self.assertIn('GPU, kernel or curve changed',self.s.start(True)['message'])
        self.target.return_value=(IDENT,SPEC)
        self.new_launch();d=self.p.state();d['profiles']['Default']['cooling']['gpuFloor']=50;self.p.save(d)
        self.assertIn('profile changed',self.s.start(True)['message']);self.request.assert_not_called()

    def test_skip_unknown_or_busy_gpu_and_competing_software(self):
        self.arm()
        for obs in [{**OBS,'hotspot':None},{**OBS,'memory_temperature':None},{**OBS,'utilization':None},{**OBS,'utilization':50},{**OBS,'hotspot':70},{**OBS,'memory_temperature':90},{**OBS,'fan_rpm':None}]:
            self.new_launch();self.obs.return_value=obs
            self.assertIn('not confirmed idle',self.s.start(True)['message'])
        self.obs.return_value=OBS;self.new_launch();self.conflicts.return_value=['lactd.service']
        self.assertIn('Competing GPU',self.s.start(True)['message']);self.request.assert_not_called()

    def test_no_password_no_restart_existing_service_no_grant_from_profile(self):
        self.arm();self.new_launch()
        with patch('gpu_cooling.permanent_state',return_value='not_installed'):
            self.assertIn('No password prompt',self.s.start(True)['message'])
        self.new_launch();self.live.return_value={'state':'active','systemwide':True,'holding':True}
        self.assertIn('already running',self.s.start(True)['message'])
        self.new_launch();self.c.control_preferences['gpuRememberAdmin']=False
        self.assertIn('Save the GPU',self.s.start(True)['message'])
        self.request.assert_not_called()

    def test_disable_preserves_running_service(self):
        self.arm();r=self.s.disable()
        self.assertFalse(r['enabled']);self.assertIn('stopped separately',r['message'])
        self.new_launch();self.assertFalse(self.s.start(True)['enabled']);self.request.assert_not_called()

    def test_unrelated_lighting_edits_do_not_break_qualification(self):
        self.arm()
        d=self.p.state();d['profiles']['Default']['color']='123456';d['profiles']['Default']['cooling']['radiatorFloor']=75;self.p.save(d)
        self.new_launch();self.assertIn('launched',self.s.start(True)['message'])

    def test_restore_disables_startup_cooling(self):
        self.arm()
        backup=write_backup(self.c.config,False,self.p.state(),self.c.control_preferences)
        stage_backup(self.c.config,False,read_json(backup))
        apply_pending(self.c.config,False)
        self.assertFalse(self.s.state()['enabled'])

class TargetTests(unittest.TestCase):
    def test_master_curve_matches_dashboard_and_custom_requires_zero_off(self):
        info=gpu.parse_curve(RAW);info['suggested']=gpu.recommended_curve(info)
        row={'pci':PCI,'name':'GPU','fan_control':info,'fan_diagnostics':{'zero_rpm_editable':True}}
        with patch('gpu_cooling.amd_device',return_value=Path('/fake')),patch('gpu_cooling.gpus',return_value=[row]),patch('gpu_cooling.curve_path',return_value=Path('/fake/curve')),patch('gpu_cooling.read',side_effect=lambda p:RAW if p.name=='curve' else '0x1002'):
            p=default_profile()
            ident,spec=startup_gpu_target(PCI,p)
            self.assertEqual(ident['pci'],PCI);self.assertEqual(spec,{'points':info['suggested'],'zero':False})
            p['cooling'].update(preset='full');self.assertTrue(all(d==100 for _,d in startup_gpu_target(PCI,p)[1]['points']))
            p['cooling'].update(preset='zero')
            with self.assertRaises(ValueError):startup_gpu_target(PCI,p)
            p['dashboardDraft']={'gpuDraft':{'pci':PCI,'name':'GPU','method':'custom','points':POINTS,'zero':False}}
            self.assertEqual(startup_gpu_target(PCI,p)[1],SPEC)
            p['dashboardDraft']['gpuDraft']['zero']=True
            with self.assertRaises(ValueError):startup_gpu_target(PCI,p)
            p['cooling']['gpu']=False
            with self.assertRaises(ValueError):startup_gpu_target(PCI,p)

    def test_idle_qualification(self):
        self.assertTrue(startup_gpu_idle(OBS))
        self.assertFalse(startup_gpu_idle({**OBS,'utilization':float('nan')}))
        self.assertFalse(startup_gpu_idle({**OBS,'pwm_max':0}))
        self.assertFalse(startup_gpu_idle({**OBS,'memory_temperature':0}))

    def test_ui_wires_start_after_startup_profile(self):
        html=Path(__file__).with_name('interface.html').read_text()
        self.assertIn('await runStartupLighting();await runStartupGPU();',html)
        self.assertIn("operation:'startup_gpu_start',visible:document.visibilityState==='visible'",html)
        self.assertIn('Enable verified GPU auto-start',html)
