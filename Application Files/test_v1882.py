"""Hardware-free tests of v1.8.82 cooling tools and tray wiring."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import threading
from cooling_tools import (cpu_floor,radiator_curve,radiator_args,calibrate,motherboard_channels,motherboard_boost,RadiatorBoost)
from portable import PortableController

ROOT=Path(__file__).parent
RAD='Liquid temperature 26.0 °C\nPump speed 1500 rpm\nFan speed 900 rpm'
CASE='├── Fan 1 speed 900 rpm\n└── Fan 2 speed 800 rpm'

def c_fake(raw):
    c=Mock();c.demo=False;c.kraken_initialized=True;c.hub_fan_initialized=True;c.lock=threading.Lock()
    c.run.side_effect=lambda args,dev:{'ok':True,'output':raw,'command':str(args)}
    return c

class CoolingTools(TestCase):
    def test_cpu_floor_and_native_protection(self):
        self.assertEqual(cpu_floor(35,'cpu',40),40)
        self.assertGreater(cpu_floor(60,'cpu',40),cpu_floor(60,'combined',40))
        self.assertEqual(cpu_floor(80,'combined',40),100)
        self.assertEqual(cpu_floor(45,'combined',60),60)
        for floor in range(40,101):
            pts=radiator_curve(floor);self.assertEqual(pts[-2],(45,100));self.assertEqual(pts[-1],(59,100));self.assertGreaterEqual(pts[2][1],80)
            self.assertTrue(all(a[1]<=b[1] for a,b in zip(pts,pts[1:])))
        for temp,mode,base in [(None,'cpu',40),(50,'bad',40),(50,'cpu',15)]:
            with self.assertRaises(ValueError):cpu_floor(temp,mode,base)
    def test_radiator_calibration_and_recovery(self):
        c=c_fake(RAD); j=calibrate(c,dict(group='radiator',confirmed=True,radiator_confirmed=True),sleep=lambda _:None)
        self.assertTrue(j['ok']);self.assertEqual(j['minimum_observed'],15)
        self.assertIn((['set','fan','speed','100'],'nzxt-kraken'),[a.args for a in c.run.call_args_list]);self.assertFalse(any('pump' in a.args[0] for a in c.run.call_args_list));self.assertEqual(c.cooling['mode'],'full')
    def test_case_calibration_stall(self):
        c=c_fake(CASE);duty=[100]
        def run(args,dev):
            if args[0]=='set':duty[0]=int(args[-1]);self.assertEqual(args[1],'fan2')
            raw=CASE if duty[0]>=25 else CASE.replace('800','0')
            return {'ok':True,'output':raw,'command':str(args)}
        c.run.side_effect=run;j=calibrate(c,dict(group='case',channel='fan2',confirmed=True,case_confirmed=True),sleep=lambda _:None)
        self.assertTrue(j['ok']);self.assertEqual(j['minimum_observed'],25);self.assertEqual(duty[0],100)
    def test_unsafe_temperature_no_write(self):
        c=c_fake(RAD.replace('26.0','36.0'));j=calibrate(c,dict(group='radiator',confirmed=True,radiator_confirmed=True),sleep=lambda _:None)
        self.assertFalse(j['ok']);self.assertEqual([a.args[0] for a in c.run.call_args_list],[['status']])
    def test_unapproved_and_demo_no_write(self):
        c=c_fake(RAD)
        for s in ({'group':'radiator','confirmed':False},{'group':'case','confirmed':True,'channel':'sync','case_confirmed':True}):
            with self.assertRaises(ValueError):calibrate(c,s,sleep=lambda _:None)
        c.demo=True
        with self.assertRaises(ValueError):calibrate(c,dict(group='radiator',confirmed=True,radiator_confirmed=True),sleep=lambda _:None)
        c.run.assert_not_called()
    @patch('cooling_tools.board_header', return_value='case')
    def test_motherboard_whitelist_and_restore(self, qualified):
        with TemporaryDirectory() as d:
            root=Path(d);dev=root/'hwmon1';dev.mkdir()
            for name,value in [('name','nct6799'),('fan2_input','750'),('pwm2_enable','5'),('pwm2_mode','1')]: (dev/name).write_text(value)
            other=root/'hwmon2';other.mkdir();(other/'name').write_text('amdgpu');(other/'fan1_input').write_text('900')
            rows=motherboard_channels(root);self.assertEqual(len(rows),1);self.assertTrue(rows[0]['boost'])
            with patch('cooling_tools.competing_board_control',return_value=False):
                def sleep(_): self.assertEqual((dev/'pwm2_enable').read_text().strip(),'0');(dev/'fan2_input').write_text('1400')
                j=motherboard_boost(rows[0]['id'],True,root=root,sleep=sleep)
                self.assertTrue(j['ok']);self.assertEqual(j['test_rpm'],1400);self.assertEqual((dev/'pwm2_enable').read_text().strip(),'5')
                with self.assertRaises(ValueError):motherboard_boost('../x',True,root=root)
                (dev/'pwm2_enable').write_text('1')
                with self.assertRaises(ValueError):motherboard_boost(rows[0]['id'],True,root=root)
    def test_motherboard_competitor_block(self):
        with patch('cooling_tools.competing_board_control',return_value=True):
            with self.assertRaises(ValueError):motherboard_boost('hwmon1:nct6799:2',True)
    def test_cpu_boost_start_and_stop(self):
        c=c_fake(RAD);b=RadiatorBoost(c)
        with patch('controller.cpu_temperature',return_value={'temperature':55}):
            j=b.start({'confirmed':True,'mode':'combined','floor':40});self.assertTrue(j['active']);self.assertEqual(j['floor'],52)
            j=b.stop();self.assertFalse(j['active']);self.assertIn('Full-speed recovery requested',j['message'])
        self.assertEqual(c.run.call_args_list[-2].args[0],['set','fan','speed','100'])
        self.assertEqual(c.run.call_args.args[0],['status'])
    def test_cpu_sensor_failure_no_initial_write(self):
        c=c_fake(RAD);b=RadiatorBoost(c)
        with patch('controller.cpu_temperature',return_value=None):
            with self.assertRaises(ValueError):b.start({'confirmed':True,'mode':'cpu','floor':40})
        self.assertFalse(b.active);self.assertEqual(c.run.call_args.args[0],['status'])
    def test_cpu_failure_during_loop_restores(self):
        c=c_fake(RAD);b=RadiatorBoost(c);b.floor=50;b.active=True
        b.stop_event=Mock();b.stop_event.wait.return_value=False
        with patch('controller.cpu_temperature',return_value=None): b._loop('cpu',40)
        self.assertFalse(b.active);self.assertIn('Full-speed recovery requested',b.message)
        self.assertEqual(c.run.call_args_list[-2].args[0],['set','fan','speed','100'])
        self.assertEqual(c.run.call_args.args[0],['status'])
    def test_active_boost_blocks_manual_cooling(self):
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True);c.radiator_boost.active=True
            for op in ('cooling','scan','startup','static_nzxt_test'):
                with self.assertRaises(ValueError):c.action(op,{})
    def test_ui_and_installer(self):
        html=(ROOT/'interface.html').read_text();desktop=(ROOT/'desktop_window.py').read_text();install=(ROOT/'install.sh').read_text()
        for id in ('calStart','mbBoost','radCPUStart','radCPUStop'):self.assertIn('id="'+id+'"',html)
        self.assertIn('await applySelectedProfile()',html);self.assertIn('profileApprovalReason(p.cooling)',html);self.assertIn('Apply hardware profile',desktop);self.assertIn('json.dumps(name)',desktop);self.assertIn('cooling_tools.py',install)
