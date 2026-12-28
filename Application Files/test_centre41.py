"""Kraken backlight test with timer and device commands replaced by fixtures."""
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
from portable import PortableController
from app_updates import require_idle

class ScreenTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c=self.c=PortableController(config=tmp.name,demo=True)
        c.action('startup')
        c.action('external_startup')
        c.action('lcd',{'mode':'liquid'})
        self.original=c.lcd_saved_path.read_bytes()
        c.run=Mock(wraps=c.run)
        timer=patch('portable.threading.Timer')
        self.timer=timer.start();self.addCleanup(timer.stop)
        self.addCleanup(c.finish_lcd_test)
        self.args={'level':0,'device':c.selected['nzxt-kraken'],'confirmed':True}

    def set_level(self,n):
        self.c.action('lcd',{'mode':'brightness','value':n})
        self.args['revision']=self.c.lcd_test_status()['revision']

    def commands(self):
        return [call.args[0] for call in self.c.run.call_args_list if call.args[0][0]=='set']

    def test_explicit_consent_and_known_level_required(self):
        c=self.c
        with self.assertRaises(ValueError):c.start_lcd_test(self.args)
        self.assertEqual(self.commands(),[])
        self.set_level(0)
        for change in ({'confirmed':1},{'level':False},{'level':50},{'device':'other'},{'unknown':True}):
            with self.assertRaises(ValueError):c.start_lcd_test({**self.args,**change})
        self.assertEqual(len(self.commands()),1)

    def test_return_to_zero_and_restart_interlock(self):
        c=self.c
        self.set_level(0)
        self.assertTrue(c.start_lcd_test(self.args)['active'])
        with self.assertRaisesRegex(ValueError,'screen test'):require_idle(SimpleNamespace(controller=c))
        with self.assertRaises(ValueError):c.start_lcd_test(self.args)
        seconds,finish=self.timer.call_args.args
        self.assertEqual(seconds,3)
        self.assertTrue(finish(*self.timer.call_args.kwargs['args'])['ok'])
        c.finish_lcd_test()
        self.assertEqual(self.commands(),[['set','lcd','screen','brightness',n] for n in ['0','60','0']])
        self.assertEqual(c.lcd_saved_path.read_bytes(),self.original)

    def test_new_manual_choice_supersedes_restore_and_old_timer(self):
        self.set_level(0);c=self.c;c.start_lcd_test(self.args)
        token=c._lcd_test[0]
        self.set_level(77)
        self.assertFalse(c.finish_lcd_test()['ok'])
        self.assertEqual(self.commands()[-1][-1],'77')
        c.start_lcd_test({**self.args,'level':77})
        self.assertTrue(c.finish_lcd_test(token)['active'])
        self.assertEqual(self.commands()[-1][-1],'25')
        self.assertTrue(c.finish_lcd_test()['ok'])

    def test_change_to_same_brightness_during_countdown(self):
        self.set_level(0);initial=dict(self.args)
        self.set_level(0)
        with self.assertRaises(ValueError):self.c.start_lcd_test(initial)

    def test_usb_reconnect_prevents_late_restore(self):
        self.set_level(0);c=self.c;c.start_lcd_test(self.args)
        c.lcd_reconnect_id+=1
        self.assertFalse(c.finish_lcd_test()['ok'])
        self.assertIsNone(c.lcd_test_status()['level'])
        self.assertEqual(len(self.commands()),2)

    def test_restore_failure_is_not_positive_readback(self):
        self.set_level(0);c=self.c;c.start_lcd_test(self.args)
        with patch.object(c,'_profile_lcd_command',return_value=('failed','')):
            result=c.finish_lcd_test()
        self.assertFalse(result['ok'])
        self.assertIsNone(c.lcd_test_status()['level'])
        self.assertIn('manually',result['message'])
