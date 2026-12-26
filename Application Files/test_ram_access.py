"""RAM access regression tests. All paths are temporary and every command is mocked."""
import os
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ram_access as ram


DIMM = """Handle 0x0010, DMI type 17, 92 bytes
Memory Device
    Size: 16 GB
    Locator: DIMM_A2
    Manufacturer: V-Color
    Part Number: TMXSAL1660830KWK
    Type: DDR5
"""
DMI = DIMM + DIMM.replace('DIMM_A2', 'DIMM_B2')
READ = ['/usr/bin/dmidecode', '--type', '17']
RELOAD = ['/usr/bin/udevadm', 'control', '--reload-rules']


class RamAccessTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rule = self.root/'rules.d'/ram.RULE_PATH.name
        self.rule.parent.mkdir()
        self.patch(ram, 'RULE_PATH', self.rule)
        self.patch(ram, 'DEV', self.root/'dev')
        self.patch(ram, 'SYSFS', self.root/'sys')
        ram.DEV.mkdir()
        ram.SYSFS.mkdir()
        self.adapter = self.add_adapter(12, 'SMBus PIIX4 adapter port 0 at 0b00')
        self.node = ram.DEV/self.adapter.name
        self.trigger = ['/usr/bin/udevadm', 'trigger', '--action=change', '--settle', str(self.adapter)]
        self.rows = ram.parse_ram(DMI)
        self.run = self.patch(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, DMI, ''))
        self.access = self.patch(os, 'access', return_value=False)
        self.uid = self.patch(os, 'geteuid', return_value=0)

        # Simulate the protected directories and one character device, never mknod or chown.
        self.rule_uid = 0
        self.dir_mode = stat.S_IFDIR | 0o755
        self.device = SimpleNamespace(st_mode=stat.S_IFCHR, st_rdev=os.makedev(89, 12))
        real_lstat = Path.lstat

        def lstat(path):
            if path in self.rule.parents:
                return SimpleNamespace(st_uid=0, st_mode=self.dir_mode)
            if path == self.node and self.device:
                return self.device
            info = real_lstat(path)
            if path == self.rule:
                return SimpleNamespace(st_uid=self.rule_uid, st_mode=info.st_mode,
                                       st_size=info.st_size, st_nlink=info.st_nlink)
            return info

        self.patch(Path, 'lstat', lstat)

    def patch(self, *args, **kwargs):
        value = patch.object(*args, **kwargs)
        self.addCleanup(value.stop)
        return value.start()

    def add_adapter(self, index, name):
        entry = ram.SYSFS/f'i2c-{index}'
        entry.mkdir()
        parent = self.root/f'pci-{index}'
        (parent/entry.name).mkdir(parents=True)
        (entry/'device').symlink_to(parent/entry.name)
        (entry/'name').write_text(name+'\n')
        (entry/'dev').write_text(f'89:{index}\n')
        for key, value in ram.PCI.items():
            (parent/key).write_text(value+'\n')
        return entry

    def commands(self):
        return [item.args[0] for item in self.run.call_args_list]

    def test_exact_persistent_rule(self):
        self.assertEqual(self.rule.name, '70-system-harbour-ram.rules')
        self.assertEqual([line for line in ram.RULE.decode().splitlines() if not line.startswith('#')], [
            'SUBSYSTEM=="i2c-dev", KERNEL=="i2c-[0-9]*", '
            'ATTR{name}=="SMBus PIIX4 adapter port 0 at 0b00", '
            'ATTRS{vendor}=="0x1022", ATTRS{device}=="0x790b", '
            'ATTRS{subsystem_vendor}=="0x1043", ATTRS{subsystem_device}=="0x8877", TAG+="uaccess"'])

    def test_only_matching_populated_dimms_qualify(self):
        self.assertEqual(len(self.rows), 2)
        self.assertTrue(ram.supported_kit(ram.parse_ram(DMI + DIMM.replace('16 GB', 'No Module Installed'))))
        self.assertFalse(ram.supported_kit([]))
        for key in ('Type', 'Manufacturer', 'Part Number'):
            self.assertFalse(ram.supported_kit([self.rows[0], dict(self.rows[1], **{key: 'Unknown'})]))

    def test_status_is_read_only_and_checks_only_the_matched_bus(self):
        self.add_adapter(0, 'AMDGPU DM i2c hw bus 0')
        self.add_adapter(1, 'SMBus PIIX4 adapter port 2 at 0b00')
        self.assertIsNone(ram.status([]))
        self.assertFalse(ram.status(self.rows)['accessible'])
        self.access.assert_called_once_with(self.node, os.R_OK | os.W_OK)
        self.access.return_value = True
        self.assertTrue(ram.status(self.rows)['accessible'])
        self.run.assert_not_called()
        self.assertFalse(self.rule.exists())

    def test_reject_ambiguous_match_and_each_incorrect_pci_identifier(self):
        for key, value in ram.PCI.items():
            path = self.root/'pci-12'/key
            path.write_text('0xffff')
            self.assertIsNone(ram.find_adapter(), key)
            path.write_text(value)
        self.add_adapter(3, ram.ADAPTER)
        self.assertIsNone(ram.find_adapter())
        with self.assertRaises(ValueError):
            ram.request('install', self.rows)
        self.run.assert_not_called()

    def test_device_number_and_type_must_agree_with_sysfs(self):
        (self.adapter/'dev').write_text('89:13')
        self.assertIsNone(ram.find_adapter())
        (self.adapter/'dev').write_text('89:12')
        for number in ((88, 12), (89, 11)):
            self.device.st_rdev = os.makedev(*number)
            self.assertIsNone(ram.find_adapter())
        self.device = None
        self.assertIsNone(ram.find_adapter())
        self.node.touch()
        self.assertIsNone(ram.find_adapter())
        self.node.unlink()
        self.node.symlink_to(self.adapter/'dev')
        self.assertIsNone(ram.find_adapter())

    def test_reject_unapproved_operation_or_untrusted_directory(self):
        with self.assertRaises(ValueError):
            ram._change('other')
        self.uid.return_value = 1000
        with self.assertRaises(ValueError):
            ram._change('install')
        self.uid.return_value = 0
        for self.dir_mode in (stat.S_IFDIR | 0o777, stat.S_IFLNK | 0o755):
            with self.assertRaises(ValueError):
                ram._change('install')
        self.run.assert_not_called()
        self.assertFalse(self.rule.exists())

    def test_recheck_live_kit_and_adapter_before_any_rule_write(self):
        for output in ('', DIMM + DIMM.replace('DDR5', 'DDR4')):
            self.run.return_value.stdout = output
            with self.assertRaises(ValueError):
                ram._change('install')
        self.run.return_value.stdout = DMI
        (self.adapter/'name').write_text('DisplayPort')
        with self.assertRaises(ValueError):
            ram._change('install')
        self.assertFalse(self.rule.exists())
        self.assertEqual(self.commands(), [READ]*3)

    def test_no_overwrite_or_removal_of_a_foreign_rule(self):
        content = ram.RULE.replace(b'0x790b', b'0xabcd')
        self.rule.write_bytes(content)
        for operation in ('install', 'remove'):
            with self.assertRaises(ValueError):
                ram.request(operation, self.rows)
            with self.assertRaises(ValueError):
                ram._change(operation)
        with self.assertRaises(FileExistsError):
            ram._write_rule()
        self.assertEqual(self.rule.read_bytes(), content)
        self.assertEqual(list(self.rule.parent.iterdir()), [self.rule])
        self.run.assert_not_called()

    def test_unsafe_permissions_owner_and_links_refused_even_for_matching_bytes(self):
        self.rule.write_bytes(ram.RULE)
        self.rule.chmod(0o664)
        self.assertEqual(ram.rule_state(), 'conflict')
        self.rule.chmod(0o644)
        self.rule_uid = 1000
        self.assertEqual(ram.rule_state(), 'conflict')
        self.rule_uid = 0
        other = self.root/'other'
        os.link(self.rule, other)
        self.assertEqual(ram.rule_state(), 'conflict')
        self.rule.unlink()
        self.rule.symlink_to(other)
        self.assertEqual(ram.rule_state(), 'conflict')
        with self.assertRaises(ValueError):
            ram._change('remove')
        self.assertTrue(self.rule.is_symlink())
        self.assertEqual(other.read_bytes(), ram.RULE)

    def test_install_refresh_and_remove_after_hardware_change(self):
        self.add_adapter(2, 'DDC')
        ram._change('install')
        self.assertEqual(self.rule.read_bytes(), ram.RULE)
        self.assertEqual(stat.S_IMODE(self.rule.stat().st_mode), 0o644)
        inode = self.rule.stat().st_ino
        ram._change('install')
        self.assertEqual(self.rule.stat().st_ino, inode)
        self.assertEqual(ram.status([])['rule'], 'installed')
        (self.adapter/'name').unlink()
        ram._change('remove')
        self.assertEqual(ram.rule_state(), 'absent')
        self.assertEqual(self.commands(), [READ, RELOAD, self.trigger]*2 + [RELOAD])
        for call in self.run.call_args_list:
            self.assertEqual(call.kwargs['env'], {'PATH': '/usr/bin', 'LC_ALL': 'C'})
            self.assertNotIn('shell', call.kwargs)

    def test_failed_activation_rolls_back_only_a_new_rule(self):
        ok = subprocess.CompletedProcess([], 0, DMI, '')
        failed = subprocess.CompletedProcess([], 1, '', 'activation failed')
        self.run.side_effect = [ok, ok, failed, ok]
        with self.assertRaises(ValueError):
            ram._change('install')
        self.assertEqual(self.commands(), [READ, RELOAD, self.trigger, RELOAD])
        self.assertEqual(ram.rule_state(), 'absent')
        ram._write_rule()
        self.run.side_effect = [ok, ok, subprocess.TimeoutExpired(self.trigger, 15)]
        with self.assertRaises(subprocess.TimeoutExpired):
            ram._change('install')
        self.assertEqual(ram.rule_state(), 'installed')

    def test_no_prompt_for_unknown_operations_or_missing_rule_removal(self):
        for operation in ('remove', 'unsupported'):
            with self.assertRaises(ValueError):
                ram.request(operation, self.rows)
        self.run.assert_not_called()

    def test_graphical_approval_cancellation_timeout_and_command_scope(self):
        self.run.return_value = subprocess.CompletedProcess([], 126, '', '')
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            ram.request('install', self.rows)
        self.assertEqual(self.commands(), [['/usr/bin/pkexec', '--disable-internal-agent', '/usr/bin/python3', '-I', '-S', '-c',
                                            Path(ram.__file__).read_text(), 'install']])
        self.assertNotIn('shell', self.run.call_args.kwargs)
        self.run.side_effect = subprocess.TimeoutExpired('pkexec', 180)
        with self.assertRaisesRegex(ValueError, 'timed out'):
            ram.request('install', self.rows)
        self.assertFalse(self.rule.exists())

    def test_successful_prompt_is_insufficient_without_verified_access_or_removal(self):
        ram._write_rule()
        with self.assertRaisesRegex(ValueError, 'still unavailable'):
            ram.request('install', self.rows)
        self.access.return_value = True
        self.assertIn('confirmed', ram.request('install', self.rows))
        with self.assertRaisesRegex(ValueError, 'confirm removal'):
            ram.request('remove', [])

        def remove(*args, **kwargs):
            self.rule.unlink()
            return subprocess.CompletedProcess([], 0, '', '')

        self.run.side_effect = remove
        self.assertIn('Restart', ram.request('remove', []))
        self.assertEqual(self.commands()[-1][-1], 'remove')
