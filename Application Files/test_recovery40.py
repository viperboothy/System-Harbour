"""GPU reminder and watchdog tests. No services or devices are contacted."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import cooling_tools as tools
import gpu_cooling as gpu

CARD = '0000:05:00.0'
OTHER = '0000:07:00.0'


class RecoveryJournal(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name)
        for card in (CARD, OTHER):
            device = self.config / card
            device.mkdir()
            for key, value in {'vendor': '0x1002', 'device': 'example',
                               'subsystem_vendor': 'test', 'subsystem_device': '1'}.items():
                (device/key).write_text(value)
        self.fixture = mock.patch.multiple(gpu, amd_device=lambda pci: self.config / pci,
            _SESSION=None, systemwide_state=mock.Mock(return_value='inactive'),
            detected_conflicts=mock.Mock(return_value=[]),
            fan_observation=mock.Mock(return_value={'fan_rpm': 0, 'hotspot': 44.0}),
            request_fan_control=mock.Mock(return_value={'ok': True}))
        self.fixture.start()
        self.addCleanup(self.fixture.stop)

    def status(self, card=CARD):
        return tools.recovery_status(self.config, card)

    def mark(self, card=CARD):
        tools.mark_recovery(self.config, card, 'curve_hold')
        return {'operation': 'acknowledge_recovery', 'revision': self.status(card)['revision'],
                'pci': card, 'confirmed': True}

    def test_pending_record_survives_a_failed_request_and_is_private(self):
        gpu.request_fan_control.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            tools.tracked_gpu_control(self.config, dict(operation='static_hold', pci=CARD, confirmed=True))
        self.assertFalse(self.status()['acknowledged'])
        self.assertIsNone(self.status(OTHER))
        path, = self.config.glob('gpu-recovery-*.json')
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(CARD, path.name + path.read_text())
        (self.config/CARD/'subsystem_device').write_text('replacement')
        self.assertIsNone(self.status())

    def test_explicit_ack_never_confirms_factory_or_spins_fans(self):
        payload = self.mark()
        self.mark(OTHER)
        for wrong in ({'confirmed': 1}, {'revision': 'old'}, {'pci': OTHER}, {'approve': True}):
            with self.assertRaises(ValueError):
                tools.acknowledge_recovery(self.config, {**payload, **wrong})
        with self.assertRaises(ValueError):
            tools.acknowledge_recovery(self.config, payload, demo=True)
        result = tools.acknowledge_recovery(self.config, payload)
        self.assertTrue(result['recovery']['acknowledged'])
        self.assertTrue(self.status()['acknowledged'])
        self.assertFalse(self.status(OTHER)['acknowledged'])
        self.assertNotIn('verified', self.status())
        gpu.request_fan_control.assert_not_called()

    def test_pending_review_blocks_automatic_restart(self):
        payload = self.mark()
        with self.assertRaisesRegex(ValueError, 'pending'):
            tools.mark_recovery(self.config, CARD, 'systemwide_start', automatic=True)
        tools.acknowledge_recovery(self.config, payload)
        tools.mark_recovery(self.config, CARD, 'systemwide_start', automatic=True)
        self.assertFalse(self.status()['acknowledged'])
        self.assertNotEqual(self.status()['revision'], payload['revision'])

    def test_unavailable_storage_does_not_block_factory_recovery(self):
        with mock.patch.object(tools, 'mark_recovery', side_effect=OSError('full')):
            settings = {'operation': 'curve_hold', 'pci': CARD, 'confirmed': True}
            with self.assertRaises(ValueError):
                tools.tracked_gpu_control(self.config, settings)
            gpu.request_fan_control.assert_not_called()
            response = tools.tracked_gpu_control(self.config, {**settings,'operation': 'factory_reset'})
            self.assertIn('could not be saved', response['message'])
            gpu.request_fan_control.assert_called_once()

    def test_no_ack_for_bad_readings_or_active_service(self):
        payload = self.mark()
        for state in ('active', 'unknown', 'failed'):
            gpu.systemwide_state.return_value = state
            with self.assertRaises(ValueError):
                tools.acknowledge_recovery(self.config, payload)
        gpu.systemwide_state.return_value = 'inactive'
        for readings in ({}, {'hotspot': 71, 'fan_rpm': 10}, {'hotspot': 41, 'fan_rpm': None}):
            gpu.fan_observation.return_value = readings
            with self.assertRaises(ValueError):
                tools.acknowledge_recovery(self.config, payload)
        self.assertFalse(self.status()['acknowledged'])

    def test_unreadable_reminder_cannot_masquerade_as_success(self):
        self.mark()
        path, = self.config.glob('gpu-recovery-*.json')
        for content in ('malformed', '{}', ' ' * 2050):
            path.write_text(content)
            self.assertTrue(self.status()['unavailable'])
        path.unlink()
        target = self.config/'other-file'
        target.write_text('keep')
        path.symlink_to(target)
        self.assertTrue(self.status()['unavailable'])
        self.mark()
        self.assertEqual(target.read_text(), 'keep')

    def test_age_attached_only_for_current_service_reports(self):
        with mock.patch.object(gpu,'lease_clock',return_value=35):
            for elapsed in (-5, 0, 4, 12, 19):
                gpu.request_fan_control.return_value={'holding':True,'detail':{'updated':35-elapsed}}
                reply=tools.tracked_gpu_control(self.config,{'operation':'systemwide_status','confirmed':True})
                self.assertEqual(reply.get('sample_age_ms'), elapsed*1000 if 0<=elapsed<12 else None)
            self.assertIsNone(self.status())


class EvidenceUI(TestCase):
    def test_success_is_card_specific_and_ages_without_a_text_change(self):
        if not shutil.which('node'):
            self.skipTest('Node required')
        html = Path(__file__).with_name('interface.html').read_text()
        script = html[html.index('const gpuRecoveryNeeded='):html.index('let recordingRecovery=')]
        script += html[html.index('function recentReport('):html.index('function driverRecommendation(')]
        script += html[html.index('function watchdogSummary('):html.index('let watchdogForegroundAt=')]
        script += """
        const assert=require('node:assert/strict');
        const report={ok:true,holding:true,pci:'A',observation:{fan_rpm:650,hotspot:42}};
        assert.equal(reportTime(report,'A',30000,30010),30000);
        for(const change of [{ok:false},{holding:false},{pci:'B'},{observation:null},{observation:{fan_rpm:null,hotspot:45}}]){
          assert.equal(reportTime({...report,...change},'A',32000,32010),null);
        }
        assert.equal(lastWatchdogReports.foreground.get('A'),30000);
        assert.equal(lastWatchdogReports.foreground.has('B'),false);
        const bg={ok:true,state:'active',holding:true,detail:report,sample_age_ms:6000};
        assert.equal(reportTime(bg,'A',36000,36010,true),30000);
        for(const bad of [{sample_age_ms:-1},{sample_age_ms:11999},{ok:false},{state:'failed'}])
          assert.equal(reportTime({...bg,...bad},'A',36000,36010,true),null);
        assert.equal(reportTime(bg,'B',36000,36010,true),null);
        const status={active:true,foregroundAt:30000,backgroundAt:30000};
        assert.match(watchdogSummary({...status,now:41999}).foreground,/reported active/);
        assert.match(watchdogSummary({...status,now:42000}).foreground,/stale/);
        assert.match(watchdogSummary({...status,now:42000}).background,/stale/);
        const card={recovery:{time:1,acknowledged:true},fan_diagnostics:{fan_rpm:0,pwm_enable:2}};
        assert.match(recoveryEvidence(card,true),/User check recorded.*0 RPM.*unverified/);
        assert.doesNotMatch(recoveryEvidence(card,false),/0 RPM/);
        """
        proc = subprocess.run(['node'],input=script,text=True,capture_output=True,timeout=10)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertIn('renderWatchdog();renderRecoveryGuide();',html)
        self.assertNotIn('watchdogForegroundAt=Date.now()',html)
