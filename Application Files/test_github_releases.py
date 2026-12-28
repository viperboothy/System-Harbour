"""Offline regression checks for the public update client."""
import hashlib
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

import github_releases as releases


ZIP = b'PK-test-fixture'


def release(version='1.9.0-beta.38', draft=False):
    return {'tag_name': 'v' + version, 'draft': draft, 'prerelease': '-' in version,
            'body': 'Release notes', 'assets': [{
                'name': f'System_Harbour_SteamOS_v{version}.zip',
                'state': 'uploaded', 'size': len(ZIP),
                'digest': 'sha256:' + hashlib.sha256(ZIP).hexdigest(),
                'browser_download_url': 'https://untrusted.invalid/wrong.zip'}]}


def check(rows, current='1.9.0-beta.37'):
    with patch.object(releases, '_read', return_value=json.dumps(rows).encode()) as read:
        result = releases.check_release(current)
        read.assert_called_once_with(releases._RELEASES, releases._METADATA_LIMIT)
        return result


class GitHubReleasesTests(unittest.TestCase):
    def test_numeric_precedence_and_invalid_versions(self):
        ordered = ['1.9.0-beta.9', '1.9.0-beta.10', '1.9.0-rc.1', '1.9.0', '1.9.1-beta.1', '1.10.0']
        for index, version in enumerate(ordered):
            for other, current in enumerate(ordered):
                self.assertEqual(releases.is_newer(version, current), index > other)
        for value in (None, 'v1.2.3', '2.0.0-beta.01', '2.0.0/../', '2.0.0\n'):
            self.assertFalse(releases.is_newer(value, '1.0.0'))
            self.assertFalse(releases.is_newer('1.0.0', value))

    def test_newest_published_release_unsigned_notes_are_bounded(self):
        newest = release('1.9.0-beta.100')
        newest['body'] = 'x' * 6000
        offer = check([release('2.0.0', draft=True), newest, release('1.9.0-beta.99')])
        self.assertTrue(offer['available'])
        self.assertEqual(offer['version'], '1.9.0-beta.100')
        self.assertEqual(offer['tag'], 'v1.9.0-beta.100')
        self.assertEqual(len(offer['notes']), 4000)
        self.assertNotIn('url', offer)
        self.assertFalse(check([release(), release('1.9.0-beta.9')], '1.9.0-beta.38')['available'])
        self.assertFalse(check([release('1.9.0-beta.99')], '1.9.0')['available'])

    def test_unusable_artifact_does_not_offer_a_different_build(self):
        for update in ({'name': 'other.zip'}, {'state': 'new'}, {'size': True},
                       {'size': 0}, {'size': releases.MAX_ZIP_BYTES + 1},
                       {'digest': None}, {'digest': 'sha256:abc'}):
            row = release('1.9.0-beta.39')
            row['assets'][0].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                check([row, release()])
        row = release()
        row['assets'] *= 2
        with self.assertRaises(ValueError):
            check([row])

    def test_download_bound_to_repository_version_length_and_digest(self):
        offer = check([release()])
        with patch.object(releases, '_read', return_value=ZIP) as read:
            self.assertEqual(releases.download_release(offer), ZIP)
            read.assert_called_once_with(
                'https://github.com/viperboothy/System-Harbour/releases/download/'
                'v1.9.0-beta.38/System_Harbour_SteamOS_v1.9.0-beta.38.zip', len(ZIP))
        for corrupted in (ZIP[1:], ZIP[:-1] + b'!', ZIP + b'!'):
            with patch.object(releases, '_read', return_value=corrupted), self.assertRaises(ValueError):
                releases.download_release(offer)
        with patch.object(releases, '_read') as read:
            for field in ({'tag': 'v9.0.0'}, {'tag': '../'}, {'size': -1}, {'available': False}):
                with self.assertRaises(ValueError):
                    releases.download_release({**offer, **field})
            read.assert_not_called()

    def test_only_https_asset_redirects(self):
        handler = releases._ReleaseRedirect()
        origin = Request('https://github.com/example')
        asset = 'https://release-assets.githubusercontent.com/path'
        self.assertEqual(handler.redirect_request(origin, None, 302, '', {}, asset).full_url, asset)
        for url in ('http://release-assets.githubusercontent.com/path',
                    'https://release-assets.githubusercontent.com.other.invalid/',
                    'https://user@release-assets.githubusercontent.com/', 'file:///tmp/file'):
            with self.assertRaises(ValueError):
                handler.redirect_request(origin, None, 302, '', {}, url)
        with self.assertRaises(ValueError):
            handler.redirect_request(Request(releases._RELEASES), None, 302, '', {}, asset)

    def test_response_limits_and_connection_errors(self):
        with patch.object(releases, 'build_opener') as opener:
            get = opener.return_value.open
            for payload in (b'abc', b'abcd'):
                stream = io.BytesIO(payload)
                stream.status = 200
                get.return_value = stream
                if len(payload) == 3:
                    self.assertEqual(releases._read(releases._RELEASES, 3), payload)
                else:
                    with self.assertRaises(ValueError):
                        releases._read(releases._RELEASES, 3)
                self.assertTrue(stream.closed)
            for error in (TimeoutError('sensitive'), OSError('sensitive'),
                          HTTPError('sensitive', 429, 'sensitive', {}, None)):
                get.side_effect = error
                with self.assertRaises(ValueError) as failure:
                    releases.check_release('1.0.0')
                self.assertNotIn('sensitive', str(failure.exception))
        for data in (b'not JSON', b'{}', b'[null]'):
            with patch.object(releases, '_read', return_value=data), self.assertRaises(ValueError):
                releases.check_release('1.0.0')
