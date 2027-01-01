"""Offline provenance checks. Fixture packages contain no executable setup step."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import zipfile

from qa import dependency_check as deps


class Dependencies(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def fixture(self,name='demo',version='1.0',headers='',source=False,duplicate=False,metadata_version='2.3'):
        directory=name+'-'+version
        path=self.root/(directory+('.tar.gz' if source else '-py3-none-any.whl'))
        header=f'Metadata-Version: {metadata_version}\n' if metadata_version else ''
        raw=(header+f'Name: {name}\nVersion: {version}\n'+headers+'\n').encode()
        if source:
            with tarfile.open(path,'w:gz') as archive:
                member=tarfile.TarInfo(directory+'/PKG-INFO')
                member.size=len(raw)
                archive.addfile(member,io.BytesIO(raw))
        else:
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr(directory+'.dist-info/METADATA',raw)
                archive.writestr('never_import.py',b'raise AssertionError()')
                if duplicate:archive.writestr('other.dist-info/METADATA',raw)
        return name,version,path.name,hashlib.sha256(path.read_bytes()).hexdigest(),path.stat().st_size

    def report(self,*args):
        output=io.StringIO()
        with (patch.object(deps.sys,'argv',['dependency_check.py',*args]),redirect_stdout(output),
              patch.object(deps.setup,'_read_pypi',side_effect=AssertionError('Unexpected network request'))):
            status=deps.main()
        return status,json.loads(output.getvalue())

    def test_current_pins_and_other_open_reviews(self):
        pins=deps.pins()
        self.assertEqual(len(pins),11)
        self.assertEqual(pins[-1][:2],('openrgb-python','0.3.8'))
        sources=deps.extra_sources()
        self.assertIn('71-liquidctl.rules',sources['usb_rules']['url'])
        self.assertTrue(any('PySide6' in r for r in sources['separate_review']))
        acknowledgements=(deps.APP/'THIRD_PARTY.md').read_text()
        for name,version,*_ in pins:
            self.assertIn(f'| {name} | {version} |',acknowledgements)
        self.assertIn(sources['usb_rules']['url'].split('/extra/')[0].split('/')[-1],acknowledgements)
        for change in [pins[:2],pins[:-1]+[pins[0]],pins[:-1]+[('bad','1','../bad.whl','a'*64,1)]]:
            with patch.object(deps.setup,'STEAMOS_FILES',change),self.assertRaises(ValueError):
                deps.pins()

    def test_verify_bytes_before_metadata_or_source_inspection(self):
        for source in [True,False]:
            spec=self.fixture(source=source)
            self.assertEqual(deps.metadata(self.root,spec)['Name'],'demo')
            path=self.root/spec[2]
            path.write_bytes(b'x'*spec[-1])
            with self.assertRaisesRegex(ValueError,'checksum'):
                deps.metadata(self.root,spec)
            path.unlink()
            path.symlink_to(self.root/'unknown')
            with self.assertRaises(ValueError):deps.metadata(self.root,spec)
        self.assertFalse((self.root/'never_import.py').exists())

    def test_incomplete_or_mislabelled_declarations_are_rejected(self):
        pins=list(deps.setup.STEAMOS_FILES)
        name,version,file,digest,size=pins[-1]
        wrong=(name,version,file.replace(version,version+'1'),digest,size)
        for change in [pins[:4],pins[:-1],pins[:-1]+[wrong]]:
            with self.subTest(last=change[-1][2]),patch.object(deps.setup,'STEAMOS_FILES',change):
                with self.assertRaises(ValueError):deps.pins()

    def test_declarations_do_not_verify_files_or_provenance(self):
        status,report=self.report()
        self.assertEqual(status,0)
        self.assertEqual(len(report['inputs']),11)
        self.assertEqual(report['files_checked'],0)
        self.assertIs(report['provenance_verified'],False)
        self.assertIn('declarations only',report['verified'])
        self.assertTrue(report['separate_review'])
        for args in [('--smbus','1.1'),('--crcmod','1.7')]:
            with self.subTest(args=args),redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:self.report(*args)
                self.assertNotEqual(error.exception.code,0)

    def test_missing_or_conflicting_metadata_is_rejected(self):
        for version,headers in [(None,''),('bad',''),('2.3','Metadata-Version: 2.4\n'),
                                ('2.3','Requires-Python: >=3.10\nRequires-Python: >=3.16\n'),
                                ('2.3','Requires-Python: \n')]:
            spec=self.fixture(headers=headers,metadata_version=version)
            with self.subTest(version=version,headers=headers),self.assertRaises(ValueError):
                deps.metadata(self.root,spec)

    def test_ambiguous_inputs_and_dynamic_requirements_cannot_clear_review(self):
        spec=self.fixture(source=True,headers='Dynamic: Requires-Dist\nDynamic: Requires-Python\n')
        for inputs in ([],[spec,spec]):
            with self.subTest(count=len(inputs)),self.assertRaises(ValueError):
                deps.inspect(self.root,inputs)
        report=deps.inspect(self.root,[spec])
        for field in ('requires-dist','requires-python'):
            self.assertTrue(any(field in item.lower() for item in report['unresolved']))

    def test_missing_or_conflicting_licence_needs_upstream_review(self):
        for headers in ('License: UNKNOWN\n','License-Expression: MIT\nLicense-Expression: Other\n',
                        'License: Other\nLicense-Expression: MIT\n'):
            with self.subTest(headers=headers):
                report=deps.inspect(self.root,[self.fixture(headers=headers)])
                self.assertEqual(report['inputs'][0]['declared_licence'],'review upstream licence file')
                self.assertIs(report['provenance_verified'],False)

    def test_synthetic_input_checks_leave_independent_review_open(self):
        args=['--directory',str(self.root)]
        with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as error:self.report(*args)
        self.assertNotEqual(error.exception.code,0)
        # The file bytes and digests below belong only to this temporary fixture.
        specs=[self.fixture(n,v,source=f.endswith('.tar.gz')) for n,v,f,*_ in deps.pins()]
        with patch.object(deps,'pins',return_value=specs):
            status,report=self.report(*args)
            self.assertEqual(status,1)
            self.assertEqual(len(report['unresolved']),2)
            self.assertIs(report['provenance_verified'],False)
            status,report=self.report(*args,'--smbus','1.1','--crcmod','1.7')
        self.assertEqual(status,0)
        self.assertEqual(report['files_checked'],11)
        self.assertFalse(report['unresolved'])
        self.assertIs(report['provenance_verified'],False)
        self.assertTrue(report['separate_review'])
        self.assertTrue(all('review' in item['declared_licence'] for item in report['inputs']))
        self.assertFalse((self.root/'never_import.py').exists())

    def test_ambiguous_or_mismatched_identity_rejected(self):
        for spec in (self.fixture(duplicate=True),self.fixture(name='bad',headers='Version: 2.0\n')):
            with self.assertRaises(ValueError):deps.metadata(self.root,spec)
        spec=self.fixture()
        with self.assertRaisesRegex(ValueError,'identity'):deps.metadata(self.root,('other',*spec[1:]))

    def test_platform_markers_and_dependency_resolution(self):
        main=self.fixture('liquidctl',headers=('Requires-Python: >=3.10\nLicense-Expression: MIT\n'
                    'Requires-Dist: pyusb>=1.2\nRequires-Dist: smbus; sys_platform=="linux"\n'
                    'Requires-Dist: crcmod==1.7\nRequires-Dist: only-extra; extra=="ui"\n'
                    'Requires-Dist: win32; sys_platform=="win32"\n'))
        usb=self.fixture('pyusb','1.3')
        check=deps.inspect(self.root,[main,usb],smbus='1.1',crcmod='1.7')
        self.assertFalse(check['unresolved'])
        self.assertEqual(check['inputs'][0]['declared_licence'],'MIT')
        self.assertEqual(check['inputs'][0]['requires'],['crcmod==1.7','pyusb>=1.2','smbus'])
        self.assertTrue(deps.inspect(self.root,[main])['unresolved'])
        with self.assertRaisesRegex(ValueError,'crcmod'):
            deps.inspect(self.root,[main,usb],smbus='1.1',crcmod='2.0')
        old=self.fixture('pyusb','1.0')
        with self.assertRaisesRegex(ValueError,'Unsatisfied'):
            deps.inspect(self.root,[main,old])

    def test_bootstrap_and_separate_environments_cannot_borrow_driver_packages(self):
        dep=self.fixture('demo')
        for name in ('openrgb-python','pip','wheel'):
            spec=self.fixture(name,headers='Requires-Dist: demo\n')
            self.assertTrue(deps.inspect(self.root,[spec,dep])['unresolved'])
        later=self.fixture('later',headers='Requires-Python: >=3.15\n')
        with self.assertRaisesRegex(ValueError,'Unsupported'):deps.inspect(self.root,[later])

    def test_incomplete_platforms_and_extras_are_flagged(self):
        spec=self.fixture(headers=('Requires-Dist: lib[extended]\n'
                                  'Requires-Dist: demo; platform_release=="other"\n'
                                  'Requires-Dist: dep @ https://test.invalid/path\n'))
        report=deps.inspect(self.root,[spec,self.fixture('lib')])
        self.assertEqual(len(report['unresolved']),3)
        self.assertNotIn('test.invalid',json.dumps(report))

    def test_index_and_file_must_both_match_and_cannot_replace(self):
        spec=self.fixture()
        path=self.root/spec[2]
        data=path.read_bytes()
        path.unlink()
        item=dict(filename=spec[2],size=spec[-1],digests={'sha256':spec[3]},
                  url='https://files.pythonhosted.org/file.whl')
        for rows in ([],[item,item],[dict(item,yanked=True)],[dict(item,size=True)],
                     [dict(item,digests={'sha256':'x'*64})]):
            with (patch.object(deps.setup,'_read_pypi',return_value=json.dumps(dict(urls=rows)).encode()) as read,
                  self.assertRaises(ValueError)):
                deps.fetch(self.root,spec)
            read.assert_called_once()
            self.assertFalse(path.exists())
        index=json.dumps(dict(urls=[item])).encode()
        with patch.object(deps.setup,'_read_pypi',side_effect=[index,b'bad']),self.assertRaises(ValueError):
            deps.fetch(self.root,spec)
        with patch.object(deps.setup,'_read_pypi',side_effect=[index,data,index,data]):
            deps.fetch(self.root,spec)
            self.assertEqual(path.read_bytes(),data)
            with self.assertRaises(FileExistsError):deps.fetch(self.root,spec)
