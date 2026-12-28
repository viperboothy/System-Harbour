"""Public System Harbour SteamOS releases. No credentials, automatic downloads or installs."""
import hashlib
import http.client
import json
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_REPO = 'viperboothy/System-Harbour'
_RELEASES = f'https://api.github.com/repos/{_REPO}/releases?per_page=100'
_METADATA_LIMIT = 2 * 1024 * 1024
MAX_ZIP_BYTES = 12 * 1024 * 1024
_NUMBER = r'(0|[1-9][0-9]{0,8})'
_VERSION = re.compile(rf'{_NUMBER}\.{_NUMBER}\.{_NUMBER}(?:-(beta|rc)\.{_NUMBER})?')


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
    return f'System_Harbour_SteamOS_{tag}.zip'


def _valid_size(size):
    return type(size) is int and 0 < size <= MAX_ZIP_BYTES


def check_release(current: str, channel: str = 'beta') -> dict:
    """The beta channel includes stable builds. Stable excludes pre-release tags and flags."""
    if channel not in ('stable', 'beta'):
        raise ValueError('Select the stable or beta update channel.')
    if not _version_key(current):
        raise ValueError('Unrecognised installed version. Check the installation.')
    try:
        entries = json.loads(_read(_RELEASES, _METADATA_LIMIT))
    except (json.JSONDecodeError, UnicodeError, RecursionError):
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
    assets = latest.get('assets')
    matches = [a for a in assets if isinstance(a, dict) and a.get('name') == _filename(tag)] if isinstance(assets, list) else []
    if len(matches) != 1 or matches[0].get('state') != 'uploaded':
        raise ValueError(f'The SteamOS package for {tag} is not ready. Check again later.')
    asset = matches[0]
    digest, size = asset.get('digest'), asset.get('size')
    if not _valid_size(size) or not isinstance(digest, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', digest):
        raise ValueError(f'Cannot verify the size or SHA-256 checksum for {tag}.')
    body = latest.get('body')
    notes = body.strip()[:4000] if isinstance(body, str) else ''
    return dict(available=True, version=tag[1:], tag=tag, notes=notes,
                sha256=digest[7:], size=size, message=f'System Harbour {tag} is available.')


def download_release(offer: dict) -> bytes:
    """Download a server-held offer. No URL or filename is supplied by the caller."""
    if not isinstance(offer, dict) or offer.get('available') is not True:
        raise ValueError('Check for an update first.')
    version, tag = offer.get('version'), offer.get('tag')
    digest, size = offer.get('sha256'), offer.get('size')
    if (not _version_key(version) or tag != 'v' + version or not _valid_size(size)
            or not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)):
        raise ValueError('Invalid release information. Check for an update again.')
    data = _read(f'https://github.com/{_REPO}/releases/download/{tag}/{_filename(tag)}', size)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Download failed the size or SHA-256 check. No files were installed.')
    return data
