"""Static fan diagnostics with simulated liquidctl; never access hardware."""
from pathlib import Path
from unittest.mock import patch, Mock
import unittest
from controller import Controller
from test_v1859 import LayoutParser

HTML=Path(__file__).with_name('interface.html').read_text()
RAD='Liquid temperature 26.0 °C\nPump speed 1500 rpm\nFan speed 900 rpm'
CASE='├── Fan 1 speed 800 rpm\n├── Fan 2 speed 900 rpm\n└── Fan 3 speed 0 rpm'

def controller(raw, fail=None):
    c=Controller.__new__(Controller);c.demo=False;c.kraken_initialized=True;c.hub_fan_initialized=True;c.cooling=None;c.telemetry={}
    c.checked_device=Mock(return_value=True)
    def run(args, device):
        if args==['status']:
            output=raw.pop(0) if isinstance(raw,list) and len(raw)>1 else raw[0] if isinstance(raw,list) else raw
        else: output='accepted'
        return {'ok':not (fail and fail(args)),'output':output,'command':str(args)}
    c.run=Mock(side_effect=run);return c

def commands(c): return [call.args[0] for call in c.run.call_args_list]
def request(group,**kw): return dict(group=group,duty=40,confirmed=True,case_confirmed=True,channel='sync',**kw)

class StaticFanDiagnostics(unittest.TestCase):
    def test_settings_only(self):
        p=LayoutParser();p.feed(HTML)
        for id in ['gpuStaticPanel','gpuStaticApply','gpuStaticHold','allStaticApply','radStaticApply','caseStaticApply','diagnosticStaticStop']:
            self.assertIn('developer',[a.get('data-settings-content') for _,a in p.nodes[id][0][2]],id)
        self.assertIn('authorisation',[a.get('data-settings-content') for _,a in p.nodes['staticTestConfirm'][0][2]])
    def test_missing_approval_no_write(self):
        c=controller(RAD)
        with self.assertRaises(ValueError):c.static_nzxt_test(dict(request('radiator'),confirmed=False),[])
        c.run.assert_not_called()
    def test_duty_below_limit(self):
        c=controller(RAD)
        with self.assertRaises(ValueError):c.static_nzxt_test(dict(request('radiator'),duty=15),[])
        c.run.assert_not_called()
    @patch('controller.time.sleep')
    def test_radiator_safe_curve_and_full_speed(self,sleep):
        c=controller(RAD);r=[];c.static_nzxt_test(request('radiator'),r)
        self.assertTrue(all(x['ok'] for x in r));self.assertIn(['set','fan','speed','0','40','35','40','40','80','45','100','59','100'],commands(c));self.assertIn(['set','fan','speed','100'],commands(c));self.assertEqual(c.cooling['mode'],'full');self.assertFalse(any('pump' in x for x in commands(c)))
    @patch('controller.time.sleep')
    def test_radiator_stall_requests_recovery(self,sleep):
        c=controller([RAD,RAD.replace('900','0'),RAD]);r=[];c.static_nzxt_test(request('radiator'),r)
        self.assertTrue(any(not x['ok'] for x in r));self.assertIn(['set','fan','speed','100'],commands(c))
    def test_hot_coolant_no_write(self):
        c=controller(RAD.replace('26.0','36.0'));r=[];c.static_nzxt_test(request('radiator'),r)
        self.assertFalse(r[-1]['ok']);self.assertEqual(commands(c),[['status']])
    @patch('controller.time.sleep')
    def test_case_only_populated_channels(self,sleep):
        c=controller(CASE);r=[];c.static_nzxt_test(request('case'),r)
        self.assertTrue(all(x['ok'] for x in r));self.assertEqual([x for x in commands(c) if x[0]=='set'],[['set','fan1','speed','40'],['set','fan2','speed','40'],['set','fan1','speed','100'],['set','fan2','speed','100']])
    @patch('controller.time.sleep')
    def test_case_single_channel(self,sleep):
        c=controller(CASE);r=[];c.static_nzxt_test(dict(request('case'),channel='fan2'),r)
        self.assertTrue(all(x['ok'] for x in r));self.assertEqual([x for x in commands(c) if x[0]=='set'],[['set','fan2','speed','40'],['set','fan2','speed','100']])
    @patch('controller.time.sleep')
    def test_failed_recovery_not_success(self,sleep):
        c=controller(CASE,lambda a:a==['set','fan1','speed','100']);r=[];c.static_nzxt_test(request('case'),r)
        self.assertTrue(any('recovery failed' in x['output'] for x in r if not x['ok']));self.assertIn(['set','fan2','speed','100'],commands(c))
