"""Public System Harbour SteamOS releases. No credentials, automatic downloads or installs."""
import hashlib
import http.client
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_REPO = 'viperboothy/System-Harbour'
_RELEASES = f'https://api.github.com/repos/{_REPO}/releases?per_page=100'
_METADATA_LIMIT = 2 * 1024 * 1024
MAX_ZIP_BYTES = 12 * 1024 * 1024
MAX_SIGNATURE_BYTES = 8192
# A trusted installation must already contain the approved public verification
# key and its inclusive version range. Never import trust from an offer or ZIP.
# Entries are (first_public_version, last_public_version, 'ssh-ed25519 BASE64').
TRUSTED_PUBLISHERS = (('2.0.0-beta.2', '2.0.0-beta.2', 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIM7OoM/4703IWYB7l4A+EMI6XWhLBUee9nulAfJZ9aVA'),)
PUBLISHER = 'publisher@system-harbour'
NAMESPACE = 'release@system-harbour'
VERIFIER = '/usr/bin/ssh-keygen'
_NUMBER = r'(0|[1-9][0-9]{0,8})'
_VERSION = re.compile(rf'{_NUMBER}\.{_NUMBER}\.{_NUMBER}(?:-(beta|rc)\.([1-9][0-9]{{0,8}}))?')


def _version_key(value):
    match = _VERSION.fullmatch(value) if isinstance(value, str) else None
    if not match:
        return None
    major, minor, patch, channel, serial = match.groups()
    return (int(major), int(minor), int(patch),
            {'beta': 0, 'rc': 1, None: 2}[channel], int(serial or 0))


def is_newer(version: str, current: str) -> bool:
    candidate, installed = _version_key(version), _version_key(current)
    return bool(candidate and installed and candidate > installed)


def requires_publisher(version):
    parsed = _version_key(version)
    if not parsed:
        raise ValueError('Invalid public release version.')
    return parsed[0] >= 2


def _publishers(version):
    target = _version_key(version)
    if not target:
        raise ValueError('Invalid public release version.')
    keys = []
    if not isinstance(TRUSTED_PUBLISHERS,tuple):
        raise ValueError('Invalid local publisher policy. Obtain a trusted installation.')
    for entry in TRUSTED_PUBLISHERS:
        if not isinstance(entry,tuple) or len(entry)!=3:
            raise ValueError('Invalid local publisher policy. Obtain a trusted installation.')
        first,last,key=entry
        start, stop = _version_key(first), _version_key(last)
        if (not start or not stop or start > stop or not isinstance(key, str)
                or not re.fullmatch(r'ssh-ed25519 [a-zA-Z0-9+/]{68}', key)):
            raise ValueError('Invalid local publisher policy. Obtain a trusted installation.')
        if start <= target <= stop:
            keys.append(key)
    if not keys:
        raise ValueError('No trusted publisher for this version. Use a separately verified manual upgrade.')
    return keys


def verify_publisher(payload, version, signature):
    """Use the installed OpenSSH verifier on the exact ZIP bytes, before extraction."""
    keys = _publishers(version)
    if (type(payload) is not bytes or not _valid_size(len(payload))
            or type(signature) is not bytes or not 0 < len(signature) <= MAX_SIGNATURE_BYTES
            or not re.fullmatch(rb'-----BEGIN SSH SIGNATURE-----\r?\n[A-Za-z0-9+/=\r\n]+'
                                rb'\r?\n-----END SSH SIGNATURE-----\r?\n?', signature)):
        raise ValueError('Missing or malformed release signature or package.')
    try:
        with tempfile.TemporaryDirectory(prefix='harbour-verify-') as directory:
            allowed = Path(directory) / 'allowed_signers'
            detached = Path(directory) / 'release.sig'
            allowed.write_text(''.join(f'{PUBLISHER} namespaces="{NAMESPACE}" {key}\n' for key in keys),
                               encoding='ascii')
            detached.write_bytes(signature)
            command = [VERIFIER, '-Y', 'verify', '-f', str(allowed), '-I', PUBLISHER,
                       '-n', NAMESPACE, '-s', str(detached)]
            result = subprocess.run(command, input=payload, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=15,
                                    env={'LC_ALL': 'C', 'PATH': '/usr/bin:/bin'})
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError('Publisher verification unavailable. Check OpenSSH and retry. No files installed.') from None
    if result.returncode != 0:
        raise ValueError('Publisher signature did not verify. No files were installed.')


class _ReleaseRedirect(HTTPRedirectHandler):
    """GitHub release downloads use short-lived HTTPS asset URLs."""
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        if (urlsplit(req.full_url).netloc == 'api.github.com' or
                parsed.scheme != 'https' or parsed.netloc not in
                ('release-assets.githubusercontent.com', 'objects.githubusercontent.com')):
            raise ValueError('Unexpected GitHub redirect. Update cancelled.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read(url, limit):
    request = Request(url, headers={'User-Agent': 'System-Harbour-updater',
                                   'Accept-Encoding': 'identity'})
    deadline = time.monotonic() + 45
    try:
        with build_opener(_ReleaseRedirect()).open(request, timeout=12) as response:
            if response.status != 200:
                raise ValueError('Unexpected GitHub response. Try again later.')
            data = bytearray()
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError
                chunk = response.read1(min(65536, limit + 1 - len(data)))
                if not chunk:
                    return bytes(data)
                data.extend(chunk)
                if len(data) > limit:
                    raise ValueError('GitHub response exceeded the expected size.')
    except HTTPError as exc:
        exc.close()
        if exc.code in (403, 429):
            raise ValueError('GitHub has limited access. Try again later.') from None
        raise ValueError(f'GitHub could not provide the update (HTTP {exc.code}).') from None
    except (OSError, http.client.HTTPException):
        raise ValueError('Could not reach GitHub. Check your connection and try again.') from None


def _filename(tag):
    # A digest-only older updater must not automatically select a 2.x ZIP.
    suffix = '.signed.zip' if requires_publisher(tag[1:]) else '.zip'
    return f'System_Harbour_SteamOS_{tag}{suffix}'


def _valid_size(size):
    return type(size) is int and 0 < size <= MAX_ZIP_BYTES


def _asset(assets, name, limit):
    matches = [a for a in assets if isinstance(a, dict) and a.get('name') == name]
    if len(matches) != 1 or matches[0].get('state') != 'uploaded':
        return None
    digest, size = matches[0].get('digest'), matches[0].get('size')
    if (type(size) is not int or not 0 < size <= limit or not isinstance(digest, str)
            or not re.fullmatch(r'sha256:[a-f0-9]{64}', digest)):
        raise ValueError('Cannot verify the size or SHA-256 checksum of the release assets.')
    return dict(size=size, sha256=digest[7:])


def _unique_fields(items):
    obj=dict(items)
    if len(obj)!=len(items):
        raise ValueError('Ambiguous release metadata.')
    return obj


def check_release(current: str, channel: str = 'beta') -> dict:
    """The beta channel includes stable builds. Stable excludes pre-release tags and flags."""
    if channel not in ('stable', 'beta'):
        raise ValueError('Select the stable or beta update channel.')
    if not _version_key(current):
        raise ValueError('Unrecognised installed version. Check the installation.')
    try:
        entries = json.loads(_read(_RELEASES, _METADATA_LIMIT),object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        raise ValueError('GitHub returned unreadable release information.') from None
    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise ValueError('Unexpected release information from GitHub.')
    newer = []
    for entry in entries:
        tag = entry.get('tag_name')
        if channel == 'stable' and (entry.get('prerelease') is not False or
                                    not isinstance(tag, str) or '-' in tag):
            continue
        if (entry.get('draft') is False and isinstance(tag, str) and
                tag.startswith('v') and is_newer(tag[1:], current)):
            newer.append(entry)
    if not newer:
        qualifier = 'stable ' if channel == 'stable' else ''
        return dict(available=False, version='', tag='', notes='', sha256='', size=0,
                    message=f'No newer {qualifier}System Harbour release is available on GitHub.')

    latest = max(newer, key=lambda row: _version_key(row['tag_name'][1:]))
    tag = latest['tag_name']
    if sum(row['tag_name']==tag for row in newer)!=1:
        raise ValueError('Ambiguous release information. Check again later.')
    assets = latest.get('assets') if isinstance(latest.get('assets'), list) else []
    signed = requires_publisher(tag[1:])
    name = _filename(tag)
    extra = {}
    if signed:
        def blocked(message):
            return dict(available=False, blocked=True, version=tag[1:], tag=tag, notes='',
                        size=0, sha256='', message=f'{tag} update blocked. {message}')
        if any(isinstance(a, dict) and a.get('name') == f'System_Harbour_SteamOS_{tag}.zip' for a in assets):
            return blocked('Unexpected legacy package. Use a separately verified manual upgrade.')
        signature = _asset(assets, name + '.sig', MAX_SIGNATURE_BYTES)
        if not signature:
            return blocked('Publisher signature missing or incomplete. Check again later.')
        try:
            _publishers(tag[1:])
        except ValueError as error:
            return blocked(str(error))
        extra = dict(publisher_required=True, signature=signature)
    package = _asset(assets, name, MAX_ZIP_BYTES)
    if not package:
        raise ValueError(f'The SteamOS package for {tag} is not ready. Check again later.')
    body = latest.get('body')
    notes = body.strip()[:4000] if isinstance(body, str) else ''
    return dict(available=True, version=tag[1:], tag=tag, notes=notes, **package, **extra,
                message=f'System Harbour {tag} is available.')


def download_release(offer: dict) -> bytes:
    """Download a server-held offer. No URL or filename is supplied by the caller."""
    if not isinstance(offer, dict) or offer.get('available') is not True:
        raise ValueError('Check for an update first.')
    version, tag = offer.get('version'), offer.get('tag')
    digest, size = offer.get('sha256'), offer.get('size')
    if (not _version_key(version) or tag != 'v' + version or not _valid_size(size)
            or not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)):
        raise ValueError('Invalid release information. Check for an update again.')
    url = f'https://github.com/{_REPO}/releases/download/{tag}/{_filename(tag)}'
    signed = requires_publisher(version)
    if signed:
        _publishers(version)
        meta = offer.get('signature')
        if (not isinstance(meta, dict) or type(meta.get('size')) is not int
                or not 0 < meta['size'] <= MAX_SIGNATURE_BYTES or not isinstance(meta.get('sha256'), str)
                or not re.fullmatch(r'[a-f0-9]{64}', meta['sha256'])):
            raise ValueError('Invalid publisher signature information. Check again.')
        signature = _read(url + '.sig', meta['size'])
        if len(signature) != meta['size'] or hashlib.sha256(signature).hexdigest() != meta['sha256']:
            raise ValueError('Release signature failed the size or SHA-256 check.')
    data = _read(url, size)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Download failed the size or SHA-256 check. No files were installed.')
    if signed:
        verify_publisher(data, version, signature)
    return data
