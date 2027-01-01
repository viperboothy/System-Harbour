import unittest
from unittest.mock import Mock, patch
import gpu_cooling as gpu
import test_gpu_fan_control as fixture
import test_static_test as static_fixture

class CurveTransactionTests(unittest.TestCase):
    def setUp(self):
        self.f=static_fixture.StaticDiagnosticTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.points=fixture.POINTS; self.spec={'points':self.points,'zero':False}; self.staged=None
    def writer(self,p,v):
        self.f.commands.append((p.name,v))
        if p==self.f.zp:
            if v in ('0','1'): self.staged=v
            elif v=='c': p.write_text(f'FAN_ZERO_RPM_ENABLE:\n{self.staged}\nOD_RANGE:\nZERO_RPM_ENABLE: 0 1')
        elif p==self.f.path and v=='c': p.write_text(fixture.text(self.points))
    def obs(self,temp=48,zero=False,duty=None,rpm=1600):
        return self.f.obs(rpm=rpm,pwm=round((gpu.curve_duty(self.points,temp) if duty is None else duty)*255/100),temp=temp,zero=zero)
    def run_curve(self,seq=None,writer=None):
        observe=Mock(side_effect=(seq or [])+[self.obs(zero=self.spec['zero'])]*30)
        return gpu.static_test(self.f.dev,self.f.path,None,writer or self.writer,lambda:[],observe,lambda _:None,self.f.reset,keep=True,curve_spec=self.spec)
    def test_commit_order(self):
        r=self.run_curve();self.assertTrue(r['holding']);self.f.reset.assert_not_called()
        self.assertEqual(self.f.commands,[('fan_zero_rpm_enable','0')]+[('fan_curve',f'{i} {t} {d}') for i,(t,d) in enumerate(self.points)]+[('fan_curve','c'),('fan_zero_rpm_enable','c')])
    def test_curve_tracks_sampled_temperature(self):
        r=self.run_curve([self.obs(temp=40+i%25) for i in range(23)]);self.assertTrue(r['holding']);self.assertGreater(len({x['expected'] for x in r['response_check']['samples']}),10)
    def test_late_drop_recovery(self):
        r=self.run_curve([self.obs()]*8+[self.obs(duty=0,rpm=0)]*4);self.assertFalse(r['ok']);self.f.reset.assert_called_once()
    def test_no_hold_if_zero_enabled_and_fans_stopped(self):
        self.spec['zero']=True;r=self.run_curve([self.obs(zero=True,duty=0,rpm=0)]*10);self.assertFalse(r['ok']);self.f.reset.assert_called_once()
    def test_zero_preference_retained(self):
        self.spec['zero']=True;r=self.run_curve();self.assertTrue(r['holding']);self.assertFalse(any(n=='fan_zero_rpm_enable' for n,v in self.f.commands))
    def test_bad_readback_recovers(self):
        r=self.run_curve(writer=lambda p,v:self.f.writer(p,v));self.assertFalse(r['ok']);self.assertIn('readback',r['message']);self.f.reset.assert_called_once()
    def test_invalid_points_no_writes(self):
        self.spec['points']=[[40,30]]*5
        with self.assertRaises(ValueError):self.run_curve()
        self.assertEqual(self.f.commands,[])
    def test_hold_requires_privileged_session(self):
        with self.assertRaisesRegex(ValueError,'supervised'):gpu.apply_firmware(self.f.f.pci,'curve_hold',self.spec)
        with patch.object(gpu,'systemwide_state',return_value='unknown'):
            with self.assertRaisesRegex(ValueError,'Stop background'):gpu.request_fan_control({'confirmed':True,'operation':'curve_hold','pci':self.f.f.pci,'points':self.spec})
        with patch.object(gpu,'systemwide_state',return_value='inactive'):
            with self.assertRaisesRegex(ValueError,'administrator'):gpu.request_fan_control({'confirmed':True,'operation':'curve_hold','pci':self.f.f.pci,'points':self.spec})

class CurveWatchTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.FanControlTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.spec={'points':fixture.POINTS,'zero':False}; self.now=0
        self.obs=Mock(return_value={'pwm_raw':102,'pwm_max':255,'fan_rpm':1600,'hotspot':46,'zero_rpm_enabled':False})
        self.reset=Mock(return_value={'ok':True,'message':'Reset accepted.'})
        self.watch=gpu.StaticWatch(self.obs,lambda:[],self.reset,lambda:self.now,lambda _:self.f.dev)
        self.watch.start(self.f.pci,self.spec)
    def test_interpolates(self):
        r=self.watch.tick();self.assertTrue(r['holding']);self.assertAlmostEqual(r['expected_duty'],39.8,places=1)
        self.obs.return_value.update(hotspot=62,pwm_raw=166);self.assertEqual(self.watch.tick()['expected_duty'],65)
    def test_delayed_drop(self):
        self.obs.return_value.update(pwm_raw=0,fan_rpm=0)
        for _ in range(2):self.assertTrue(self.watch.tick()['holding'])
        self.assertFalse(self.watch.tick()['holding']);self.reset.assert_called_once()
    def test_curve_changed(self):
        self.f.curve.write_text(fixture.text([[0,0]]*5));self.assertFalse(self.watch.tick()['holding']);self.reset.assert_called_once()
    def test_temperature_cutoff(self):
        self.obs.return_value['hotspot']=70;self.assertFalse(self.watch.tick()['holding']);self.reset.assert_called_once()
    def test_timeout(self):
        self.now=61;self.assertFalse(self.watch.tick()['holding']);self.reset.assert_called_once()
    def test_static_replacement(self):
        self.watch.stop('Replace');self.watch.start(self.f.pci,40);self.assertTrue(self.watch.tick()['holding']);self.reset.assert_called_once()
    def test_zero_change_recovery(self):
        self.obs.return_value['zero_rpm_enabled']=True;self.assertFalse(self.watch.tick()['holding']);self.reset.assert_called_once()

class CurveProfileTests(unittest.TestCase):
    def setUp(self):
        import test_supervised_static as sf
        self.f=sf.ProfileTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def test_curve_zero_roundtrip(self):
        profile={'mode':'custom','points':fixture.POINTS,'zero':True}
        self.assertTrue(self.f.call('save',profile)['ok']);self.assertEqual(self.f.call('load')['profile'],profile)
    def test_bad_zero_preference(self):
        with self.assertRaises(ValueError):self.f.call('save',{'mode':'custom','points':fixture.POINTS,'zero':'true'})
    def test_old_curve_profile_compatible(self):
        profile={'mode':'custom','points':fixture.POINTS}
        self.f.call('save',profile);self.assertEqual(self.f.call('load')['profile'],profile)
