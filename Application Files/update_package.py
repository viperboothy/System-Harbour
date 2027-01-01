"""Validate a SteamOS release ZIP and stage only the installed application files."""
import ast
import hashlib
import hmac
import io
import json
from pathlib import Path
import re
import stat
import zipfile
import zlib

import maintenance

MAX_DOWNLOAD = 12 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_CONTENT = 32 * 1024 * 1024
MAX_ENTRIES = 128
PREFIX = 'Application Files/'
# The release workflow includes these files, but install.sh leaves them in the ZIP.
IGNORED = {
    'Install System Harbour.desktop', 'Run System Harbour.desktop',
    PREFIX + 'install-click.sh', PREFIX + 'run-click.sh', PREFIX + 'install.sh',
    PREFIX + 'samples/lcd-test.gif', PREFIX + 'samples/lcd-two-frame-test.gif',
    PREFIX + 'samples/lcd-test.png',
}


def _check_version(files, version=None):
    for name in ('cooler_adapters.py', 'reliability.py'):
        tree = ast.parse(files[name].decode('utf-8'), filename=name)
        values = [node.value.value for node in tree.body
                  if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                  and any(isinstance(t, ast.Name) and t.id == 'VERSION' for t in node.targets)]
        if version is None and len(values) == 1 and type(values[0]) is str:
            version = values[0]
        if not version or values != [version]:
            raise ValueError('The package version does not match the GitHub release.')
    header = re.findall(r'<div class="eyebrow">LINUX HARDWARE MANAGEMENT · V([^<]+)</div>',
                        files['interface.html'].decode('utf-8'))
    if header != [version]:
        raise ValueError('The interface version does not match the GitHub release.')
    return version


def read_snapshot(config, name, *, compile_sources=False):
    """Read the exact files to be restored once. Pin their identities from selection to restart."""
    root = config / 'app-rollbacks'
    if root.is_symlink() or not isinstance(name, str) or not maintenance.SNAPSHOT_NAME.fullmatch(name):
        raise ValueError('Choose a listed application snapshot.')
    path = root / name
    manifest = maintenance.read_manifest(path)
    # Read older metadata for the chooser, but never stage a partial installation.
    if compile_sources and set(manifest) != set(maintenance.FILES + maintenance.EXTRAS):
        raise ValueError('The snapshot uses another installer layout.')
    total, files = 0, {}
    for filename, digest in manifest.items():
        src = path / filename
        if not maintenance.regular(src):
            raise ValueError('Missing snapshot file.')
        size = src.stat().st_size
        total += size
        if not 0 < size <= MAX_FILE or total > MAX_CONTENT:
            raise ValueError('Invalid file size in the snapshot.')
        data = src.read_bytes()
        if len(data) != size or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest):
            raise ValueError('Snapshot integrity check failed.')
        if compile_sources and filename.endswith('.py'):
            compile(data.decode('utf-8'), filename, 'exec', dont_inherit=True)
        files[filename] = data
    identifier = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return _check_version(files), identifier, files


def _read_release(archive, version):
    # The installed version owns this list. Never trust a manifest from the ZIP
    # to authorise writing additional paths or silently omit a new dependency.
    required = {PREFIX + name: name for name in maintenance.FILES + maintenance.EXTRAS}
    allowed = set(required) | IGNORED | {PREFIX, PREFIX + 'samples/'}
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES:
        raise ValueError('Too many entries in the update archive.')
    seen = set()
    total = 0
    files = {}
    for entry in entries:
        path = entry.filename
        if path != entry.orig_filename or path in seen or path not in allowed:
            raise ValueError('Unexpected or duplicate package entry. Use the manual installer.')
        seen.add(path)
        kind = stat.S_IFMT(entry.external_attr >> 16)
        if (kind not in (0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG)
                or entry.external_attr & 0x400 or entry.flag_bits & (1 | 0x40)
                or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise ValueError('Unsafe or unsupported update archive entry.')
        total += entry.file_size
        if (entry.file_size > MAX_FILE or total > MAX_CONTENT
                or (entry.is_dir() and entry.file_size) or (path in required and not entry.file_size)):
            raise ValueError('Invalid file size in the update archive.')
        # Reading each member to EOF also checks the local header and CRC.
        data = archive.read(entry)
        if len(data) != entry.file_size:
            raise ValueError('Incomplete update archive entry.')
        if path in required:
            name = required[path]
            if name.endswith('.py'):
                compile(data.decode('utf-8'), name, 'exec', dont_inherit=True)
            files[name] = data
    if not required.keys() <= seen:
        raise ValueError('Missing application files. Use the manual installer.')
    _check_version(files, version)
    return files


def unpack_verified(payload: bytes, version: str, sha256: str, directory: Path) -> dict:
    """Stage the checked release and return the hashes of the approved bytes."""
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_DOWNLOAD:
        raise ValueError('Invalid update download size.')
    if (not isinstance(sha256, str) or not re.fullmatch('[0-9a-f]{64}', sha256)
            or not hmac.compare_digest(hashlib.sha256(payload).hexdigest(), sha256)):
        raise ValueError('The downloaded ZIP does not match the GitHub SHA-256 digest.')
    if not isinstance(version, str) or not version:
        raise ValueError('Missing update version.')
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            files = _read_release(archive, version)
    except (zipfile.BadZipFile, NotImplementedError, SyntaxError, UnicodeError,
            RecursionError, zlib.error, EOFError, OverflowError) as exc:
        raise ValueError('The update archive is damaged or incompatible.') from exc

    if directory.is_symlink() or not directory.is_dir() or any(directory.iterdir()):
        raise ValueError('The update requires an empty staging folder.')
    for name, data in files.items():
        # Names are local maintenance constants. Never extract to a ZIP-supplied path.
        with (directory / name).open('xb') as output:
            output.write(data)
    return {name: hashlib.sha256(data).hexdigest() for name,data in files.items()}
