import tempfile, unittest, subprocess, os
from pathlib import Path
from unittest.mock import patch
from portable import PortableController, names_from_list, capabilities

class PortableTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.c=PortableController(config=self.root/'config',demo=True)
    def tearDown(self):self.tmp.cleanup()
    def test_list_formats(self):
        self.assertEqual(names_from_list('Device #0: NZXT 2023 RGB Controller\nDevice ID 2: NZXT Kraken 2023'), [('0','NZXT 2023 RGB Controller'),('2','NZXT Kraken 2023')])
    def test_filtered_result_format(self):
        self.assertEqual(names_from_list('Result #0: NZXT 2023 RGB Controller\n  Vendor ID: 0x1e71'), [('0','NZXT 2023 RGB Controller')])
        self.assertEqual(names_from_list('Result #0: NZXT 2023 RGB Controller\r\nResult #1: NZXT 2023 RGB Controller\r\n'), [('0','NZXT 2023 RGB Controller'),('1','NZXT 2023 RGB Controller')])
    def test_real_report_color_change(self):
        self.c.demo=False; name='NZXT 2023 RGB Controller'; calls=[]
        def run(args):
            calls.append(args)
            out='Device #0: '+name if args==['list'] else 'Result #0: '+name if args[-1]=='list' else 'OK'
            return dict(ok=True,command='mock',output=out)
        with patch('portable.find_liquidctl',return_value='/mock/liquidctl'),patch.object(self.c,'execute',side_effect=run):
            self.c.action('scan')
            self.assertEqual(self.c.selected['nzxt-rgb'],name)
            self.assertTrue(self.c.action('apply',dict(target='sync',effect='fixed',colors=['ff0000']))['ok'])
            self.assertIn(['--match',name,'initialize'],calls)
            self.assertIn(['--match',name,'set','sync','color','fixed','ff0000'],calls)
    def test_filtered_result_wrong_device(self):
        self.c.demo=False; name='NZXT 2023 RGB Controller'; calls=[]
        def run(args):
            calls.append(args)
            out='Device #0: '+name if args==['list'] else 'Result #0: NZXT HUE 2' if args[-1]=='list' else 'OK'
            return dict(ok=True,command='mock',output=out)
        with patch('portable.find_liquidctl',return_value='/mock/liquidctl'),patch.object(self.c,'execute',side_effect=run):
            self.c.action('scan')
            self.assertFalse(self.c.action('initialize')['ok'])
            self.assertFalse(any(a[-1]=='initialize' for a in calls))
    def test_caps(self):
        self.assertEqual(capabilities('NZXT RGB & Fan Controller (3+6 channels)')['rgb'],[])
        self.assertTrue(capabilities('NZXT RGB & Fan Controller (3+6 channels)')['fan'])
        self.assertEqual(capabilities('NZXT Smart Device V2')['rgb'],['sync','led1','led2'])
        self.assertEqual(capabilities('NZXT HUE 2')['rgb'][-1],'led4')
        self.assertFalse(capabilities('NZXT unknown')['kraken'])
    def test_demo_scan_select_apply(self):
        self.assertTrue(self.c.action('scan')['ok']);self.assertEqual(len(self.c.devices),3)
        self.assertEqual(self.c.selected['nzxt-rgb'],'NZXT 2023 RGB Controller')
        self.assertTrue(self.c.action('apply',dict(target='led3',effect='fixed',colors=['123456']))['ok'])
        self.assertTrue(self.c.action('kraken_init')['ok']);self.assertTrue(self.c.action('hub_fan_init')['ok'])
        with self.assertRaises(ValueError):self.c.action('apply',dict(target='led4',effect='fixed',colors=['123456']))
        self.c.action('scan');self.assertFalse(self.c.kraken_initialized);self.assertTrue(self.c.profile)
    def test_ambiguous_and_permission(self):
        self.c.demo=False
        listing='Device #0: NZXT 2023 RGB Controller\nDevice #1: NZXT 2023 RGB Controller\nDevice #2: NZXT Kraken 2023'
        def run(args):return dict(ok=args==['list'],command='mock',output=listing if args==['list'] else 'Permission denied')
        with patch('portable.find_liquidctl',return_value='/mock/liquidctl'),patch.object(self.c,'execute',side_effect=run):
            self.c.action('scan');self.assertTrue(all(not d['usable'] for d in self.c.devices));self.assertIsNone(self.c.selected['nzxt-rgb']);self.assertFalse(self.c.action('initialize')['ok'])
    def test_select_unique_and_recheck(self):
        self.c.demo=False; listing='Device #0: NZXT 2023 RGB Controller\nDevice #1: NZXT HUE 2';calls=[]
        def run(args):
            calls.append(args)
            out=listing if args==['list'] else 'OK'
            if args[-1]=='list' and args[0]=='--match':out='Result #0: '+args[1]+'\nResult #1: '+args[1]
            return dict(ok=True,command='mock',output=out)
        with patch('portable.find_liquidctl',return_value='/mock/liquidctl'),patch.object(self.c,'execute',side_effect=run):
            self.c.action('scan');self.assertIsNone(self.c.selected['nzxt-rgb']);self.c.action('select_device',dict(role='nzxt-rgb',name='NZXT HUE 2'));self.assertIn('led4',self.c.rgb_targets());self.assertFalse(self.c.action('initialize')['ok']);self.assertFalse(any(a[-1]=='initialize' for a in calls))
    def test_repair_demo_and_terminal(self):
        self.assertTrue(self.c.action('repair',dict(kind='permissions'))['ok']);self.c.demo=False
        with patch('portable.shutil.which',return_value='/usr/bin/konsole'),patch('portable.subprocess.Popen') as pop:
            self.c.action('repair',dict(kind='install'));self.assertIn('setup.sh',pop.call_args.args[0][4]);self.assertIn('install',pop.call_args.args[0])
    def test_alias_script_backup(self):
        home=self.root/'home';home.mkdir();rc=home/'.bashrc';rc.write_text('# existing\n');exe=self.root/'liquidctl';exe.write_text('#!/bin/sh\nexit 0');exe.chmod(0o755)
        p=subprocess.run(['bash',str(Path(__file__).with_name('setup.sh')),'aliases',str(exe),'NZXT HUE 2','NZXT Kraken 2023'],input='y\n',text=True,capture_output=True,env={**os.environ,'HOME':str(home)})
        self.assertEqual(p.returncode,0,p.stderr);self.assertIn('NZXT HUE 2',rc.read_text());self.assertEqual(len(list(home.glob('.bashrc.nzxt-backup-*'))),1)
