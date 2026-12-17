import os
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from external_rgb import ExternalRGB
from managed_rgb import ManagedRGB
from portable import PortableController

ROOT=Path(__file__).parent

class EasySetupTests(unittest.TestCase):
    def test_auto_close_opt_in(self):
        e=ExternalRGB(); e.manager=Mock(spec=ManagedRGB)
        e.manager.running.return_value=False; e.manager.listening.return_value=False
        e.manager.other_running.return_value=False; e.manager.gui=None
        e.manager.binary.return_value='/usr/bin/openrgb'
        with patch('external_rgb.ensure_bridge',return_value='Verified'),patch.object(e,'action',return_value=[{'ok':True,'output':'scan'}]):
            self.assertTrue(e.repair_all(True)[0]['ok']); e.manager.stop_all.assert_not_called()
            self.assertTrue(e.repair_all(True,True)[0]['ok']); e.manager.stop_all.assert_called_once()
    def test_stop_all_approval(self):
        e=ExternalRGB(); e.manager=Mock(spec=ManagedRGB)
        self.assertFalse(e.action('external_stop_all',{})[0]['ok']); e.manager.stop_all.assert_not_called()
        self.assertTrue(e.action('external_stop_all',{'approved':True})[0]['ok']); e.manager.stop_all.assert_called_once()
    def test_process_match(self):
        for name in ['openrgb','OpenRGB.AppImage','OpenRGB_1.1_x86_64_8e16de2.AppImage']:
            self.assertTrue(ManagedRGB.is_openrgb_executable('/tmp/'+name))
        for name in ['openrgb-python','openrgb_setup.sh','not-openrgb','openrgb-other']:
            self.assertFalse(ManagedRGB.is_openrgb_executable('/tmp/'+name))
    @unittest.skipUnless(hasattr(os,'pidfd_open') and hasattr(signal,'pidfd_send_signal') and shutil.which('sleep'),'Linux pidfd required')
    def test_only_matching_executable_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/'openrgb'; b=Path(tmp)/'other'; shutil.copy2(shutil.which('sleep'),a); shutil.copy2(shutil.which('sleep'),b)
            x=subprocess.Popen([str(a),'30']); y=subprocess.Popen([str(b),'30'])
            try:
                m=ManagedRGB(tmp); entries=[Path('/proc')/str(p.pid) for p in (x,y)]
                with patch('managed_rgb.Path.glob',return_value=entries),patch.object(m,'listening',return_value=False),patch.object(m,'other_running',return_value=False):
                    self.assertIn('Closed 1',m.close_other())
                self.assertEqual(x.wait(timeout=3),-signal.SIGTERM); self.assertIsNone(y.poll())
            finally:
                for p in (x,y):
                    if p.poll() is None: p.terminate()
                    p.wait(timeout=3)
    def test_duplicate_scan_reports_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True); c.demo=False
            listing='Device #0: NZXT 2023 RGB Controller\nDevice #1: NZXT 2023 RGB Controller'
            with patch('portable.find_liquidctl',return_value='/mock/liquidctl'),patch.object(c,'execute',return_value={'ok':True,'command':'list','output':listing}):
                self.assertFalse(c.action('scan')['ok']); self.assertIsNone(c.selected['nzxt-rgb'])
    def test_demo_close_has_no_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            with patch.object(c.external.manager,'stop_all') as close:
                self.assertTrue(c.action('external_stop_all',{'approved':True})['ok']); close.assert_not_called()
    def test_click_launchers_with_spaced_paths(self):
        with tempfile.TemporaryDirectory(prefix='nzxt click test ') as tmp:
            base=Path(tmp); source=base/'Extracted application'; shutil.copytree(ROOT,source/'Application Files',ignore=shutil.ignore_patterns('__pycache__','*.desktop'));
            launcher_root=ROOT if (ROOT/'Install System Harbour.desktop').exists() else ROOT.parent
            for desktop in launcher_root.glob('*.desktop'): shutil.copy2(desktop,source/desktop.name)
            home=base/'Home folder'; home.mkdir(); env={**os.environ,'HOME':str(home),'XDG_DATA_HOME':str(home/'.local/share'),'DISPLAY':'','WAYLAND_DISPLAY':''}
            def run_desktop(name,uri=False):
                desktop=source/(name+'.desktop'); line=next(l[5:] for l in desktop.read_text().splitlines() if l.startswith('Exec='))
                args=[(desktop.as_uri() if uri else str(desktop)) if a=='%k' else a for a in shlex.split(line)]
                return subprocess.run(args,env=env,cwd=base,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=20)
            p=run_desktop('Install System Harbour',uri=True); self.assertEqual(p.returncode,0,p.stderr)
            installed=home/'.local/share/nzxt-rgb-controller'; self.assertTrue((installed/'controller.py').is_file())
            saved=installed/'profile-example.json'; saved.write_text('keep')
            p=run_desktop('Install System Harbour'); self.assertEqual(p.returncode,0,p.stderr); self.assertEqual(saved.read_text(),'keep')
            launcher=home/'.local/bin/nzxt-rgb-controller'; launcher.write_text('#!/bin/sh\necho launch-ok\n'); launcher.chmod(0o755)
            p=run_desktop('Run System Harbour'); self.assertEqual(p.returncode,0,p.stderr); self.assertIn('launch-ok',p.stdout)
