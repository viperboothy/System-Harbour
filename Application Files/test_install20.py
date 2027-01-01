"""Disposable manual ZIP installation and recovery, without native launch."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

import maintenance


class OptionalTerminalSetup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='setup fixture ')
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.env={'HOME':tmp.name,'PATH':os.defpath,'LANG':'C.UTF-8'}
        self.rc=self.home/'.bashrc'
        self.tool=self.home/'liquidctl'
        self.tool.touch(mode=0o700)
        self.script=Path(__file__).with_name('setup.sh')

    def aliases(self,answer='y',ok=True):
        result=subprocess.run(['bash',str(self.script),'aliases',str(self.tool),'RGB controller','Kraken'],
                              env=self.env,input=answer+'\n',text=True,capture_output=True,timeout=5)
        self.assertEqual(result.returncode==0,ok,result.stderr)
        self.assertFalse(list(self.home.glob('.bashrc.nzxt-pending-*')))

    def test_alias_install_preserves_original_and_repeat_is_idempotent(self):
        before=b'# keep user content \xff\xfe'
        self.rc.write_bytes(before)
        self.rc.chmod(0o640)
        self.aliases('n')
        self.assertEqual(self.rc.read_bytes(),before)
        self.assertFalse(list(self.home.glob('.bashrc.nzxt-backup-*')))
        self.aliases()
        updated=self.rc.read_bytes()
        self.assertTrue(updated.startswith(before+b'\n# NZXT Controller aliases\n'))
        self.assertEqual(self.rc.stat().st_mode&0o777,0o640)
        self.aliases()
        self.assertEqual(self.rc.read_bytes(),updated)
        backup,=self.home.glob('.bashrc.nzxt-backup-*')
        self.assertEqual(backup.stat().st_mode&0o777,0o600)
        self.assertEqual(backup.read_bytes(),before)

    def test_alias_install_refuses_redirects_and_read_only_files(self):
        dotfiles=self.home/'managed'
        dotfiles.write_bytes(b'# managed externally')
        self.rc.symlink_to(dotfiles)
        self.aliases(ok=False)
        self.assertTrue(self.rc.is_symlink())
        self.assertEqual(dotfiles.read_bytes(),b'# managed externally')
        self.rc.unlink()
        self.rc.touch(mode=0o400)
        self.aliases(ok=False)
        self.assertFalse(list(self.home.glob('.bashrc.nzxt-backup-*')))
        self.rc.unlink()
        self.aliases()
        self.assertEqual(self.rc.stat().st_mode&0o777,0o600)

    def test_denied_rule_check_stops_before_install(self):
        # Exercise only the destination decision. No network, privilege tool or real rule path.
        gate=self.script.read_text().split('  rule=/etc/udev/rules.d/71-liquidctl.rules\n')[1].split('  sudo install')[0]
        self.assertNotIn('/etc/',gate)
        script='set -eu\nrule="$HOME/fixture"\nsudo(){ echo "check $*"; return "$REPLY"; }\n'+gate+'echo allowed\n'
        for code in ('1','2','127','0'):
            result=subprocess.run(['/bin/bash','-c',script],env=dict(self.env,REPLY=code,PATH=''),
                                  text=True,capture_output=True,timeout=3)
            self.assertIn('check test ! -e',result.stdout)
            self.assertEqual('allowed' in result.stdout,code=='0')
            self.assertEqual(result.returncode==0,code=='0')
        (self.home/'fixture').symlink_to(self.home/'missing')
        result=subprocess.run(['/bin/bash','-c',script],env=dict(self.env,REPLY='0',PATH=''),
                              text=True,capture_output=True,timeout=3)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(result.stdout)


class ManualInstallation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='manual 2.0 test ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(HOME=temp.name, PATH=os.defpath, LANG='C.UTF-8')
        self.dest = self.home / '.local/share/nzxt-rgb-controller'
        self.cfg = self.home / '.config/nzxt-rgb-controller'
        self.marker = self.dest / maintenance.INTERRUPTED
        self.source = self.home / 'extracted'
        self.source.mkdir()
        for name in maintenance.FILES + maintenance.EXTRAS + ('install.sh',):
            shutil.copyfile(Path(__file__).with_name(name), self.source / name)

    def install(self, ok=True, cli=None):
        command = ['bash', str(self.source / 'install.sh')]
        if cli is not None:command.append(str(cli))
        result = subprocess.run(command, cwd=self.home,
                                env=self.env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stderr

    def test_mixed_version_refused_before_modifying_home(self):
        path = self.source / 'reliability.py'
        path.write_text(path.read_text() + '\nVERSION="broken"\n')
        self.assertIn('version', self.install(False))
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.cfg.exists())

    def test_manual_upgrade_preserves_custom_driver_and_replaces_only_when_selected(self):
        launcher=self.home/'.local/bin/nzxt-rgb-controller'
        first=self.home/"driver ' fixture $(touch unwanted)"
        second=self.home/'new driver'
        for f in (first,second):
            f.write_text('#!/bin/sh\ntouch unwanted\n')
            f.chmod(0o700)
        self.install(cli=first)
        for expected in (first,first,second):
            if expected==second:self.install(cli=second)
            else:self.install()
            args=shlex.split(launcher.read_text().splitlines()[-1])
            self.assertEqual(args,['exec','python3',str(self.dest/'controller.py'),'--cli',str(expected),'$@'])
            self.assertEqual(launcher.stat().st_mode & 0o777,0o755)
            subprocess.run(['bash','-n',str(launcher)],check=True)
        self.assertFalse((self.home/'unwanted').exists())

    def test_beta44_percent_q_driver_path_is_parsed_without_running_old_launcher(self):
        launcher=self.home/'.local/bin/nzxt-rgb-controller'
        launcher.parent.mkdir(parents=True)
        driver=self.home/'custom path to nzxt-rgb'
        text=subprocess.check_output(['bash','-c',r'''printf 'exec python3 %q --cli %q "$@"' "$1" "$2"''',
                                      '_',str(self.dest/'controller.py'),str(driver)],text=True)
        launcher.write_text('#!/bin/bash\ntouch unwanted\n'+text+'\n')
        self.install()
        self.assertEqual(shlex.split(launcher.read_text().splitlines()[-1])[-2],str(driver))
        self.assertNotIn('unwanted',launcher.read_text())
        self.assertFalse((self.home/'unwanted').exists())

    def test_unreadable_driver_choice_fails_before_install(self):
        launcher=self.home/'.local/bin/nzxt-rgb-controller'
        launcher.parent.mkdir(parents=True)
        previous='exec python3 controller.py --cli "unknown\n'
        launcher.write_text(previous)
        self.assertIn('previous driver',self.install(False))
        self.assertEqual(launcher.read_text(),previous)
        self.assertFalse(self.marker.exists())
        self.assertFalse((self.dest/'controller.py').exists())

    def test_occupied_shortcuts_and_redirected_parents_are_preserved(self):
        main=self.home/'.local/bin/nzxt-rgb-controller'
        tool=main.with_name('system-harbour-maintenance')
        entry=self.home/'.local/share/applications/nzxt-rgb-controller.desktop'
        for item in (main,tool,entry):
            with self.subTest(item=item.name):
                item.parent.mkdir(parents=True,exist_ok=True)
                item.write_bytes(b'personal shortcut')
                self.install(False)
                self.assertEqual(item.read_bytes(),b'personal shortcut')
                self.assertFalse((self.dest/'controller.py').exists())
                self.assertFalse(self.marker.exists())
                item.unlink()
        entry.mkdir()
        self.install(False)
        self.assertFalse(self.marker.exists())
        self.assertFalse((self.dest/'controller.py').exists())
        entry.rmdir()
        for parent in (entry.parent,main.parent):
            with self.subTest(parent=parent.name):
                parent.rmdir()
                other=self.home/('original-'+parent.name)
                other.mkdir()
                parent.symlink_to(other,target_is_directory=True)
                self.install(False)
                self.assertEqual(list(other.iterdir()),[])
                self.assertFalse(self.marker.exists())
                parent.unlink()

    def test_interrupted_reinstall_preserves_recovery_and_private_settings(self):
        self.install()
        profile = self.cfg / 'game-profiles.json'
        profile.write_text('fixture')
        profile.chmod(0o600)
        before = (self.dest / 'README.md').read_bytes()
        (self.source / 'README.md').write_text('replacement')
        # Fail during the last atomic write, after the launcher preflight.
        module=self.source/'desktop_preferences.py'
        original=module.read_text()
        module.write_text(original+"""
