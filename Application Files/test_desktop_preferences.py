import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from desktop_preferences import DesktopPreferences, DEFAULTS, single_instance
from driver_setup import prepare, managed_status, request_setup

class DesktopTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.launcher=self.root/'my launcher';self.launcher.touch();self.launcher.chmod(0o700)
        self.entry=self.root/'autostart'/'controller.desktop'
        self.d=DesktopPreferences(self.root,False,self.launcher,self.entry)
    def test_login_toggle(self):
        self.assertEqual(self.d.state(),DEFAULTS)
        data={'login':True,'tray':True,'start_hidden':True};self.assertEqual(self.d.save(data),data)
        self.assertIn(' --login',self.entry.read_text());self.assertIn('my launcher"',self.entry.read_text())
        self.assertEqual(DesktopPreferences(self.root,False,self.launcher,self.entry).state(),data)
        self.assertEqual(self.d.save(DEFAULTS),DEFAULTS);self.assertFalse(self.entry.exists())
    def test_foreign_entry(self):
        self.entry.parent.mkdir();self.entry.write_text('other app');self.assertRaises(ValueError,self.d.save,DEFAULTS);self.assertEqual(self.entry.read_text(),'other app')
    def test_demo_does_not_touch_autostart(self):
        d=DesktopPreferences(self.root,True,self.launcher,self.entry);d.save({'login':True,'tray':False,'start_hidden':True});self.assertFalse(d.state()['start_hidden']);self.assertFalse(self.entry.exists())
    def test_lock(self):
        first=single_instance(self.root);self.addCleanup(first.close);self.assertIsNone(single_instance(self.root));self.assertTrue((self.root/'desktop-activate').is_file())

class DriverTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.conf=self.root/'option.conf';self.mask=self.root/'mask';self.mask.write_text('0xfff7bfff');self.release=self.root/'os-release';self.release.write_text('ID=steamos\n');self.cmd=self.root/'cmdline';self.cmd.write_text('quiet')
    def runner(self,args,**kwargs): return SimpleNamespace(returncode=0,stdout='/lib/modules/amdgpu.ko.zst\n' if 'modinfo' in args[0] else '')
    def call(self,op,runner=None):return prepare(op,self.conf,self.mask,self.release,self.cmd,runner or self.runner)
    def test_enable_restore(self):
        self.assertTrue(self.call('enable')['ok']);self.assertTrue(managed_status(self.conf));self.assertIn('0xfff7ffff',self.conf.read_text());self.assertEqual(self.mask.read_text(),'0xfff7bfff');self.assertTrue(self.call('enable')['ok']);self.assertTrue(self.call('restore')['ok']);self.assertFalse(self.conf.exists())
    def test_conflicts(self):
        self.cmd.write_text('quiet amdgpu.ppfeaturemask=0x12');self.assertRaises(ValueError,self.call,'enable');self.assertFalse(self.conf.exists());self.cmd.write_text('quiet');self.assertRaises(ValueError,self.call,'enable',lambda args,**kw: SimpleNamespace(returncode=0,stdout='options amdgpu ppfeaturemask=0x1' if 'modprobe' in args[0] else '/x.ko'));self.assertFalse(self.conf.exists())
    def test_foreign_and_other_os(self):
        self.conf.write_text('foreign');self.assertRaises(ValueError,self.call,'restore');self.conf.unlink();self.release.write_text('ID=arch');self.assertRaises(ValueError,self.call,'enable');self.assertFalse(self.conf.exists())
    def test_no_demo_or_unapproved(self):
        self.assertRaises(ValueError,request_setup,{'operation':'enable','confirmed':True},True);self.assertRaises(ValueError,request_setup,{'operation':'enable'},False)
