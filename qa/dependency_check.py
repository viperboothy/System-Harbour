"""Audit the declared SteamOS pins and optional artefacts without installing or executing them.

Run with a checkout and Python with packaging available. Default is offline.
--pypi downloads only the pinned driver inputs and SDK wheel into a disposable
directory. No optional driver, kernel service or hardware action is performed.
"""
import argparse
from email.parser import BytesParser
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile
import tempfile
from urllib.error import URLError
import zipfile

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'Application Files'
sys.path.insert(0,str(APP))
import rgb_install as setup

MAX_INPUT=20*1024*1024
MAX_METADATA=1024*1024
SDK_PATTERN=r'(openrgb-python)==([0-9]+(?:\.[0-9]+)+) --hash=sha256:([0-9a-f]{64})'


def pins():
    specs=list(setup.STEAMOS_FILES)
    for name,version,file,digest,size in specs:
        stem=name.replace('-','_')+'-'+version
        if (not re.fullmatch(r'[a-z0-9][a-z0-9.-]*',name) or not re.fullmatch(r'\d+(?:\.\d+)+',version)
                or not re.fullmatch(r'[a-zA-Z0-9_.-]+(?:\.whl|\.tar\.gz)',file)
                or not (file==stem+'.tar.gz' or file.startswith(stem+'-') and file.endswith('.whl'))
                or not re.fullmatch(r'[0-9a-f]{64}',digest) or type(size) is not int or not 0<size<=MAX_INPUT):
            raise ValueError('Invalid SteamOS dependency pin.')
    if [s[0] for s in specs[:4]]!=['pip','setuptools','packaging','wheel']:
        raise ValueError('Bootstrap packages must be checked before building driver inputs.')
    match=re.fullmatch(SDK_PATTERN,setup.SDK_REQUIREMENT)
    if not match:raise ValueError('Check SDK version and digest.')
    name,version,digest=match.groups()
    specs.append((name,version,f'openrgb_python-{version}-py3-none-any.whl',digest,None))
    if len({s[0] for s in specs})!=len(specs) or len({s[2] for s in specs})!=len(specs):
        raise ValueError('Duplicate SteamOS dependency pin.')
    # Compare both directions so dropping a pin cannot shrink the audit silently.
    table=(APP/'THIRD_PARTY.md').read_text()
    listed=re.findall(r'^\|[ \t]*([a-z0-9.-]+)[ \t]*\|[ \t]*(\d+(?:\.\d+)+)[ \t]*\|',table,re.M)
    if sorted(listed)!=sorted((s[0],s[1]) for s in specs):
        raise ValueError('Reconcile dependency pins with the inventory in THIRD_PARTY.md.')
    return specs


def extra_sources():
    script=(APP/'setup.sh').read_text()
    rule=re.findall(r"'(https://raw\.githubusercontent\.com/liquidctl/liquidctl/[a-f0-9]{40}/extra/linux/71-liquidctl.rules)'",script)
    digest=re.findall(r"'([a-f0-9]{64})' .*sha256sum --check",script)
    optional={'sdk':'openrgb_setup.sh','window':'install-window.sh','generic':'setup.sh'}
    if (len(rule)!=1 or len(digest)!=1 or set(optional)!=set(setup.OPTIONAL_ENVS) or
            any('--prepare-optional '+kind not in (APP/name).read_text() for kind,name in optional.items()) or
            setup.GENERIC_REQUIREMENT!='liquidctl==1.16.0' or setup.QT_REQUIREMENT!='PySide6>=6.8,<7' or
            not setup.URL.startswith('https://codeberg.org/OpenRGB/OpenRGB/releases/download/') or
            not re.fullmatch(r'[0-9a-f]{64}',setup.IMAGE_SHA256)):
        raise ValueError('Reconcile changed dependency sources with the release review.')
    return dict(usb_rules=dict(url=rule[0],sha256=digest[0]),
                openrgb_image=dict(url=setup.URL,sha256=setup.IMAGE_SHA256),
                separate_review=[setup.GENERIC_REQUIREMENT+' generic platform resolver',setup.QT_REQUIREMENT+' and resolved dependencies',
                                 'native SMBus, CRC, system libraries and firmware',
                                 'vendored libraries, source builds, optional tools and notifications'])


