"""Offline check of the SteamOS archive, installer and established update contract."""
import argparse
import hashlib
import io
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Application Files'))
import maintenance
import update_package as package
import github_releases

RUNTIME = frozenset(maintenance.FILES + maintenance.EXTRAS)
VERSION_FILES = ('cooler_adapters.py', 'reliability.py', 'interface.html')
SOURCES = ('Application Files', 'Install System Harbour.desktop', 'Run System Harbour.desktop')


def verify(payload, tag=None, *, legacy_preflight=False):
    """Require the complete public ZIP, even inputs that the updater ignores."""
    if type(payload) is not bytes or not 0 < len(payload) <= github_releases.MAX_ZIP_BYTES:
        raise ValueError('Unexpected ZIP size.')
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        entries = archive.infolist()
        if len(entries) > package.MAX_ENTRIES or any(m.file_size > package.MAX_FILE for m in entries):
            raise ValueError('Oversized package member or too many files.')
        members = {m.filename for m in entries if not m.is_dir()}
        if len(RUNTIME) != 39 or members != {package.PREFIX + name for name in RUNTIME} | package.IGNORED:
            raise ValueError('Package layout changed. Review installer, updater and rollback compatibility.')
        # The updater leaves launchers and sample media in the ZIP. They are
        # nevertheless required inputs for the complete archive inventory.
        if any(not entry.is_dir() and not entry.file_size for entry in entries):
            raise ValueError('Empty package file. Check the complete archive.')
        version = package._check_version({n: archive.read(package.PREFIX + n) for n in VERSION_FILES})
        if not github_releases._version_key(version) or (tag is not None and tag != 'v' + version):
            raise ValueError('Invalid public version or release tag mismatch.')
        with tempfile.TemporaryDirectory() as tmp:
            package.unpack_verified(payload, version, hashlib.sha256(payload).hexdigest(), Path(tmp))
        for name in members:
            if name.endswith('.sh'):
                subprocess.run(['bash', '-n'], input=archive.read(name), check=True)
        script = archive.read(package.PREFIX + 'install.sh').decode()
        preflight=('python3 - "$src" desktop_preferences.py ',3,-1) if legacy_preflight else (
            'python3 -IB - "$src" desktop_preferences.py ',4,-1)
        for command, start, stop in [preflight, ('install -m 644 ', 3, -1)]:
            matches=[line for line in script.splitlines() if line.startswith(command)]
            if len(matches)!=1:
                raise ValueError('Expected exactly one installer preflight and file copy list.')
            line=matches[0]
            if command.startswith('install ') and not legacy_preflight and shlex.split(line)[-1]!='$stage/':
                raise ValueError('Manual installation must verify a staged copy before replacing files.')
            files = [name.removeprefix('$src/') for name in shlex.split(line)[start:stop]]
            if len(files) != len(RUNTIME) or set(files) != RUNTIME:
                raise ValueError('Installer and runtime file lists differ.')
        for action in ('Install', 'Run'):
            launch = archive.read(f'{action} System Harbour.desktop').decode()
            if action.lower() + '-click.sh' not in launch or '%k' not in launch:
                raise ValueError('Invalid desktop launcher.')
        return version


def verify_release(payload, tag, signature=None, *, compare_checkout=False):
    """A public tag requires publisher authentication before ZIP processing from 2.x."""
    if not isinstance(tag, str) or not tag.startswith('v') or not github_releases._version_key(tag[1:]):
        raise ValueError('Use a public version tag, including the initial v.')
    if github_releases.requires_publisher(tag[1:]) or signature is not None:
        github_releases.verify_publisher(payload, tag[1:], signature)
    version = verify(payload, tag)
    if compare_checkout:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                path = ROOT / entry.filename
                if not maintenance.regular(path) or path.read_bytes() != archive.read(entry):
                    raise ValueError('Release contents differ from the reviewed checkout.')
    return version


def read_limited(path, limit):
    if not maintenance.regular(path) or not 0 < path.stat().st_size <= limit:
        raise ValueError('Expected a regular local release file within the size limit.')
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError('Release file size changed.')
    return data


def working_archive(as_version=None):
    """Read tracked non-test working files only. No commit, index changes or on-disk ZIP."""
    tracked = subprocess.check_output(['git', 'ls-files', '-z', '--', *SOURCES], cwd=ROOT)
    attrs = subprocess.check_output(['git', 'check-attr', '--stdin', '-z', 'export-ignore'],
                                    input=tracked, cwd=ROOT).decode().split('\0')
    names = [attrs[i] for i in range(0, len(attrs)-1, 3) if attrs[i+2] != 'set']
    original = package._check_version({n: (ROOT / package.PREFIX / n).read_bytes() for n in VERSION_FILES})
    if as_version and not github_releases._version_key(as_version):
        raise ValueError('Invalid fixture version.')
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            path = ROOT / name
            if not maintenance.regular(path):
                raise ValueError('Expected a tracked regular file.')
            data = path.read_bytes()
            if as_version and name in {package.PREFIX + n for n in VERSION_FILES}:
                data = data.replace(original.encode(), as_version.encode())
            # Stable timestamps keep repeated illustrative fixtures comparable.
            archive.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
    payload = target.getvalue()
    verify(payload, 'v' + (as_version or original))
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', nargs='?', type=Path, help='Local ZIP. Omit only for a checkout inventory.')
    parser.add_argument('--expect-version', help='Require this version in the checkout inventory, without a leading v')
    parser.add_argument('--tag')
    parser.add_argument('--signature', type=Path, help='Detached SSH signature, required for a 2.x public tag')
    parser.add_argument('--compare-checkout', action='store_true', help='Compare every file with this trusted checkout')
    args = parser.parse_args(argv)
    if args.archive is None and (args.tag is not None or args.signature or args.compare_checkout):
        parser.error('Supply the release ZIP for a tag, signature or checkout comparison.')
    if args.archive is not None and args.expect_version is not None:
        parser.error('--expect-version is for checkout inventory only. Use --tag with a ZIP.')
    if args.tag == '' or ((args.signature or args.compare_checkout) and not args.tag):
        parser.error('Supply a public --tag with a signature or checkout comparison.')
    try:
        data = read_limited(args.archive, github_releases.MAX_ZIP_BYTES) if args.archive else working_archive()
        if args.tag:
            signature = read_limited(args.signature, github_releases.MAX_SIGNATURE_BYTES) if args.signature else None
            version = verify_release(data, args.tag, signature, compare_checkout=args.compare_checkout)
        else:
            version = verify(data)
            if args.expect_version is not None and version != args.expect_version:
                raise ValueError('Checkout version differs from the expected version.')
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    if args.archive is None:
        print('Checkout inventory only. No release archive supplied. Publisher not verified.')
    else:
        print('Publisher signature verified.' if args.signature else 'Structure only. Publisher not verified.')
        if args.compare_checkout:print('Supplied ZIP contents match the checkout.')
    print('Checked 39 managed files, three version locations, shell syntax, install lists and launchers for',
          version, hashlib.sha256(data).hexdigest())


if __name__ == '__main__':
    main()
