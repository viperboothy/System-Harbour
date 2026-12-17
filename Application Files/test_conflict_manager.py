import unittest
from unittest.mock import patch, Mock
from gpu_cooling import managed_apply, lact_active, detected_conflicts
from test_gpu_fan_control import POINTS, text

class ConflictManagerTests(unittest.TestCase):
    def setUp(self):
        self.path=Mock(); self.path.read_text.return_value=text(POINTS)
        self.patch=patch('gpu_cooling.curve_path',return_value=self.path); self.patch.start(); self.addCleanup(self.patch.stop)
        self.runner=Mock(return_value=Mock(returncode=0,stdout='active\n',stderr=''))
        self.apply=Mock(return_value={'ok':True,'message':'Verified'})
    def call(self, detect, approved=True):
        return managed_apply('0000:03:00.0','apply',POINTS,approved,self.runner,detect,self.apply)
    def test_service_detection(self):
        self.assertTrue(lact_active(self.runner))
    def test_approved_stop(self):
        result=self.call(Mock(side_effect=[['lactd.service'],[]]))
        self.assertEqual(result['stopped_service'],'lactd.service')
        self.assertEqual(self.runner.call_args.args[0],['/usr/bin/systemctl','stop','lactd.service'])
    def test_no_consent(self):
        with self.assertRaisesRegex(ValueError,'competing'): self.call(lambda:['lactd.service'],False)
        self.runner.assert_not_called(); self.apply.assert_not_called()
    def test_unrelated_conflict(self):
        with self.assertRaisesRegex(ValueError,'competing'): self.call(lambda:['lactd.service','coolercontrold'])
        self.runner.assert_not_called()
    def test_failed_apply_restores_service(self):
        self.apply.side_effect=ValueError('Rejected')
        with self.assertRaisesRegex(ValueError,'LACT restarted'): self.call(Mock(side_effect=[['lactd.service'],[]]))
        self.assertEqual(self.runner.call_args.args[0],['/usr/bin/systemctl','start','lactd.service'])
    def test_no_conflict_no_stop(self):
        self.call(lambda:[]); self.runner.assert_not_called()
    def test_still_running(self):
        with self.assertRaisesRegex(ValueError,'still running'): self.call(lambda:['lactd.service'])
        self.apply.assert_not_called()
