"""B46, A3. Simulated telemetry, inert service runner and temporary hwmon files."""
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import cooling_tools as tools
import gpu_cooling as gpu
import test_recovery40 as journal
import test_supervised_static as fixtures


class Motherboard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.channel = self.root / 'hwmon0'
        self.channel.mkdir()
        self.mode = self.channel / 'pwm1_enable'
        self.mode.write_text('5')
        (self.channel/'fan1_input').write_text('850')

    def test_writable_unqualified_channels_always_read_only(self):
        with patch.object(tools, 'competing_board_control', return_value=False):
            for driver in ('nct6798', 'nct6799'):
                (self.channel/'name').write_text(driver)
                for mode, label in (('1','PWM'), ('0','DC'), ('9','unknown'), ('?','unknown')):
                    (self.channel/'pwm1_mode').write_text(mode)
                    row, = tools.motherboard_channels(self.root)
                    self.assertEqual(row['signal'], label)
                    self.assertIsNone(row['header'])
                    self.assertFalse(row['boost'])
                    with self.assertRaisesRegex(ValueError, 'Monitoring only'):
                        tools.motherboard_boost(row['id'], True, root=self.root)
                    self.assertEqual(self.mode.read_text(), '5')

    def test_board_bios_driver_channel_and_signal_must_all_match(self):
        board=('Fixture','Platform','Revision','BIOS')
        for key, value in zip(('board_vendor','board_name','board_version','bios_version'), board):
            (self.root / key).write_text(value)
        with patch.dict(tools.QUALIFIED_HEADERS, {(*board,'nct6799',1,'PWM'):'case'}):
            self.assertEqual(tools.board_header('nct6799',1,'PWM',self.root), 'case')
            for args in [('nct6798',1,'PWM'),('nct6799',2,'PWM'),('nct6799',1,'DC')]:
                self.assertIsNone(tools.board_header(*args,self.root))
            (self.root/'bios_version').write_text('changed')
            self.assertIsNone(tools.board_header('nct6799',1,'PWM',self.root))

    def test_emulated_qualified_case_test_cancellation_restores_mode(self):
        (self.channel/'name').write_text('nct6799')
        (self.channel/'pwm1_mode').write_text('1')
        cancel=threading.Event()
        with patch.object(tools,'board_header',return_value='case'), \
                patch.object(tools,'competing_board_control',return_value=False), \
                patch.object(cancel,'wait',return_value=True):
            row, = tools.motherboard_channels(self.root)
            result=tools.motherboard_boost(row['id'],True,root=self.root,cancel=cancel)
            self.assertFalse(result['ok'])
            self.assertTrue(result['automatic_restored'])
            self.assertEqual(self.mode.read_text().strip(),'5')


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.SupervisedStaticTests()
        self.f.setUp()

    def test_heartbeats_cannot_extend_absolute_deadline(self):
        f=self.f
        for f.now in range(10,7200,10):
            self.assertTrue(f.watch.heartbeat()['holding'])
        f.now=7200
        result=f.watch.heartbeat()
        self.assertFalse(result['holding'])
        self.assertIn('two-hour',result['message'])
        f.watch.stop('Repeated stop')
        f.reset.assert_called_once()

    def test_total_reading_gap_includes_time_spent_observing(self):
        f=self.f
        f.now=8
        def delayed(_):
            f.now=12
            return f.observe.return_value
        f.observe.side_effect=delayed
        self.assertFalse(f.watch.tick()['holding'])
        f.reset.assert_called_once()

    def test_loss_of_utilisation_at_watchdog_handoff(self):
        f=self.f
        f.watch.start(f.pci,40,baseline=dict(f.observe.return_value,utilization=5))
        self.assertFalse(f.watch.tick()['holding'])
        f.reset.assert_called_once()

    def test_no_stale_or_foreign_service_recovery(self):
        runner=Mock(return_value=subprocess.CompletedProcess([],0,'',''))
        for state, detail in [('failed',{}),('unknown',{}),('inactive',dict(updated=98)),
                              ('inactive',dict(holding=True)),('inactive',dict(updated=110)),
                              ('inactive',dict(updated=True)),('inactive',dict(recovery={'ok':1})),
                              ('inactive',dict(pci='0000:04:00.0')),('inactive',dict(pci=None)),
                              ('inactive',dict(recovery=None,result='bad'))]:
            info=dict(pci=self.f.pci,updated=100,holding=False,recovery={'ok':True})
            info.update(detail)
            with self.subTest(state=state,detail=detail), patch.object(gpu,'lease_clock',return_value=100), \
                    patch.object(gpu,'systemwide_state',return_value='active'), \
                    patch.object(gpu,'_systemwide_detail',return_value={'pci':self.f.pci}), \
                    patch.object(gpu,'systemwide_status',return_value=dict(state=state,systemwide=False,detail=info,message='')):
                runner.reset_mock()
                result=gpu.systemwide_stop(runner)
                runner.assert_called_once()
                self.assertFalse(result['ok'])
                self.assertIn('not confirmed',result['message'])

    def test_service_holding_requires_a_live_worker_with_strict_flags(self):
        for state, extra, expected in [('active',{},True),('active',dict(updated=88),False),
                ('active',dict(ok=1),False),('active',dict(holding='no'),False),
                ('deactivating',{},False),('inactive',{},False)]:
            info=dict(holding=True,ok=True,updated=99,pci=self.f.pci)
            info.update(extra)
            with self.subTest(state=state,extra=extra), patch.object(gpu,'lease_clock',return_value=100), \
                    patch.object(gpu,'systemwide_state',return_value=state), \
                    patch.object(gpu,'_systemwide_detail',return_value=info):
                self.assertIs(gpu.systemwide_status()['holding'],expected)

    def test_watchdog_and_initial_reading_use_startup_idle_limit(self):
        f=self.f
        f.observe.return_value['utilization']=20
        self.assertTrue(f.watch.tick()['holding'])
        self.assertFalse(gpu.invalid_idle_reading(f.observe.return_value))
        f.observe.return_value['utilization']=20.1
        self.assertTrue(gpu.invalid_idle_reading(f.observe.return_value))
        self.assertFalse(f.watch.tick()['holding'])
        f.reset.assert_called_once_with(f.dev)

    def test_delayed_or_malformed_first_post_commit_poll_forces_recovery(self):
        f=self.f
        for elapsed,reading in [(12,f.observe.return_value),(1,OSError('gone')),(1,None),
                              (1,dict(f.observe.return_value,hotspot='missing'))]:
            f.reset.reset_mock()
            with self.subTest(reading=reading), patch.object(gpu,'lease_clock',return_value=elapsed):
                result=gpu.response_guard(f.dev,'apply',[[40,40],[85,100]],{'ok':True},
                    f.detect,Mock(side_effect=[reading]),lambda _:None,f.reset,
                    baseline=f.observe.return_value,observed_at=0)
                self.assertFalse(result['ok'])
                f.reset.assert_called_once_with(f.dev)

    def test_stale_read_before_firmware_never_authorises_write(self):
        f=self.f
        for op in ('apply','minimum_pwm','zero_rpm'):
            with self.subTest(op=op), patch.object(gpu,'lease_clock',side_effect=[0,12]), \
                    patch.object(gpu,'amd_device',return_value=f.dev),patch.object(gpu,'fan_observation',f.observe), \
                    patch.object(gpu,'apply_firmware') as apply, self.assertRaises(ValueError):
                gpu.apply_checked(f.pci,op)
            apply.assert_not_called()

    def test_stale_qualification_cannot_arm_or_dispatch_on_next_launch(self):
        import test_v190beta33 as startup
        f=startup.AutoGPUStartupTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        with patch.object(gpu,'lease_clock',side_effect=[0,12]), self.assertRaises(ValueError):
            f.arm()
        self.assertFalse(f.s.path.exists())
        f.arm()
        for times in ([0,12],[0,1,12]):
            with self.subTest(times=times), patch.object(gpu,'lease_clock',side_effect=times):
                self.assertIn('skipped',f.new_launch().start(True)['message'])
                f.request.assert_not_called()

    def test_slow_or_malformed_observations_cannot_silence_a_reminder(self):
        f=journal.RecoveryJournal()
        f.setUp()
        self.addCleanup(f.doCleanups)
        data=f.mark()
        with patch.object(tools,'safety_clock',side_effect=[0,12]),self.assertRaises(ValueError):
            tools.acknowledge_recovery(f.config,data)
        for value in ('bad',True,float('nan'),-1,21):
            gpu.fan_observation.return_value=dict(hotspot=40,fan_rpm=900,utilization=value)
            with self.assertRaises(ValueError):
                tools.acknowledge_recovery(f.config,data)
        self.assertFalse(f.status()['acknowledged'])
        gpu.request_fan_control.assert_not_called()


