"""Verify the offline package and release checks, without CI credentials or publishing."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from qa import package_check as pc, upgrade


class PackageChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload=pc.working_archive()
        cls.version=pc.verify(cls.payload)
        cls.proposed=pc.working_archive('2.0.0-rc.1')

    def test_exact_checkout_and_proposed_release_are_distinct(self):
        with patch.object(pc.github_releases,'verify_publisher') as verifier:
            self.assertEqual(pc.verify_release(self.payload,'v'+self.version,compare_checkout=True),self.version)
            self.assertEqual(verifier.called,pc.github_releases.requires_publisher(self.version))
        self.assertEqual(pc.verify(self.proposed),'2.0.0-rc.1')
        alternative='2.0.0-rc.2' if self.version=='2.0.0-rc.1' else '2.0.0-rc.1'
        distinct=self.proposed if alternative=='2.0.0-rc.1' else pc.working_archive(alternative)
        with patch.object(pc.github_releases,'verify_publisher') as verify:
            with self.assertRaisesRegex(ValueError,'reviewed checkout'):
                pc.verify_release(distinct,'v'+alternative,b'inert',compare_checkout=True)
            verify.assert_called_once_with(distinct,alternative,b'inert')

    def test_authentication_is_mandatory_before_opening_public_zip(self):
        with (patch.object(pc.github_releases,'TRUSTED_PUBLISHERS',()),
              patch.object(pc.zipfile,'ZipFile') as archive):
            for sig in (None,b'inert'):
                with self.assertRaisesRegex(ValueError,'trusted publisher'):
                    pc.verify_release(self.proposed,'v2.0.0-rc.1',sig)
            archive.assert_not_called()
        for tag in ('v2.0.0-alpha.1','v2.0.0-beta.0','2.0.0','v1.9.0/../','',None):
            with self.assertRaises(ValueError):pc.verify_release(self.proposed,tag)
        with self.assertRaisesRegex(ValueError,'tag mismatch'):
            pc.verify_release(self.proposed,'v1.9.0')

    def test_complete_archive_includes_only_release_files(self):
        with zipfile.ZipFile(io.BytesIO(self.payload)) as archive:
            rows={p:archive.read(p) for p in archive.namelist()}
        self.assertEqual(len(rows),39+len(pc.package.IGNORED))
        for unexpected in ('ROADMAP_2_PROGRESS.md','RC1_SOFTWARE_CHECKS.md','SYSTEM_HARBOUR_2.0_CODEX.md',
                           'Application Files/test_publisher20.py'):
            self.assertNotIn(unexpected,rows)
        def bundle(data):
            output=io.BytesIO()
            with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
                for k,v in data.items():archive.writestr(k,v)
            return output.getvalue()
        for change in ({**rows,'notes':b'private'}, {k:v for k,v in rows.items() if 'Install System' not in k}):
            with self.assertRaisesRegex(ValueError,'layout'):pc.verify(bundle(change))
        key='Application Files/README.md'
        changed=bundle({**rows,key:rows[key]+b'\n'})
        with patch.object(pc.github_releases,'verify_publisher'),self.assertRaisesRegex(ValueError,'reviewed checkout'):
            pc.verify_release(changed,'v'+self.version,compare_checkout=True)

    def test_empty_files_outside_the_managed_set_are_incomplete(self):
        with zipfile.ZipFile(io.BytesIO(self.payload)) as archive:
            rows={entry:archive.read(entry) for entry in archive.namelist()}
        for empty in ('Application Files/samples/lcd-test.png','Application Files/run-click.sh'):
            with self.subTest(empty=empty):
                output=io.BytesIO()
                with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as archive:
                    for path,data in rows.items():archive.writestr(path,b'' if path==empty else data)
                with self.assertRaisesRegex(ValueError,'Empty package file'):
                    pc.verify(output.getvalue())

    def test_checkout_inventory_is_not_a_release_sample(self):
        output=io.StringIO()
        with (patch.object(pc,'working_archive',return_value=self.payload),
              patch.object(pc,'verify_release') as release,redirect_stdout(output)):
            pc.main([])
        release.assert_not_called()
        self.assertIn('Checkout inventory only',output.getvalue())
        self.assertIn('No release archive supplied',output.getvalue())
        self.assertIn('39 managed files',output.getvalue())

    def test_expected_checkout_version_is_compared_without_substitution(self):
        for version in (self.version,self.version+'-wrong'):
            out=io.StringIO()
            with (self.subTest(version=version),patch.object(pc,'working_archive',return_value=self.payload) as local,
                  patch.object(pc,'verify_release') as release,redirect_stdout(out),redirect_stderr(io.StringIO())):
                if version==self.version:
                    pc.main(['--expect-version',version])
                    self.assertIn('Checkout inventory only',out.getvalue())
                else:
                    with self.assertRaises(SystemExit) as error:pc.main(['--expect-version',version])
                    self.assertNotEqual(error.exception.code,0)
                    self.assertEqual(out.getvalue(),'')
                local.assert_called_once_with()
                release.assert_not_called()

    def test_missing_archive_or_empty_tag_never_falls_back_to_inventory(self):
        with self.assertRaisesRegex(ValueError,'tag mismatch'):pc.verify(self.payload,'')
        with tempfile.TemporaryDirectory() as root:
            missing=str(Path(root)/'missing.zip')
            empty=Path(root)/'empty.zip'
            empty.write_bytes(b'')
            tag=['--tag','v'+self.version]
            with patch.object(pc,'working_archive') as local,patch.object(pc,'verify_release') as release:
                for args in [tag,tag+['--compare-checkout'],['--compare-checkout'],['--tag',''],
                             [missing,*tag,'--compare-checkout'],[str(empty),*tag]]:
                    out=io.StringIO()
                    with self.subTest(args=args),redirect_stdout(out),redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit) as error:pc.main(args)
                        self.assertNotEqual(error.exception.code,0)
                        self.assertEqual(out.getvalue(),'')
                local.assert_not_called()
                release.assert_not_called()

    def test_published_upgrade_never_processes_untrusted_payloads(self):
        releases=pc.github_releases
        version='2.0.0-rc.1'
        offer=dict(available=True,version=version,publisher_required=True)
        with (patch.object(releases,'check_release') as check,patch.object(releases,'download_release') as download,
              patch.object(pc,'verify') as inspect,patch.object(upgrade,'install') as install):
            for replace in (dict(available=False),dict(publisher_required=False),dict(publisher_required=1),
                            dict(version='2.0.0'),dict(version='1.9.0'),dict(available=1)):
                check.return_value={**offer,**replace}
                with self.subTest(replace=replace),self.assertRaises(ValueError):
                    upgrade.published_signed_archive(version,self.proposed)
            download.assert_not_called()
            check.return_value=offer
            download.side_effect=ValueError('Publisher verification failed')
            with self.assertRaisesRegex(ValueError,'Publisher'):
                upgrade.published_signed_archive(version,self.proposed)
            download.assert_called_once_with(offer)
            inspect.assert_not_called()
            install.assert_not_called()

    def test_published_upgrade_compares_every_file_including_manual_installers(self):
        version='2.0.0-rc.1'
        altered=io.BytesIO()
        with (zipfile.ZipFile(io.BytesIO(self.proposed)) as original,
              zipfile.ZipFile(altered,'w',zipfile.ZIP_DEFLATED) as other):
            for name in original.namelist():
                data=original.read(name)
                if name.endswith('install-click.sh'):data+=b'\n'
                other.writestr(name,data)
        releases=pc.github_releases
        with (patch.object(releases,'check_release',return_value=dict(available=True,version=version,
                publisher_required=True)) as check,patch.object(releases,'download_release',return_value=self.proposed)):
            self.assertEqual(upgrade.published_signed_archive(version,self.proposed),self.proposed)
            check.assert_called_once_with('0.0.0','beta')
            with self.assertRaisesRegex(ValueError,'differs'):
                upgrade.published_signed_archive(version,altered.getvalue())

    def test_local_release_file_constraints(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'package'
            path.write_bytes(b'data')
            link=path.with_name('link')
            link.symlink_to(path)
            self.assertEqual(pc.read_limited(path,4),b'data')
            for source,size in [(path,3),(link,4),(path.parent,4)]:
                with self.assertRaises(ValueError):pc.read_limited(source,size)

    def test_workflow_keeps_legacy_upload_separate(self):
        path=pc.ROOT/'.github/workflows/steamos-release.yml'
        read,legacy=path.read_text().split('\n  legacy:\n')
        self.assertNotIn('contents: write',read)
        self.assertNotIn('release upload',read)
        self.assertIn('contents: read',read)
        self.assertIn('--signature',read)
        self.assertIn('--compare-checkout',read)
        self.assertIn('grep -Fxq "$base.zip"',read)
        self.assertIn("github.event_name == 'release' && startsWith(github.event.release.tag_name, 'v1.')",legacy)
        self.assertIn('^v1',legacy)
        self.assertIn('--compare-checkout',legacy)
        self.assertIn('release upload',legacy)
        for block in (read,legacy):
            self.assertIn('persist-credentials: false',block)
            for step in block.split('        run: |\n')[1:]:
                script=step.split('\n\n')[0]
                subprocess.run(['bash','-n'],input=script,text=True,check=True)
