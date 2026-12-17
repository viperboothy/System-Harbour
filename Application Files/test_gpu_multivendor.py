import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import subprocess
from gpu_cooling import gpus, nvidia_sensors

class MultiVendorGPU(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.drm=self.root/'drm'; self.drm.mkdir(); self.pci=self.root/'pci'; self.pci.mkdir()
    def device(self,pci,vendor,driver=None,card=None,metrics=None,cls='0x030000'):
        p=self.pci/pci; p.mkdir(); (p/'vendor').write_text(vendor); (p/'device').write_text('0x1234');(p/'class').write_text(cls)
        if driver:
            d=self.root/'drivers'/driver;d.mkdir(parents=True,exist_ok=True);(p/'driver').symlink_to(d)
        if card is not None:
            c=self.drm/f'card{card}';c.mkdir();(c/'device').symlink_to(p)
        if metrics is not None:
            h=p/'hwmon/hwmon0';h.mkdir(parents=True);(h/'name').write_text(driver)
            for k,v in metrics.items():(h/k).write_text(str(v))
        return p
    def test_multi_vendor_and_dedup(self):
        self.device('0000:01:00.0','0x1002','amdgpu',0,{'temp1_input':42000,'temp1_label':'edge','fan1_input':1200})
        self.device('0000:02:00.0','0x8086','xe',1,{'temp1_input':51000,'power1_input':21000000})
        self.device('0000:03:00.0','0x10de','nvidia',2)
        nv=Mock(return_value={'0000:03:00.0':{'name':'GeForce Test','temperatures':{'gpu':60},'duty':35,'utilization':80,'power':120}})
        rows=gpus(self.drm,self.pci,nv);self.assertEqual([x['vendor'] for x in rows],['AMD','Intel','NVIDIA']); self.assertEqual(rows[0]['rpm'],1200);self.assertEqual(rows[1]['power'],21);self.assertEqual(rows[2]['duty'],35);self.assertIsNone(rows[2]['rpm']);self.assertTrue(all(not x['control_enabled'] for x in rows));nv.assert_called_once()
    def test_unbound_gpu_and_non_display(self):
        self.device('0000:04:00.0','0x8086');self.device('0000:05:00.0','0x8086',cls='0x020000');rows=gpus(self.drm,self.pci);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['temperatures'],{});self.assertIsNone(rows[0]['rpm'])
    def test_multiple_nvidia_one_query(self):
        self.device('0000:01:00.0','0x10de','nvidia',0);self.device('0000:02:00.0','0x10de','nvidia',1);nv=Mock(return_value={});self.assertEqual(len(gpus(self.drm,self.pci,nv)),2);nv.assert_called_once()
    def test_nvidia_csv_na_and_domain(self):
        with patch('gpu_cooling.shutil.which',return_value='/usr/bin/nvidia-smi'),patch('gpu_cooling.subprocess.run',return_value=Mock(returncode=0,stdout='00000000:03:00.0, GeForce, 55, 0, [N/A], 32.5\ninvalid, bad, 1, 2, 3, 4\n')) as run:
            data=nvidia_sensors();self.assertEqual(data['0000:03:00.0']['duty'],0);self.assertIsNone(data['0000:03:00.0']['utilization']);self.assertEqual(data['0000:03:00.0']['power'],32.5);self.assertEqual(len(data),1);self.assertEqual(run.call_args.kwargs['timeout'],2)
    def test_nvidia_unavailable(self):
        with patch('gpu_cooling.shutil.which',return_value=None):self.assertEqual(nvidia_sensors(),{})
        with patch('gpu_cooling.shutil.which',return_value='/usr/bin/nvidia-smi'),patch('gpu_cooling.subprocess.run',side_effect=subprocess.TimeoutExpired('nvidia-smi',2)):self.assertEqual(nvidia_sensors(),{})
    def test_intel_legacy_no_false_amd_curve(self):
        p=self.device('0000:00:02.0','0x8086','i915',0,{'temp1_input':0,'pwm1':128,'pwm1_max':255});c=p/'gpu_od/fan_ctrl';c.mkdir(parents=True);(c/'fan_curve').write_text('fake');row=gpus(self.drm,self.pci)[0];self.assertEqual(row['temperatures'],{'temp1':0.0});self.assertFalse(row['curve_present']);self.assertEqual(row['duty'],50)
    def test_amd_curve_is_read_only(self):
        p=self.device('0000:01:00.0','0x1002','amdgpu',0);c=p/'gpu_od/fan_ctrl';c.mkdir(parents=True);f=c/'fan_curve';f.write_text('0 30 20');row=gpus(self.drm,self.pci)[0];self.assertTrue(row['curve_present']);self.assertFalse(row['control_enabled']);self.assertEqual(f.read_text(),'0 30 20')