class RecoveryFiles(unittest.TestCase):
    def setUp(self):
        f=self.fixture=journal.RecoveryJournal()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.data=f.mark()
        self.path,=f.config.glob('gpu-recovery-*.json')

    def test_retained_legacy_maintenance_keeps_stop_reset_and_diagnostics_available(self):
        import runpy
        import sys
        from types import SimpleNamespace
        import reliability
        f=self.fixture
        with patch.dict(sys.modules,{'maintenance':SimpleNamespace()}):
            module=runpy.run_path(tools.__file__)
            self.assertFalse(module['recovery_status'](f.config,journal.CARD)['acknowledged'])
            request=dict(confirmed=True,pci=journal.CARD,operation='curve_hold')
            with self.assertRaisesRegex(ValueError,'reminder'):
                module['tracked_gpu_control'](f.config,request)
            gpu.request_fan_control.assert_not_called()
            for op in ('static_stop','systemwide_stop','factory_reset'):
                module['tracked_gpu_control'](f.config,dict(request,operation=op))
            self.assertEqual(gpu.request_fan_control.call_count,3)
            original=f.config/'controls.json'
            original.write_text('{"liveInterval":"1000"}')
            workspace=reliability.WorkspaceSettings(f.config,False)
            self.assertTrue(workspace.warning)
            self.assertEqual(original.read_text(),'{"liveInterval":"1000"}')

    def test_all_firmware_writes_require_a_recovery_record(self):
        import maintenance
        self.assertEqual(maintenance.RECOVERY_OPERATIONS,
                         gpu.PERMANENT_OPERATIONS-{'unlock_admin','static_status','static_stop','systemwide_stop'})

    def test_ambiguous_reminder_never_clears_an_automatic_restart(self):
        f=self.fixture
        valid=f.status()
        raw=json.dumps(valid)
        for broken in (raw[:-1]+',"acknowledged":true}',raw[:-1]+',"revision":"'+'b'*32+'"}',
                       json.dumps(dict(valid,operation=[]))):
            self.path.write_text(broken)
            with self.subTest(content=broken):
                self.assertTrue(f.status().get('unavailable'))
                with self.assertRaises(ValueError):
                    tools.mark_recovery(f.config,journal.CARD,'systemwide_start',automatic=True)
                self.assertEqual(self.path.read_text(),broken)
        gpu.request_fan_control.assert_not_called()

    def test_unverified_reminder_write_stops_control_but_allows_reset(self):
        f=self.fixture
        request=dict(operation='curve_hold',pci=journal.CARD,confirmed=True)
        with patch('managed_rgb.ManagedRGB.atomic_json',return_value=None):
            with self.assertRaisesRegex(ValueError,'reminder'):
                tools.tracked_gpu_control(f.config,request)
            gpu.request_fan_control.assert_not_called()
            result=tools.tracked_gpu_control(f.config,dict(request,operation='factory_reset'))
            self.assertIn('could not be saved',result['message'])
            gpu.request_fan_control.assert_called_once()
            with self.assertRaisesRegex(ValueError,'reminder'):
                tools.acknowledge_recovery(f.config,self.data)
        self.assertFalse(f.status()['acknowledged'])

    def test_new_warning_during_observation_cannot_be_acknowledged(self):
        f=self.fixture
        def reading(dev):
            f.mark()
            return dict(fan_rpm=400,hotspot=43)
        gpu.fan_observation.side_effect=reading
        with self.assertRaisesRegex(ValueError,'changed'):
            tools.acknowledge_recovery(f.config,self.data)
        self.assertFalse(f.status()['acknowledged'])
        self.assertNotEqual(f.status()['revision'],self.data['revision'])

    def test_invalid_startup_records_never_select_a_fallback_profile_or_start_cooling(self):
        import reliability as r
        import test_v190beta33 as startup
        f=startup.AutoGPUStartupTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.arm()
        valid=r.read_json(f.s.path)
        startup_file=f.c.config/'startup-profile.json'
        prefs=r.read_json(startup_file)
        for invalid in (dict(prefs,desktop='false'),dict(prefs,schema=22)):
            f.request.reset_mock()
            startup_file.write_text(json.dumps(invalid))
            with self.subTest(record=invalid):
                self.assertFalse(r.startup_settings(f.c.config,False)['enabled'])
                f.new_launch().start(True)
                f.request.assert_not_called()
        startup_file.write_text(json.dumps(prefs))
        for broken in (json.dumps(dict(valid,schema=True)),json.dumps(dict(valid,schema=1.0)),
                       json.dumps(valid).replace('[40, 40]', '[40.0, 40]'),'['*1300):
            f.request.reset_mock()
            f.s.path.write_text(broken)
            with self.subTest(broken=broken[:30]):
                self.assertFalse(f.new_launch().start(True)['enabled'])
                f.request.assert_not_called()