def fetch(directory,spec):
    """Check source, filename, version, index digest and bytes against the existing pin."""
    name,version,file,digest,size=spec
    url=f'https://pypi.org/pypi/{name}/{version}/json'
    data=json.loads(setup._read_pypi(url,'pypi.org',4*1024*1024))
    if not isinstance(data,dict) or not isinstance(data.get('urls'),list):
        raise ValueError('Malformed package metadata for '+name)
    entries=[a for a in data['urls'] if isinstance(a,dict) and a.get('filename')==file and not a.get('yanked')]
    if len(entries)!=1:raise ValueError('Required file unavailable from PyPI for '+name)
    item=entries[0]
    if (item['digests']['sha256']!=digest or type(item['size']) is not int
            or not 0<item['size']<=MAX_INPUT or size is not None and size!=item['size']):
        raise ValueError('PyPI metadata does not match the pin for '+name)
    content=setup._read_pypi(item['url'],'files.pythonhosted.org',item['size'])
    if len(content)!=item['size'] or hashlib.sha256(content).hexdigest()!=digest:
        raise ValueError('File does not match the pin for '+name)
    with (directory/file).open('xb') as output:output.write(content)


def metadata(directory,spec):
    name,version,file,digest,size=spec
    path=directory/file
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_INPUT:
        raise ValueError('Missing or oversized dependency file for '+name)
    with path.open('rb') as handle:payload=handle.read(MAX_INPUT+1)
    if ((size is not None and len(payload)!=size) or len(payload)>MAX_INPUT
            or hashlib.sha256(payload).hexdigest()!=digest):
        raise ValueError('Size or checksum mismatch for '+name)
    if file.endswith('.whl'):
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            rows=[p for p in z.infolist() if p.filename.endswith('.dist-info/METADATA')]
            if len(rows)!=1 or not 0<rows[0].file_size<=MAX_METADATA:
                raise ValueError('Expected one bounded wheel metadata file for '+name)
            raw=z.read(rows[0])
    else:
        with tarfile.open(fileobj=io.BytesIO(payload),mode='r:gz') as tar:
            rows=[e for e in tar if e.name==name+'-'+version+'/PKG-INFO']
            if len(rows)!=1 or not rows[0].isfile() or not 0<rows[0].size<=MAX_METADATA:
                raise ValueError('Expected one source metadata file for '+name)
            with tar.extractfile(rows[0]) as stream:raw=stream.read(MAX_METADATA+1)
    info=BytesParser().parsebytes(raw,headersonly=True)
    normal=lambda value:re.sub('[-_.]+','-',value).lower()
    if (info.defects or len(info.get_all('Name',[]))!=1 or normal(info['Name'])!=name
            or info.get_all('Version',[])!=[version]):
        raise ValueError('Dependency metadata identity mismatch for '+name)
    formats=info.get_all('Metadata-Version',[])
    python=info.get_all('Requires-Python',[])
    if (len(formats)!=1 or not re.fullmatch(r'[0-9]+\.[0-9]+',formats[0])
            or len(python)>1 or python and not python[0].strip()):
        raise ValueError('Missing or ambiguous dependency metadata for '+name)
    return info


