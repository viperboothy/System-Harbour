"""Offline fixtures for the in-app SteamOS release validator."""
import hashlib
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

import maintenance
import update_package as package

VERSION = '2.0.0-beta.100'  # A newer, synthetic replacement for the shipping beta.
PREFIX = 'Application Files/'


def release_files():
    rows = {PREFIX + name: b'raise RuntimeError("downloaded code must never run")'
            for name in maintenance.FILES + maintenance.EXTRAS}
    for name in ('cooler_adapters.py', 'reliability.py'):
        rows[PREFIX + name] = f'VERSION = "{VERSION}"'.encode()
    rows[PREFIX + 'interface.html'] = (
        f'<div class="eyebrow">LINUX HARDWARE MANAGEMENT · V{VERSION}</div>').encode()
    return rows


def archive(rows, extras=()):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as file:
        file.writestr(PREFIX, '')
        for name, content in [*rows.items(), *extras]:
            file.writestr(name, content)
    return stream.getvalue()


class PackageTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.output = Path(scratch.name)
        self.files = release_files()

    def unpack(self, data):
        package.unpack_verified(data, VERSION, hashlib.sha256(data).hexdigest(), self.output)

    def reject(self, data):
        with self.assertRaises(ValueError):
            self.unpack(data)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_stages_only_the_installed_application_without_executing_code(self):
        extras = [(path, 'Ignore me') for path in package.IGNORED]
        extras.append((PREFIX + 'samples/', ''))
        self.unpack(archive(self.files, extras))
        self.assertEqual({PREFIX + f.name: f.read_bytes() for f in self.output.iterdir()}, self.files)

    def test_digest_is_mandatory_and_rechecked(self):
        data = archive(self.files)
        for digest in (None, '0' * 64, 'wrong', hashlib.sha256(data + b'!').hexdigest()):
            with self.assertRaises(ValueError):
                package.unpack_verified(data, VERSION, digest, self.output)
        self.assertEqual(list(self.output.iterdir()), [])
        self.reject(data[:20])

    def test_unknown_modules_traversal_absolute_and_duplicate_entries(self):
        for path in ('../outside', '/tmp/outside', PREFIX + 'extra.py',
                     PREFIX + '../controller.py', PREFIX + 'folder/other.bin',
                     PREFIX + r'..\bad', 'Application Files//controller.py'):
            with self.subTest(path=path):
                self.reject(archive(self.files, [(path, 'unexpected')]))
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            self.reject(archive(self.files, [(PREFIX + 'controller.py', 'duplicate')]))

    def test_missing_empty_or_invalid_sources(self):
        for value in (None, b'', b'def broken(:', b'return 1'):
            rows = dict(self.files)
            key = PREFIX + 'controller.py'
            if value is None:
                rows.pop(key)
            else:
                rows[key] = value
            self.reject(archive(rows))

    def test_mismatched_version_in_any_component(self):
        for name in ('cooler_adapters.py', 'reliability.py', 'interface.html'):
            rows = dict(self.files)
            rows[PREFIX + name] = rows[PREFIX + name].replace(VERSION.encode(), b'0.0.1')
            self.reject(archive(rows))

    def test_symlink_device_and_encrypted_entries(self):
        for kind in (stat.S_IFLNK, stat.S_IFCHR, stat.S_IFIFO, stat.S_IFDIR):
            entry = zipfile.ZipInfo('Install System Harbour.desktop')
            entry.external_attr = (kind | 0o777) << 16
            self.reject(archive(self.files, [(entry, b'target')]))
        data = bytearray(archive(self.files))
        data[data.index(b'PK\x01\x02') + 8] |= 1
        self.reject(bytes(data))

    def test_size_and_file_count_bounds(self):
        data = archive(self.files)
        for bound in ('MAX_DOWNLOAD', 'MAX_CONTENT', 'MAX_FILE', 'MAX_ENTRIES'):
            with self.subTest(bound=bound), patch.object(package, bound, 10):
                self.reject(data)

    def test_staging_directory_must_be_new_and_empty(self):
        data = archive(self.files)
        link = self.output / 'link'
        real = self.output / 'empty'
        real.mkdir()
        link.symlink_to(real)
        for folder in (self.output, link):
            with self.assertRaises(ValueError):
                package.unpack_verified(data, VERSION, hashlib.sha256(data).hexdigest(), folder)
        self.assertEqual(list(real.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