_write=atomic_text
def atomic_text(path,*args,**kwargs):
    if path.suffix=='.desktop':raise OSError('storage full')
    _write(path,*args,**kwargs)
""")
        self.install(False)
        snapshot = self.cfg / 'app-rollbacks' / self.marker.read_text().strip()
        self.assertEqual((snapshot / 'README.md').read_bytes(), before)
        self.assertEqual((self.dest / 'README.md').read_text(), 'replacement')
        maintenance.recover_update(self.dest, self.cfg)
        self.assertFalse(self.marker.exists())
        self.assertEqual((self.dest / 'README.md').read_bytes(), before)
        self.install(False)
        self.assertTrue(self.marker.exists())
        module.write_text(original)
        self.install()
        self.assertFalse(self.marker.exists())
        self.assertEqual(profile.read_text(), 'fixture')
        self.assertEqual(profile.stat().st_mode & 0o777, 0o600)

    def test_short_and_corrupt_staging_copies_keep_unguarded_older_installation_intact(self):
        self.install()
        (self.dest/'controller.py').write_bytes(b'pass  # older entry point')
        (self.dest/'README.md').write_bytes(b'old notes')
        before={p.name:p.read_bytes() for p in self.dest.iterdir() if p.is_file()}
        tools=self.home/'tools'
        tools.mkdir()
        self.env['PATH']=str(tools)+os.pathsep+os.defpath
        for exitcode in (1,0):
            script=tools/'install'
            script.write_text('#!/bin/bash\nset -eu\n/usr/bin/install "$@"\n'
                              'target="${!#}"\nprintf partial > "$target/README.md"\nexit '+str(exitcode)+'\n')
            script.chmod(0o700)
            self.install(False)
            self.assertFalse(self.marker.exists())
            self.assertFalse(list(self.dest.glob('.install-*')))
            self.assertEqual({p.name:p.read_bytes() for p in self.dest.iterdir() if p.is_file()},before)
        self.env['PATH']=os.defpath
        self.install()
        self.assertIn(maintenance.INTERRUPTED,(self.dest/'controller.py').read_text())
        self.assertFalse(self.marker.exists())

    def test_redirected_marker_refused(self):
        self.dest.mkdir(parents=True)
        self.marker.symlink_to(self.home / 'unrelated')
        self.install(False)
        self.assertTrue(self.marker.is_symlink())
        self.assertFalse((self.dest / 'controller.py').exists())
