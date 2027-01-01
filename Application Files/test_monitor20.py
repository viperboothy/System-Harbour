"""Isolated demand polling, fallback and device identity. No physical probes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from controller import LiveMonitor,host_readings
from hardware_capabilities import device_catalogue
from portable import PortableController
from system_monitor import SnapshotReader,HostSampler


class Coalescing(unittest.TestCase):
    def reader(self, read, clock=time.monotonic, **options):
        reader=SnapshotReader(read,clock,**options)
        self.addCleanup(reader.close)
        return reader

    def test_concurrent_windows_share_one_read_and_cannot_mutate_cache(self):
        start,release=threading.Event(),threading.Event()
        def sample():
            start.set()
            release.wait(1)
            return {'card':{'rpm':984}}
        read=Mock(side_effect=sample)
        reader=self.reader(read)
        with ThreadPoolExecutor(8) as pool:
            calls=[pool.submit(reader.snapshot) for _ in range(8)]
            self.assertTrue(start.wait(.5))
            release.set()
            results=[call.result(1) for call in calls]
        self.assertEqual({s['sample_id'] for s in results},{1})
        read.assert_called_once()
        results[0]['card']['rpm']=0
        self.assertEqual(reader.snapshot()['card']['rpm'],984)
        self.assertEqual(reader.snapshot(fresh=True)['sample_id'],2)

    def test_stale_slow_exception_and_recovery(self):
        clock=Mock(return_value=30)
        def old():
            clock.return_value=55
            return {'bad':True}
        reader=self.reader(Mock(side_effect=[None,TimeoutError(),{'good':True}]),clock)
        self.assertIsNone(reader.snapshot())
        self.assertIsNone(reader.snapshot())
        self.assertTrue(reader.snapshot()['good'])
        reader.read=old
        self.assertIsNone(reader.snapshot(fresh=True))

    def test_cancel_during_slow_read_never_republishes_it(self):
        started,release=threading.Event(),threading.Event()
        def slow():
            started.set()
            release.wait(.5)
            return {'before':True}
        reader=self.reader(slow)
        with ThreadPoolExecutor(1) as pool:
            call=pool.submit(reader.snapshot)
            self.assertTrue(started.wait(.4))
            reader.invalidate()
            self.assertIsNone(call.result(.5))
            reader.read=lambda:{'after':True}
            release.set()
            self.assertTrue(reader.snapshot()['after'])
        reader.close()
        self.assertIsNone(reader.snapshot())
        self.assertFalse(reader.thread.is_alive())

    def test_timeout_does_not_spawn_more_workers(self):
        release=threading.Event()
        sample=Mock(side_effect=lambda:release.wait(.5))
        reader=self.reader(sample,timeout=.02)
        try:
            self.assertIsNone(reader.snapshot())
            self.assertIsNone(reader.snapshot())
            sample.assert_called_once()
        finally:
            reader.invalidate()
            release.set()

    def test_negative_clock_or_resume_do_not_extend_freshness(self):
        clock=Mock(return_value=120)
        reader=self.reader(lambda:{'ok':True},clock)
        self.assertEqual(reader.snapshot()['sample_id'],1)
        for sequence,now in enumerate((91,2500),2):
            clock.return_value=now
            self.assertEqual(reader.snapshot()['sample_id'],sequence)

    def test_usb_monitor_recovers_from_optional_driver_errors_then_closes(self):
        resumed=threading.Event()
        def read():
            if not resumed.is_set():
                resumed.set()
                raise KeyError('incomplete response')
            return dict(busy=False,readings={})
        c=SimpleNamespace(startup_done=True,live_readings=read)
        monitor=LiveMonitor(c,.05)
        try:
            self.assertTrue(resumed.wait(1))
            deadline=time.monotonic()+1
            while monitor.snapshot().get('busy') and time.monotonic()<deadline:
                time.sleep(.01)
            self.assertFalse(monitor.snapshot()['busy'])
        finally:
            monitor.close()
        self.assertTrue(monitor.snapshot()['stale'])


class Integrations(unittest.TestCase):
    def test_new_selection_or_rescan_never_reuses_an_old_reading(self):
        from game_profiles import connected_profiles
        with tempfile.TemporaryDirectory() as root:
            c=PortableController(config=root,demo=True)
            c.action('startup')
            monitor=LiveMonitor.__new__(LiveMonitor)
            monitor.controller=c
            monitor.guard=threading.Lock()
            monitor.interval=1
            monitor.sampled_at=5
            monitor.result=c.live_readings()
            initial=c.selected.copy()
            with patch('controller.monitoring_clock',return_value=6):
                self.assertFalse(monitor.snapshot()['busy'])
                self.assertTrue(connected_profiles(c,monitor.result))
                c.choose('nzxt-rgb',None)
                self.assertFalse(monitor.snapshot()['busy'])
                c.choose('nzxt-rgb',initial['nzxt-rgb'])
                c.action('scan')
                self.assertEqual(c.selected,initial)
                self.assertTrue(monitor.snapshot()['stale'])
                self.assertIsNone(connected_profiles(c,monitor.result))
                monitor.result=c.live_readings()
                self.assertTrue(connected_profiles(c,monitor.snapshot()))
                c.choose('nzxt-kraken',None)
                self.assertTrue(monitor.snapshot()['stale'])

    def test_identity_is_independent_of_position_and_not_raw(self):
        one=dict(name='Controller',caps={'rgb':['sync']},usable=True,id='1')
        two=dict(name='Cooler',caps={'kraken':True},usable=True,id='2')
        ext={'devices':[dict(key='sample-private',name='Memory',usable=True,modes=[{'name':'Static'}])],
             'connection_status':'Connected'}
        first=device_catalogue([one,two],ext)
        second=device_catalogue([dict(two,id='5'),dict(one,id='9')],ext)
        self.assertEqual({r['model']:r['identity'] for r in first},{r['model']:r['identity'] for r in second})
        self.assertTrue(all(r['available'] for r in first))
        self.assertNotIn('sample-private',str(first))
        for item in device_catalogue([one,one],{}):
            self.assertFalse(item['available'])
            self.assertIsNone(item['identity'])

    def test_openrgb_conflict_and_manual_stop_do_not_grant_control(self):
        unit=dict(key='ram',name='Memory',usable=True,modes=['test'])
        for state,units in [('Stopped',[unit]),('Connected',[unit,{'nzxt':True}]),('Connected',[unit,unit])]:
            rows=device_catalogue([],dict(devices=units,connection_status=state))
            self.assertTrue(rows)
            self.assertFalse(any(d['available'] for d in rows))

    def test_failure_of_one_backend_does_not_block_another(self):
        with tempfile.TemporaryDirectory() as folder,patch('external_rgb.ExternalRGB',side_effect=ImportError):
            c=PortableController(config=folder,demo=True)
            self.assertFalse(c.action('external_startup')['ok'])
            self.assertEqual(c.state()['external']['capability'],'unavailable')
            self.assertTrue(c.action('startup')['ok'])
            self.assertEqual(c.live_readings()['readings']['nzxt-kraken']['values']['pump'],2100)
        with tempfile.TemporaryDirectory() as folder:
            c=PortableController(config=folder,demo=True)
            with patch.object(c,'scan',side_effect=TimeoutError):
                self.assertFalse(c.action('startup')['ok'])
            self.assertTrue(c.action('external_startup')['ok'])
            self.assertFalse(c.kraken_initialized)

    def test_cpu_and_ram_survive_gpu_failure_without_demo_fallback(self):
        server=SimpleNamespace(controller=SimpleNamespace(demo=False))
        with patch('controller.cpu_temperature',return_value={'temperature':53}), \
                patch('system_monitor.HOST.sample',return_value=dict(memory_total=9000)), \
                patch('gpu_cooling.gpus',side_effect=RuntimeError('private')), \
                patch('gpu_cooling.detected_conflicts',return_value=[]), \
                patch('driver_setup.driver_status',side_effect=OSError):
            sample=host_readings(server)
        self.assertEqual(sample['cpu']['temperature'],53)
        self.assertEqual(sample['host']['memory_total'],9000)
        self.assertEqual(sample['gpus'],[])
        self.assertEqual(sample['driver_status']['state'],'unknown')
        self.assertEqual(sample['unavailable'],['GPU','driver'])
        self.assertNotIn('private',str(sample))

    def test_broken_optional_gpu_reader_does_not_hide_other_adapters(self):
        import gpu_cooling as gpu
        import test_gpu_multivendor as fixtures
        cards=fixtures.MultiVendorGPU()
        self.addCleanup(cards.doCleanups)
        cards.setUp()
        cards.device('0000:01:00.0','0x10de','nvidia',0)
        cards.device('0000:02:00.0','0x8086','xe',1,{'temp1_input':45000})
        for reader in (Mock(side_effect=TimeoutError),Mock(return_value=None),
                       Mock(return_value={'0000:01:00.0':{'temperatures':None}})):
            with self.subTest(reader=reader):
                first,second=gpu.gpus(cards.drm,cards.pci,reader)
                self.assertEqual(first['temperatures'],{})
                self.assertEqual(second['temperatures'],{'temp1':45.0})
                reader.assert_called_once()

    def test_missing_service_status_and_failed_gpu_inventory_stay_unknown(self):
        server=SimpleNamespace(controller=SimpleNamespace(demo=False))
        with patch('controller.cpu_temperature',return_value={'temperature':53}), \
                patch('system_monitor.HOST.sample',return_value=dict(memory_total=9000)), \
                patch('gpu_cooling.gpus',side_effect=OverflowError), \
                patch('gpu_cooling.detected_conflicts',side_effect=TimeoutError), \
                patch('driver_setup.driver_status',return_value={}):
            sample=host_readings(server)
        self.assertEqual(sample['cpu']['temperature'],53)
        self.assertEqual(sample['host']['memory_total'],9000)
        self.assertEqual(sample['capabilities'],{'gpu_monitoring':'unknown','gpu_cooling':'unknown'})
        self.assertIsNone(sample['cooling_conflicts'])
        self.assertEqual(sample['driver_status']['state'],'unknown')
        self.assertCountEqual(sample['unavailable'],['GPU','driver','conflicts'])

    def test_failed_cpu_sensor_does_not_hide_other_package(self):
        import controller
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            board=root/'hwmon0'
            board.mkdir()
            for name,value in {'name':'coretemp','temp1_label':'Package id 0','temp1_input':'9'*400,
                               'temp2_label':'Package id 1','temp2_input':'43400'}.items():
                (board/name).write_text(value)
            self.assertEqual(controller.cpu_temperature(root,root)['temperature'],43.4)

    def test_memory_metrics_do_not_invent_missing_swap(self):
        with tempfile.TemporaryDirectory() as folder:
            sampler=HostSampler(folder)
            p=Path(folder)/'meminfo'
            p.write_text('MemTotal: 2048 kB\nMemAvailable: 1024 kB\n')
            self.assertIsNone(sampler.sample()['swap_used'])
            p.write_text(p.read_text()+'SwapTotal: 512 kB\nSwapFree: 512 kB\n')
            self.assertEqual(sampler.sample()['swap_used'],0)

    def test_demo_telemetry_has_no_live_dependencies(self):
        with patch('gpu_cooling.gpus',side_effect=AssertionError), \
                patch('controller.cpu_temperature',side_effect=AssertionError), \
                patch('driver_setup.driver_status',side_effect=AssertionError):
            out=host_readings(SimpleNamespace(controller=SimpleNamespace(demo=True)))
        self.assertEqual(out['cpu']['driver'],'Demo')
        self.assertFalse(out['gpus'][0]['fan_control'])
        self.assertEqual(out['gpu_devices'][0]['features'],{'monitoring':'monitoring only'})