class RadiatorSupervision(unittest.TestCase):
    def setUp(self):
        import test_v1882 as fan
        self.device=fan.c_fake(fan.RAD)
        self.boost=tools.RadiatorBoost(self.device)
        self.options=dict(mode='cpu',floor=40,confirmed=True)
        self.elapsed=0
        for stub in (patch('controller.cpu_temperature',return_value={'temperature':50}),
                     patch.object(tools,'safety_clock',side_effect=lambda:self.elapsed)):
            stub.start()
            self.addCleanup(stub.stop)
        self.raw=fan.RAD

    def commands(self):
        return [call.args[0] for call in self.device.run.call_args_list]

    def test_setup_waits_for_foreground_test_including_recovery(self):
        import app_updates
        from types import SimpleNamespace
        tests=tools.FanTests()
        c=SimpleNamespace(startup_done=True,external_startup_done=True,pending_actions=0,
                          radiator_boost=self.boost,fan_tests=tests)
        server=SimpleNamespace(controller=c)
        def test_and_recover():
            for step in ('running','cancelled'):
                if step=='cancelled':tests.stop()
                with self.subTest(step=step),self.assertRaisesRegex(ValueError,'fan test'):
                    app_updates.require_idle(server)
        with patch.object(gpu,'systemwide_state',return_value='inactive') as read,patch.object(gpu,'_SESSION',None):
            tests.run(test_and_recover)
            read.assert_not_called()
            app_updates.require_idle(server)
            read.assert_called_once()

    def test_delayed_last_read_cannot_verify_recovery(self):
        self.boost.stop_event.set()
        def command(args,role):
            if args==['status']:self.elapsed+=12
            return dict(ok=True,output=self.raw)
        self.device.run.side_effect=command
        self.boost._loop('cpu',40)
        self.assertFalse(self.boost.active)
        self.assertFalse(self.boost.recovery_ok)
        self.assertIn('unconfirmed',self.boost.message)

    def test_cancellation_during_initial_read_sends_nothing(self):
        def command(args,role):
            if args==['status']:self.boost.stop_event.set()
            return dict(ok=True,output=self.raw)
        self.device.run.side_effect=command
        with patch.object(threading.Thread,'start') as start,self.assertRaises(ValueError):
            self.boost.start(self.options)
        start.assert_not_called()
        self.assertEqual(self.commands(),[['status']])
        self.assertFalse(self.boost.active)

    def test_pending_fan_cancellation_does_not_start_or_write(self):
        cancel=threading.Event()
        cancel.set()
        with self.assertRaises(ValueError):self.boost.start(self.options,cancel=cancel)
        self.device.run.assert_not_called()
        self.assertFalse(self.boost.active)

    def test_stop_while_waiting_for_device_lock_is_retained(self):
        from contextlib import contextmanager
        @contextmanager
        def contested():
            self.boost.stop()
            yield
        self.device.lock=contested()
        with patch.object(threading.Thread,'start') as start,self.assertRaisesRegex(ValueError,'cancelled'):
            self.boost.start(self.options)
        start.assert_not_called()
        self.device.run.assert_not_called()
        self.assertFalse(self.boost.active)

    def test_expired_command_begins_recovery_without_another_wait(self):
        self.boost.active=True
        self.boost.floor=40
        self.boost.stop_event=Mock()
        self.boost.stop_event.wait.side_effect=[False,True]
        self.boost.stop_event.is_set.return_value=False
        def slow_command(floor):
            self.elapsed+=12
        with patch.object(self.boost,'_sensor',return_value=65),patch.object(self.boost,'_write',side_effect=slow_command):
            self.boost._loop('cpu',40,started=0,last=0)
        self.boost.stop_event.wait.assert_called_once()
        self.assertEqual(self.commands(),[['set','fan','speed','100'],['status']])
        self.assertIn('interrupted',self.boost.message)
        self.assertFalse(self.boost.active)

    def test_loss_of_worker_or_failed_handover_attempts_recovery(self):
        def command(args,role):
            if len(args)>4:self.elapsed+=12
            return dict(ok=True,output=self.raw)
        for delay in (False,True):
            with self.subTest(delay=delay),patch.object(threading.Thread,'start',side_effect=RuntimeError):
                self.device.run.reset_mock()
                if delay:self.device.run.side_effect=command
                with self.assertRaisesRegex(ValueError,'recovery'):
                    self.boost.start(self.options)
                self.assertFalse(self.boost.active)
                self.assertEqual(self.commands()[-2:],[['set','fan','speed','100'],['status']])

    def test_deadline_rechecked_after_blocking_sensor_and_before_write(self):
        self.boost.active=True
        self.boost.floor=40
        self.boost.stop_event=Mock()
        self.boost.stop_event.wait.side_effect=[False,True]
        self.boost.stop_event.is_set.return_value=False
        self.elapsed=598
        def sample():
            self.elapsed=600
            return 65
        with patch.object(self.boost,'_sensor',side_effect=sample),patch.object(self.boost,'_write') as write:
            self.boost._loop('cpu',40,started=0,last=596)
        write.assert_not_called()
        self.assertFalse(self.boost.active)
        self.assertTrue(self.boost.recovery_ok)

    def test_malformed_temperature_cannot_authorize_a_command(self):
        for value in (True,'55',None,float('nan'),0):
            with self.subTest(value=value),patch('controller.cpu_temperature',return_value={'temperature':value}),self.assertRaises(ValueError):
                self.boost.start(self.options)
            self.assertFalse(self.boost.active)
        self.assertTrue(all(cmd==['status'] for cmd in self.commands()))


