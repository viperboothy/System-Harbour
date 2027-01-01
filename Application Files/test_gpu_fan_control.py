import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
from gpu_cooling import parse_curve,recommended_curve,validate_curve,apply_firmware,request_fan_control,curve_info

POINTS=[[40,30],[51,48],[62,65],[74,82],[85,100]]
def text(points=POINTS,limits='25C 100C',duties='15% 100%'):
    return 'OD_FAN_CURVE:\n'+''.join(f'{i}: {t}C {d}%\n' for i,(t,d) in enumerate(points))+'OD_RANGE:\nFAN_CURVE(hotspot temp): '+limits+'\nFAN_CURVE(fan speed): '+duties+'\n'

class FanControlTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.pci='0000:03:00.0';self.dev=self.root/self.pci;self.dev.mkdir();(self.dev/'vendor').write_text('0x1002');(self.dev/'class').write_text('0x030000');driver=self.root/'amdgpu';driver.mkdir();(self.dev/'driver').symlink_to(driver);self.curve=self.dev/'gpu_od/fan_ctrl/fan_curve';self.curve.parent.mkdir(parents=True);self.curve.write_text(text());hw=self.dev/'hwmon/hwmon0';hw.mkdir(parents=True);(hw/'name').write_text('amdgpu');(hw/'temp2_label').write_text('junction');self.sensor=hw/'temp2_input';self.sensor.write_text('45000');self.commands=[]
    def writer(self,path,value):
        self.assertEqual(path,self.curve);self.commands.append(value)
        if value=='c': self.curve.write_text(text(POINTS))
    def apply(self,operation='apply',points=POINTS,writer=None,conflicts=lambda:[]):
        return apply_firmware(self.pci,operation,points,self.root,writer or self.writer,conflicts)
    def test_parse_and_recommended(self):
        info=parse_curve(text());self.assertEqual(info['points'],POINTS);self.assertEqual(info['duty_min'],15);validate_curve(info,recommended_curve(info));self.assertIsNotNone(curve_info(self.dev,'amdgpu',text()))
    def test_invalid_ranges(self):
        for t in [text(limits='0C 0C'),text(duties='0% 0%'),text(duties='15% 80%'),'0: 40C 20%',text(limits='85C 100C')]: self.assertIsNone(parse_curve(t))
    def test_read_only_driver_attribute(self):
        self.curve.chmod(0o444);self.assertIsNone(curve_info(self.dev,'amdgpu',text()));self.assertRaises(ValueError,self.apply);self.assertEqual(self.commands,[])
    def test_apply_commit(self):
        self.assertTrue(self.apply()['ok']);self.assertEqual(self.commands,[f'{i} {t} {d}' for i,(t,d) in enumerate(POINTS)]+['c'])
    def test_reset(self):
        self.assertTrue(self.apply('reset')['ok']);self.assertEqual(self.commands,['r'])
    def test_invalid_duty_and_order(self):
        for p in [[[40,10],*POINTS[1:]],[[40,80],*POINTS[1:]],[POINTS[0],POINTS[0],*POINTS[2:]],POINTS[:-1]+[[90,100]],POINTS[:-1]+[[85,90]],[[40,30],[51,30],[62,30],[74,30],[85,100]],[[True,30],*POINTS[1:]]]: self.assertRaises(ValueError,self.apply,'apply',p)
        self.assertEqual(self.commands,[])
    def test_conflict(self):
        self.assertRaisesRegex(ValueError,'competing',self.apply,conflicts=lambda:['lact']);self.assertEqual(self.commands,[])
    def test_hot_or_missing_sensor(self):
        for val in ['75000','0','not available']:
            self.sensor.write_text(val);self.assertRaisesRegex(ValueError,'hotspot',self.apply)
        self.assertEqual(self.commands,[])
    def test_failed_commit_resets(self):
        def fail(path,value):
            self.commands.append(value)
            if value=='c': raise OSError('driver error')
        self.assertRaisesRegex(ValueError,'reset command sent',self.apply,writer=fail);self.assertEqual(self.commands[-2:],['c','r'])
    def test_readback_mismatch_resets(self):
        altered=[p[:] for p in POINTS];altered[0][1]=31
        self.assertRaisesRegex(ValueError,'readback',self.apply,points=altered);self.assertEqual(self.commands[-1],'r')
    def test_reset_failure_reported(self):
        def fail(path,value): raise OSError('driver error')
        self.assertRaisesRegex(ValueError,'reset also failed',self.apply,writer=fail)
    def test_wrong_vendor(self):
        (self.dev/'vendor').write_text('0x10de');self.assertRaises(ValueError,self.apply);self.assertEqual(self.commands,[])
    def test_demo_unconfirmed_and_bad_pci(self):
        self.assertRaises(ValueError,request_fan_control,{},True);self.assertRaises(ValueError,request_fan_control,{})
        self.assertRaises(ValueError,request_fan_control,{'confirmed':True,'pci':'../../etc','operation':'reset'})
    @patch('gpu_cooling.permanent_state',return_value='not_installed')
    @patch('gpu_cooling.systemwide_state',return_value='inactive')
    def test_authorization_cancelled(self, _service, _state):
        with patch('gpu_cooling.curve_path',return_value=self.curve),patch('gpu_cooling.os.access',return_value=False),patch('gpu_cooling.shutil.which',return_value='/usr/bin/pkexec'),patch('gpu_cooling.subprocess.run',return_value=Mock(returncode=126,stdout='',stderr='Denied')) as run:
            self.assertRaisesRegex(ValueError,'Denied',request_fan_control,{'confirmed':True,'pci':self.pci,'operation':'apply','points':POINTS})
            self.assertEqual(run.call_args.args[0][:4],['/usr/bin/pkexec','/usr/bin/python3','-I','-c'])
    def test_zero_readback_with_valid_limits(self):
        zeros=[[0,0]]*5
        self.curve.write_text(text(zeros))
        info=curve_info(self.dev,'amdgpu',text(zeros))
        self.assertIsNotNone(info)
        self.assertFalse(info['current_valid'])
        self.assertEqual(info['points'],zeros)
        self.assertEqual(info['suggested'],POINTS)
        self.assertRaises(ValueError,self.apply,'apply',zeros)
        self.assertEqual(self.commands,[])
    def test_zero_readback_with_invalid_limits(self):
        self.assertIsNone(parse_curve(text([[0,0]]*5,limits='0C 0C',duties='0% 0%')))
    def test_factory_points_below_custom_minimum(self):
        points=[[35,15],[45,20],[55,30],[70,50],[95,90]]
        self.assertTrue(parse_curve(text(points))['current_valid'])
        self.assertRaises(ValueError,validate_curve,parse_curve(text(points)),points)
