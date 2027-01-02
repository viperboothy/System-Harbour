"""Offline release trust tests. Inert placeholders only. Nothing is signed here."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import app_updates
import github_releases as g
from test_github_releases import ZIP, check, release
from test_update_package import archive, release_files, VERSION as FIXTURE_VERSION


VERSION = '2.0.0-beta.3'  # Newer than the bundled beta. The installed policy excludes this fixture.
TAG = 'v' + VERSION
NAME = 'System_Harbour_SteamOS_' + TAG + '.signed.zip'
# Intentionally invalid data. Only the mocked verifier accepts this pair.
DUMMY = 'ssh-ed25519 ' + 'A'*68
POLICY = ((VERSION, '2.0.0', DUMMY),)
SIGNATURE = b'-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----\n'


def signed_row(payload=ZIP):
    row = release(VERSION)
    row['assets'][0].update(name=NAME, size=len(payload), digest='sha256:'+hashlib.sha256(payload).hexdigest())
    row['assets'].append(dict(name=NAME+'.sig', state='uploaded', size=len(SIGNATURE),
                              digest='sha256:'+hashlib.sha256(SIGNATURE).hexdigest(),
                              browser_download_url='https://untrusted.invalid/release'))
    return row


class PublisherPolicy(unittest.TestCase):
    def test_public_beta_key_is_limited_to_the_reviewed_release(self):
        import base64
        keys = g._publishers('2.0.0-beta.2')
        self.assertEqual(len(keys), 1)
        raw = base64.b64decode(keys[0].split()[1], validate=True)
        fingerprint = base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip('=')
        self.assertEqual(fingerprint, 'tlfgJgF4xYWWYEkA7uC1HOTen4h+f9yT3pB9jP2Y/Ts')
        for other in ('1.9.0-beta.44', '2.0.0-beta.1', '2.0.0-beta.3', '2.0.0-beta.10', '2.0.0-rc.1', '2.0.0'):
            with self.subTest(other=other), self.assertRaisesRegex(ValueError, 'No trusted publisher'):
                g._publishers(other)


    def test_public_versions_do_not_allow_previews_or_zero_serials(self):
        for suffix in ('-alpha.1', '-rc.0', '-beta.0', '-beta.021', '-rc.1234567890', '-dev', '+1'):
            bad='2.0.0'+suffix
            self.assertFalse(g.is_newer(bad,'1.9.0'))
            self.assertFalse(check([release(bad)])['available'])
            with self.assertRaises(ValueError):g.requires_publisher(bad)
        self.assertFalse(g.requires_publisher('1.9.0-rc.2'))
        self.assertTrue(g.requires_publisher('2.0.0-beta.1'))
        self.assertTrue(g.requires_publisher('3.0.0'))

    def test_discovery_never_bootstraps_trust_from_network_or_falls_back(self):
        current=signed_row()
        current.update(public_key=DUMMY, trusted=True, signed=True)
        for newest in [current, release(VERSION)]:
            with patch.object(g,'TRUSTED_PUBLISHERS',()):
                result=check([release(),newest])
                self.assertTrue(result['blocked'])
                self.assertFalse(result['available'])
                self.assertEqual(result['version'],VERSION)
                self.assertEqual(result['sha256'],'')
        with patch.object(g,'TRUSTED_PUBLISHERS',POLICY):
            offer=check([current])
        with (patch.object(g,'TRUSTED_PUBLISHERS',()),patch.object(g,'_read') as network,
              self.assertRaisesRegex(ValueError,'trusted publisher')):
            g.download_release(offer)
        network.assert_not_called()

    def test_rotation_windows_and_policy_validation(self):
        replacement='ssh-ed25519 '+'B'*68
        with patch.object(g,'TRUSTED_PUBLISHERS',POLICY+(('2.0.0-rc.1','2.0.1',replacement),)):
            self.assertEqual(g._publishers('2.0.0-beta.10'),[DUMMY])
            self.assertEqual(g._publishers('2.0.0'),[DUMMY,replacement])
            self.assertEqual(g._publishers('2.0.1'),[replacement])
            for v in ('1.9.0','2.1.0','2.0.0-alpha.7','9.0.0'):
                with self.assertRaises(ValueError):g._publishers(v)
        for policy in [('invalid','2.0.0',DUMMY),('2.0.1','2.0.0',DUMMY),(VERSION,'2.0.0',DUMMY+'\n* '+DUMMY)]:
            with patch.object(g,'TRUSTED_PUBLISHERS',(policy,)), self.assertRaises(ValueError):
                g._publishers(VERSION)

    def test_incomplete_local_policy_and_ambiguous_release_data_stop_the_offer(self):
        for policy in (None,{},(None,),(('2.0.0',),),POLICY+(False,)):
            with self.subTest(policy=policy),patch.object(g,'TRUSTED_PUBLISHERS',policy):
                result=check([signed_row()])
                self.assertTrue(result['blocked'])
                self.assertIn('Invalid local publisher policy',result['message'])
        with patch.object(g,'_read',return_value=b'[{"draft":true,"draft":false}]'),self.assertRaises(ValueError):
            g.check_release('1.9.0')
        with self.assertRaisesRegex(ValueError,'Ambiguous'):
            check([signed_row(),signed_row()])

    @patch.object(g,'TRUSTED_PUBLISHERS',POLICY)
    def test_missing_duplicate_incomplete_or_unbounded_assets(self):
        for which in ('missing','new','duplicate','legacy'):
            row=signed_row()
            if which=='missing':row['assets'].pop()
            if which=='new':row['assets'][1]['state']='new'
            if which=='duplicate':row['assets'].append(row['assets'][1])
            if which=='legacy':row['assets'].extend(release(VERSION)['assets'])
            self.assertTrue(check([row,release()])['blocked'])
        for bad in (dict(size=False),dict(size=0),dict(size=g.MAX_SIGNATURE_BYTES+1),dict(digest='sha256:broken')):
            row=signed_row()
            row['assets'][1].update(bad)
            with self.assertRaisesRegex(ValueError,'size or SHA-256'):check([row])

    @patch.object(g,'TRUSTED_PUBLISHERS',POLICY)
    def test_exact_bytes_private_files_identity_namespace_and_fixed_urls(self):
        offer=check([signed_row()])
        self.assertTrue(offer['publisher_required'])
        paths=[]
        def inspect(argv,**options):
            self.assertEqual(argv[:3],['/usr/bin/ssh-keygen','-Y','verify'])
            self.assertEqual(argv[5:9],['-I',g.PUBLISHER,'-n',g.NAMESPACE])
            allowed,sig=Path(argv[4]),Path(argv[10])
            self.assertEqual(allowed.parent,sig.parent)
            self.assertEqual(sig.parent.stat().st_mode & 0o077,0)
            self.assertEqual(allowed.read_text(),f'{g.PUBLISHER} namespaces="{g.NAMESPACE}" {DUMMY}\n')
            self.assertEqual(sig.read_bytes(),SIGNATURE)
            self.assertEqual(options['input'],ZIP)
            self.assertFalse(options.get('shell'))
            self.assertLessEqual(options['timeout'],15)
            self.assertNotIn('SSH_AUTH_SOCK',options['env'])
            paths.extend((allowed,sig))
            return SimpleNamespace(returncode=0)
        with (patch.object(g,'_read',side_effect=[SIGNATURE,ZIP]) as read,
              patch.object(g.subprocess,'run',side_effect=inspect) as verifier):
            self.assertEqual(g.download_release(offer),ZIP)
            verifier.assert_called_once()
            url='https://github.com/'+g._REPO+'/releases/download/'+TAG+'/'+NAME
            self.assertEqual([c.args for c in read.call_args_list],
                             [(url+'.sig',len(SIGNATURE)),(url,len(ZIP))])
        for p in paths:self.assertFalse(p.parent.exists())

    @patch.object(g,'TRUSTED_PUBLISHERS',POLICY)
    def test_bad_download_or_metadata_cannot_skip_verification(self):
        offer=check([signed_row()])
        for bad in (None,{},dict(size=True,sha256='a'*64),dict(size=g.MAX_SIGNATURE_BYTES+1,sha256='a'*64)):
            with patch.object(g,'_read') as network,self.assertRaises(ValueError):
                g.download_release({**offer,'publisher_required':False,'signature':bad})
            network.assert_not_called()
        for values in ([b''],[SIGNATURE[1:]+b'!'],[SIGNATURE,b'?'],[SIGNATURE,ZIP[1:]+b'!']):
            with (patch.object(g,'_read',side_effect=values), patch.object(g,'verify_publisher') as verify,
                  self.assertRaisesRegex(ValueError,'SHA-256')):
                g.download_release(offer)
            verify.assert_not_called()
        for bad in (b'',None,b'X'+SIGNATURE,SIGNATURE+b'other',SIGNATURE*200):
            with patch.object(g.subprocess,'run') as verifier,self.assertRaises(ValueError):
                g.verify_publisher(ZIP,VERSION,bad)
            verifier.assert_not_called()

    @patch.object(g,'TRUSTED_PUBLISHERS',POLICY)
    def test_no_staging_after_failure_or_unavailable_verifier(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            server=SimpleNamespace(controller=SimpleNamespace(demo=False,config=root))
            manager=app_updates.Updates()
            manager.offer=offer=check([signed_row()])
            request=dict(operation='download',version=VERSION,sha256=offer['sha256'])
            for error in (OSError('private path'),subprocess.TimeoutExpired('verify',15),None):
                manager.payload=b'previous'
                with (patch.object(app_updates,'installed_paths',return_value=(root,root)),
                      patch.object(g,'_read',side_effect=[SIGNATURE,ZIP]),
                      patch.object(g.subprocess,'run',side_effect=error,return_value=SimpleNamespace(returncode=1)),
                      patch.object(app_updates,'unpack_verified') as stage,
                      self.assertRaisesRegex(ValueError,'Publisher') as caught):
                    manager._operation(server,request)
                self.assertNotIn('private',str(caught.exception))
                self.assertIsNone(manager.payload)
                stage.assert_not_called()
                self.assertFalse(list(root.iterdir()))

    @patch.object(g,'TRUSTED_PUBLISHERS',POLICY)
    def test_accepted_signature_still_requires_exact_internal_versions(self):
        wrong=archive(release_files())
        correct=archive({k:v.replace(FIXTURE_VERSION.encode(),VERSION.encode()) for k,v in release_files().items()})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            server=SimpleNamespace(controller=SimpleNamespace(demo=False,config=root))
            manager=app_updates.Updates()
            for data in (wrong,correct):
                manager.offer=offer=check([signed_row(data)])
                request=dict(operation='download',version=VERSION,sha256=offer['sha256'])
                with (patch.object(app_updates,'installed_paths',return_value=(root,root)),
                      patch.object(g,'_read',side_effect=[SIGNATURE,data]),
                      patch.object(g.subprocess,'run',return_value=SimpleNamespace(returncode=0))):
                    if data==wrong:
                        with self.assertRaisesRegex(ValueError,'version'):manager._operation(server,request)
                        self.assertIsNone(manager.payload)
                    else:
                        self.assertIn('Publisher signature',manager._operation(server,request)['message'])
                        self.assertEqual(manager.payload,correct)
                self.assertFalse(list(root.iterdir()))

    @unittest.skipUnless(Path(g.VERIFIER).is_file(),'OpenSSH verifier absent')
    @patch.object(g,'TRUSTED_PUBLISHERS',POLICY)
    def test_installed_verifier_rejects_inert_placeholders(self):
        with self.assertRaisesRegex(ValueError,'did not verify'):
            g.verify_publisher(ZIP,VERSION,SIGNATURE)