def inspect(directory,specs,*,smbus=None,crcmod=None):
    if not specs or len({s[0] for s in specs})!=len(specs) or len({s[2] for s in specs})!=len(specs):
        raise ValueError('Expected a nonempty set of distinct dependency inputs.')
    try:
        from packaging.requirements import Requirement
        from packaging.specifiers import SpecifierSet
        from packaging.utils import canonicalize_name
        from packaging.version import Version
    except ImportError:
        raise ValueError('Use a QA interpreter with packaging to check dependency metadata.') from None
    env=dict(implementation_name='cpython',implementation_version='3.14.6',os_name='posix',
             platform_machine='x86_64',platform_python_implementation='CPython',platform_system='Linux',
             platform_release='',platform_version='',python_version='3.14',
             python_full_version='3.14.6',sys_platform='linux',extra='')
    driver={spec[0]:spec[1] for spec in specs if spec[0]!='openrgb-python'}
    native={'smbus':smbus,'crcmod':crcmod}
    rows=[]
    missing=set()
    if 'liquidctl' in driver:
        if crcmod is not None and crcmod!='1.7':
            raise ValueError('The SteamOS installer requires crcmod 1.7.')
        for key,value in native.items():
            if value is None:missing.add('SteamOS distribution version required for '+key)
            else:Version(value)
    for spec in specs:
        name,version,file,digest,size=spec
        info=metadata(directory,spec)
        if name=='openrgb-python':available={name:version}
        elif name in ('pip','setuptools','packaging','wheel'):
            available={k:v for k,v in driver.items() if k in ('pip','setuptools','packaging','wheel')}
        else:available={**driver,**native}
        py=info.get('Requires-Python')
        if py and not SpecifierSet(py).contains(Version(env['python_full_version'])):
            raise ValueError('Unsupported Python for '+name)
        if file.endswith('.tar.gz'):
            for field in info.get_all('Dynamic',[]):
                if field.strip().lower() in ('requires-dist','requires-python'):
                    missing.add(name+' requires built metadata to confirm '+field.strip())
        active=[]
        for declaration in info.get_all('Requires-Dist',[]):
            dep=Requirement(declaration)
            if dep.marker and re.search(r'\bplatform_(release|version)\b',str(dep.marker)):
                missing.add(name+' requires review of OS-specific marker for '+canonicalize_name(dep.name))
                continue
            if dep.marker and not dep.marker.evaluate(environment=env):continue
            target=canonicalize_name(dep.name)
            required=target+str(dep.specifier)
            active.append(required)
            if dep.url or dep.extras or not available.get(target):
                missing.add(name+' requires review of '+required)
            elif not dep.specifier.contains(Version(available[target])):
                raise ValueError('Unsatisfied dependency for '+name+' on '+required)
        declarations=info.get_all('License-Expression',[])+info.get_all('License',[])
        license_field=str(declarations[0]).strip() if len(declarations)==1 else ''
        if (license_field.upper() in ('','UNKNOWN','N/A','NOASSERTION')
                or len(license_field)>100 or '\n' in license_field):
            license_field='review upstream licence file'
        rows.append(dict(name=name,version=version,file=file,sha256=digest,declared_licence=license_field,
                         requires=sorted(active),source_build=file.endswith('.tar.gz')))
    return dict(inputs=rows,files_checked=len(rows),provenance_verified=False,
                declared_native_versions=native,unresolved=sorted(missing),
                target='Linux x86-64 CPython 3.14.6 without extras')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--directory',type=Path,help='Inspect an existing directory of pinned input files')
    mode.add_argument('--pypi',action='store_true',help='Read pinned PyPI inputs into a temporary directory')
    parser.add_argument('--smbus',help='Actual SteamOS smbus distribution version')
    parser.add_argument('--crcmod',help='Actual SteamOS crcmod distribution version')
    args=parser.parse_args()
    if not (args.directory or args.pypi) and (args.smbus is not None or args.crcmod is not None):
        parser.error('Native version checks require dependency inputs. Supply --directory or --pypi.')
    try:
        specs=pins()
        report=extra_sources()
        if args.pypi or args.directory:
            with tempfile.TemporaryDirectory(prefix='harbour-dependency-') as tmp:
                folder=args.directory or Path(tmp)
                if args.pypi:
                    for spec in specs:fetch(folder,spec)
                report.update(inspect(folder,specs,smbus=args.smbus,crcmod=args.crcmod))
                report['verified']='pinned input bytes and declared metadata only'
        else:
            report.update(inputs=[dict(name=n,version=v,file=f,sha256=h,bytes=size) for n,v,f,h,size in specs],
                          files_checked=0,provenance_verified=False,
                          verified='declarations only, no dependency files read')
        print(json.dumps(report,indent=2,sort_keys=True))
        return 1 if report.get('unresolved') else 0
    except URLError as error:
        parser.error('PyPI unavailable. Check network access. '+str(error.reason))
    except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile,tarfile.TarError) as error:
        parser.error(str(error))


if __name__=='__main__':sys.exit(main())
