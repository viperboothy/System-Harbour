"""Feature-level evidence is local and cannot qualify hardware control."""
import shutil
import tempfile
from pathlib import Path
from unittest import TestCase,skipUnless

from cooler_adapters import hwmon_snapshot
from hardware_capabilities import device_catalogue
from portable import capabilities
from test_dashboard20 import HTML,check_js
from test_v1859 import LayoutParser


class Evidence(TestCase):
    def test_discovery_and_feature_labels_are_independent(self):
        def unit(name,usable=True):
            return dict(name=name,caps=capabilities(name),usable=usable)
        usb=[unit('NZXT Kraken Elite 2023'),unit('NZXT 2023 RGB Controller'),
             unit('Unknown cooler'),unit('NZXT Hue 2',False)]
        sdk={'connection_status':'Connected','devices':[
            dict(name='Memory',key='fixture',usable=True,modes=[dict(per_led=True)]),
            dict(name='Other',key='unknown',usable=False,modes=[])]}
        rows=device_catalogue(usb,sdk)
        self.assertEqual(rows[0]['features'],dict(monitoring='monitoring only',
                                                  cooling='experimental',display='experimental'))
        self.assertEqual(rows[1]['features'],{'lighting':'supported'})
        self.assertIn('control · unsupported',rows[2]['status'])
        self.assertIn('Check selection and access',rows[3]['status'])
        self.assertNotIn('unsupported',rows[3]['status'])
        self.assertEqual(rows[4]['features']['individual LEDs'],'experimental')
        self.assertIn('lighting · unsupported',rows[5]['status'])
        self.assertTrue(all('verified' not in row['status'] for row in rows))
        self.assertEqual([row['available'] for row in rows],[True,True,False,False,True,False])
        stopped=device_catalogue([],dict(sdk,connection_status='Stopped'))
        self.assertTrue(all(not d['available'] and not d['features'] for d in stopped))

    def test_gpu_zero_is_readable_and_no_sensor_means_detection_only(self):
        def card(**overrides):
            base=dict(name='Sample',vendor='AMD',pci='test',device='fixture',driver='amdgpu',
                      fan_control={'curve':'example'})
            return device_catalogue([],{},[{**base,**overrides}])[0]
        for sample in (None,False,-1,float('inf'),float('nan'),'0',{}):
            row=card(rpm=sample,temperatures={'edge':None})
            self.assertEqual(row['features'],{})
            self.assertFalse(row['available'])
            self.assertIn('detected',row['status'])
        self.assertEqual(card(rpm=0)['features']['cooling'],'experimental')
        for vendor in ('NVIDIA','Intel'):
            row=card(driver='other',vendor=vendor,utilization=0)
            self.assertEqual(row['features'],{'monitoring':'monitoring only'})
            self.assertIn('cooling · unsupported',row['status'])

    def test_control_policy_and_electrical_mode_remain_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i in (0,1,2):
                unit=root/('hwmon'+str(i))
                unit.mkdir()
                for name,value in [('name','nct6799'),('fan1_input','700'),('pwm1_enable','5'),('pwm1_mode',str(i))]:
                    (unit/name).write_text(value)
            rows=hwmon_snapshot(root)
            self.assertEqual([d['signal'] for d in rows],['DC','PWM','Unknown signal'])
            self.assertTrue(all(d['pwm_mode']==5 and d['control']=='not assessed' for d in rows))

    def test_key_is_present_in_hardware_and_setup(self):
        parser=LayoutParser();parser.feed(HTML)
        for key,parent in [('featureRows','setupPanel'),('wizardFeatures','setupWizard')]:
            self.assertIn(parent,[a.get('id') for _,a in parser.nodes[key][0][2]])
        matrix=Path(__file__).with_name('COMPATIBILITY.md').read_text()
        for label in ['Verified','Supported','Experimental','Monitoring only','Detected','Unsupported']:
            self.assertIn('<dt>'+label+'</dt>',HTML)
            self.assertIn('| '+label+' |',matrix)

    @skipUnless(shutil.which('node'),'Node required')
    def test_stale_display_downgrades_and_stops_do_not_reuse_last_capabilities(self):
        code=HTML[HTML.index('function featureRows('):HTML.index('function currentFeatureRows(')]
        check_js("""
const gpu={backend:'amdgpu',model:'Example',available:true,status:'cooling · experimental'};
const light={backend:'OpenRGB',model:'Sample',available:true,status:'lighting · experimental'};
const rows=featureRows([light],[gpu],'Stopped',false);
assert.equal(rows.some(r=>r.usable),false);
assert.match(rows[0].details,/stopped/);assert.match(rows[1].details,/fresh GPU readings/);
assert.ok(!JSON.stringify(rows).includes('experimental'));
const fresh=featureRows([light],[gpu],'Connected',true);
assert.ok(fresh.every(r=>r.usable&&r.details.includes('experimental')));
""",code)
