"""Regression coverage for bounded RGB recovery, tray list preloading, GIF receipt reuse."""
import unittest,json,base64
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from external_rgb import ExternalRGB
from lcd_repair import gif_attachment,gif_key,save_gif_receipt,reuse_gif,install_gif_memory_checks,MODEL
from portable import PortableController
from test_gif_memory import table,record
ROOT=Path(__file__).parent
class ReliabilityTests(unittest.TestCase):
    def test_retry_listening_server(self):
        e=ExternalRGB();e.manager=Mock();e.manager.listening.return_value=True
        e.sdk_request=Mock(return_value={'ok':True,'devices':[],'message':'ok'})
        result,msg=e.recover_sdk('python',{'action':'apply'})
        self.assertTrue(result['ok']);self.assertIn('once',msg);e.manager.start.assert_not_called();e.manager.stop.assert_not_called();e.sdk_request.assert_called_once()
    def managed(self):
        e=ExternalRGB();m=e.manager=Mock();m.listening.return_value=False;m.running.return_value=False;m.other_running.return_value=False;m.gui=None;m.detector_config.return_value=({}, {'GPU':True,'NZXT':False});m.approved_detectors.return_value=['GPU'];m.verified_detectors.return_value=['GPU'];m.is_nzxt_detector.side_effect=lambda n:n=='NZXT';e.sdk_request=Mock(side_effect=[{'ok':True,'devices':[{'type':'GPU','usable':True,'nzxt':False}]},{'ok':True,'devices':[],'message':'ok'}]);return e,m
    def test_managed_restart_once(self):
        e,m=self.managed();r,msg=e.recover_sdk('python',{'action':'apply'});self.assertTrue(r['ok']);m.start.assert_called_once_with(True);m.invalidate_verification.assert_called_once();m.remember_verified.assert_called_once();self.assertTrue(e.recovery_used)
        with self.assertRaises(ValueError):e.recover_sdk('python',{'action':'apply'})
        m.start.assert_called_once()
    def test_refuse_changed_or_competing_backend(self):
        for change in ('approval','other','not_owned','live'):
            e,m=self.managed()
            if change=='approval':m.verified_detectors.return_value=[]
            elif change=='other':m.other_running.return_value=True
            elif change=='not_owned':m.process=None
            else:m.running.return_value=True
            with self.assertRaises(ValueError):e.recover_sdk('python',{'action':'apply'})
            m.start.assert_not_called();m.stop.assert_not_called()
    def test_failed_recovery_stops_only_managed(self):
        e,m=self.managed();e.sdk_request=Mock(return_value={'ok':False,'message':'disconnect'})
        with self.assertRaises(ValueError):e.recover_sdk('python',{'action':'apply'})
        m.stop.assert_called_once();m.remember_verified.assert_not_called()
    def test_action_disconnect_retries_exact_request(self):
        with TemporaryDirectory() as d:
            e=ExternalRGB();e.venv=Path(d);(e.venv/'bin').mkdir();(e.venv/'bin/python').touch();e.manager=Mock();e.manager.listening.return_value=True
            row={'key':'gpu','usable':True,'nzxt':False,'modes':[{'name':'Static','color':True}]};e.devices=[row]
            e.sdk_request=Mock(side_effect=[{'ok':False,'message':'OpenRGBDisconnected'},{'ok':True,'devices':[row],'message':'accepted'}]);r=e.action('external_apply',{'key':'gpu','mode':'Static','color':'abcdef'})
            self.assertTrue(r[0]['ok']);self.assertIn('Retried',r[0]['output']);self.assertEqual(e.sdk_request.call_args_list[0],e.sdk_request.call_args_list[1]);self.assertEqual(e.connection_status,'Connected')
    def test_gif_receipt_reuses_only_matching_slot(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'receipt';a=['boot','serial','1-2','1','3'];key=['hash',0,True,False,'1.16.0'];raw=table(record(4,0,10));dev=SimpleNamespace(_query_buckets=Mock(return_value=raw),_switch_bucket=Mock(return_value=True))
            save_gif_receipt(p,a,key,4,raw);self.assertTrue(reuse_gif(dev,p,a,key));dev._switch_bucket.assert_called_once_with(4)
            for identity,k in ((['different'],key),(a,['other'])):self.assertFalse(reuse_gif(dev,p,identity,k))
            dev._query_buckets.return_value=table(record(4,1,10));self.assertFalse(reuse_gif(dev,p,a,key));self.assertEqual(dev._switch_bucket.call_count,1)
            self.assertEqual(p.stat().st_mode&0o777,0o600)
    def test_attachment_requires_unique_serial_and_connection(self):
        with TemporaryDirectory() as d:
            root=Path(d);boot=root/'boot';boot.write_text('boot');usb=root/'usb';usb.mkdir();dev=SimpleNamespace(device=SimpleNamespace(serial_number='serial\0'))
            for name in ('1-2','1-3'):
                entry=usb/name;entry.mkdir()
                for k,v in {'idVendor':'1e71','idProduct':'300c','serial':'serial','busnum':'1','devnum':'3'}.items():(entry/k).write_text(v)
                if name=='1-2':self.assertEqual(gif_attachment(dev,usb,boot),['boot','serial','1-2','1','3'])
            self.assertIsNone(gif_attachment(dev,usb,boot))
    def test_startup_reuse_only_and_preserve_saved_asset(self):
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True);c.action('startup');c.selected['nzxt-kraken']=MODEL;c.lcd_repair_enabled=True;c.demo=False;c.binary='/mock/liquidctl';c.kraken_initialized=True
            s={'mode':'gif','image':base64.b64encode((ROOT/'samples/lcd-test.gif').read_bytes()).decode()};c.remember_applied_lcd(s);c.execute=Mock(return_value={'ok':True,'command':'list','output':'Device #0: '+MODEL});results=[]
            with patch.object(c,'lcd_process',return_value={'ok':True,'command':'repair','output':'GIF reuse unavailable; no upload attempted.'}) as proc:
                c.restore_saved_lcd(results);self.assertIn('--reuse-only',proc.call_args.args[0]);self.assertIn('no verified slot',c.lcd_saved_status);self.assertFalse(c.lcd_restore_only)
                self.assertEqual(c.read_saved_lcd()['settings']['image'],s['image'])
                c.kraken_action('lcd',s,[]);self.assertNotIn('--reuse-only',proc.call_args.args[0])
    def test_tray_preloads_and_has_native_fallback(self):
        s=(ROOT/'desktop_window.py').read_text();h=(ROOT/'interface.html').read_text()
        self.assertIn('profile_timer.start(1000)',s);self.assertNotIn('quick=menu.addMenu',s);self.assertIn('QInputDialog.getItem',s);self.assertIn('JSON.stringify(window.nzxtTrayProfiles())',s);self.assertNotIn('menu.aboutToShow.connect(refresh_tray_profiles)',s);self.assertIn('await applySelectedProfile()',h);self.assertIn('if(listChanged)renderGameProfiles()',h)
