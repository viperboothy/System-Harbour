import base64
import json
import re
import subprocess
import unittest
import zlib
from pathlib import Path
from unittest.mock import Mock, patch
import gpu_cooling as g

class SystemWideTests(unittest.TestCase):
    def test_command_is_transient_bounded_and_isolated(self):
        data={'pci':'0000:03:00.0','points':{'points':[[40,30],[85,100]],'zero':False}}
        source='print("hello $ %")'
        args=g.systemwide_command(source,data)
        self.assertEqual(args[0],'/usr/bin/systemd-run')
        self.assertIn('--property=RuntimeMaxSec=2h',args)
        self.assertIn('--property=Restart=no',args)
        self.assertIn('--property=RuntimeDirectoryMode=0755',args)
        self.assertEqual(args[-2],'--systemwide-worker')
        self.assertEqual(json.loads(args[-1]),data)
        self.assertEqual(args[-4],'-c')
        packed=re.search(r"b64decode\('([^']+)'\)",args[-3]).group(1)
        self.assertEqual(zlib.decompress(base64.b64decode(packed)).decode(),source)
    def test_busy_blocks_normal_writes(self):
        with patch.object(g,'systemwide_state',return_value='active'):
            with self.assertRaisesRegex(ValueError,'Stop background GPU cooling'):
                g.request_fan_control({'confirmed':True,'operation':'factory_reset','pci':'0000:03:00.0'})
    def test_unknown_state_blocks_writes(self):
        with patch.object(g,'systemwide_state',return_value='unknown'):
            self.assertTrue(g.systemwide_busy())
    def test_unsupported_does_not_block_normal_mode(self):
        with patch.object(g,'systemwide_state',return_value='unsupported'):
            self.assertFalse(g.systemwide_busy())
    def test_duplicate_start_rejected(self):
        with patch.object(g,'systemwide_state',return_value='active'):
            with self.assertRaisesRegex(ValueError,'existing background GPU'):
                g.systemwide_start({})
    def test_start_requires_approval(self):
        with self.assertRaisesRegex(ValueError,'remembered'):
            g.request_fan_control({'confirmed':True,'operation':'systemwide_start'})
    def test_demo_blocks_background_control(self):
        with self.assertRaisesRegex(ValueError,'demo'):
            g.request_fan_control({'confirmed':True,'operation':'systemwide_start'},demo=True)
    def test_stop_requires_recovery_evidence(self):
        runner=Mock(return_value=subprocess.CompletedProcess([],0,'',''))
        with patch.object(g,'systemwide_state',return_value='active'),patch.object(g,'_systemwide_detail',return_value={}),patch.object(g,'systemwide_status',return_value={'systemwide':False,'ok':True,'message':'Stopped.','detail':{'holding':True}}):
            result=g.systemwide_stop(runner)
        self.assertFalse(result['ok']); self.assertIn('not confirmed',result['message'])
        self.assertEqual(runner.call_args.args[0],[g.SYSTEM_CTL,'stop',g.SYSTEM_UNIT])
    def test_stop_reports_reset_not_physical_verification(self):
        runner=Mock(return_value=subprocess.CompletedProcess([],0,'',''))
        pci='0000:03:00.0'
        with patch.object(g,'lease_clock',return_value=50), patch.object(g,'systemwide_state',return_value='active'), \
                patch.object(g,'_systemwide_detail',return_value={'pci':pci}), \
                patch.object(g,'systemwide_status',return_value={'systemwide':False,'state':'inactive','ok':True,'message':'Stopped.','detail':{'pci':pci,'updated':50,'holding':False,'recovery':{'ok':True}}}):
            result=g.systemwide_stop(runner)
        self.assertTrue(result['ok']); self.assertIn('verify physical',result['message'])
    def test_worker_stops_when_watchdog_stops(self):
        watch=Mock(); watch.pci=None; watch.last={'holding':False,'pci':'0000:03:00.0','message':'Recovery requested.'}
        def start(pci,spec,**options): watch.pci=pci
        def heartbeat(): watch.pci=None; return watch.last
        watch.start.side_effect=start;watch.heartbeat.side_effect=heartbeat
        with patch.object(g,'StaticWatch',return_value=watch),patch.object(g,'managed_apply',return_value={'ok':True,'holding':True}),patch.object(g,'systemwide_write') as writer:
            g.systemwide_worker({'pci':'0000:03:00.0','points':{'zero':False,'points':[[40,30],[85,100]]}})
        watch.heartbeat.assert_called_once(); self.assertEqual(writer.call_args.args[0],watch.last)
    def test_ui_exposes_explicit_opt_in_and_stop(self):
        html=Path(__file__).with_name('interface.html').read_text()
        for term in ('gpuSystemwideConfirm','Start background GPU cooling','Stop background GPU cooling / restore factory','Never starts at boot'):
            self.assertIn(term,html)