class InitialAndRecoveryReadings(unittest.TestCase):
    def test_cancellation_or_stale_sensor_before_first_write(self):
        import test_static_test as static
        f=static.StaticDiagnosticTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        for elapsed,stop in [(12,False),(-1,False),(0,True)]:
            with self.subTest(elapsed=elapsed), patch.object(gpu,'lease_clock',side_effect=[0,elapsed]), \
                    self.assertRaises(ValueError):
                gpu.static_test(f.dev,f.path,40,f.writer,lambda:[],lambda _:f.obs(),
                                lambda _:None,f.reset,keep=True,cancelled=lambda:stop)
            self.assertFalse(f.commands)
            f.reset.assert_not_called()

    def test_cancellation_during_verification_prevents_handover(self):
        import test_static_test as static
        f=static.StaticDiagnosticTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        stop=threading.Event()
        delay=Mock(side_effect=lambda _:stop.set())
        result=gpu.static_test(f.dev,f.path,40,f.writer,lambda:[],lambda _:f.obs(),delay,
                               f.reset,keep=True,cancelled=stop.is_set)
        delay.assert_called_once()
        self.assertFalse(result.get('holding'))
        self.assertEqual(result['response_check']['status'],'cancelled')
        f.reset.assert_called_once_with(f.dev)

    def test_static_test_refuses_stopped_radiator_or_delayed_first_read(self):
        import test_v1872 as fan
        for status, elapsed in [(fan.RAD.replace('900','0'),0),(fan.RAD,12),(fan.RAD,-1)]:
            device=fan.controller(status)
            results=[]
            with patch.object(tools,'safety_clock',side_effect=[1,1+elapsed]):
                device.static_nzxt_test(fan.request('radiator'),results)
            self.assertFalse(results[-1]['ok'])
            self.assertEqual(fan.commands(device),[['status']])

    def test_calibration_stale_initial_sample_sends_nothing(self):
        import test_v1882 as fan
        device=fan.c_fake(fan.RAD)
        with patch.object(tools,'safety_clock',side_effect=[0,14]):
            result=tools.calibrate(device,dict(group='radiator',confirmed=True,radiator_confirmed=True),sleep=lambda _:None)
        self.assertFalse(result['ok'])
        self.assertEqual([item.args[0] for item in device.run.call_args_list],[['status']])

    def test_delayed_recovery_sample_cannot_pass(self):
        import test_v1872 as fan
        clock=[0]
        device=fan.controller(fan.CASE)
        original=device.run.side_effect
        def read(args,role):
            if args==['status'] and ['set','fan2','speed','100'] in fan.commands(device):
                clock[0]+=13
            return original(args,role)
        device.run.side_effect=read
        results=[]
        with patch.object(tools,'safety_clock',lambda:clock[0]),patch('controller.time.sleep'):
            device.static_nzxt_test(fan.request('case'),results)
        self.assertFalse(results[-1]['ok'])
        self.assertIn('not verified',results[-1]['output'])
