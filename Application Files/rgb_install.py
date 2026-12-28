"""Install optional user-level OpenRGB and liquidctl components without sudo."""
import hashlib
import os
import platform
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path

URL = 'https://codeberg.org/OpenRGB/OpenRGB/releases/download/release_1.1/OpenRGB_1.1_x86_64_8e16de2.AppImage'
IMAGE_SHA256 = 'd556c2273b0ef863dbee7ffdb438304b382add5d685c93c60758b42de3b0268d'
SDK_REQUIREMENT = 'openrgb-python==0.3.8 --hash=sha256:6e61a92a2119c7cdab4e615302a0707cd8d8f12e3f001067a6b5fae0c5e7e7b2'
MAX_BYTES = 200 * 1024 * 1024

class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlsplit(newurl)
        if u.scheme != 'https' or u.netloc != 'codeberg.org':
            raise ValueError('Unexpected OpenRGB download redirect: '+newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def verify_image(path):
    with Path(path).open('rb') as f: h = f.read(20)
    if len(h)<20 or h[:6]!=b'\x7fELF\x02\x01' or h[8:11]!=b'AI\x02' or h[18:20]!=b'\x3e\x00' or Path(path).stat().st_size<1024*1024:
        raise ValueError('Download is not a complete-looking x86-64 Type 2 AppImage.')

def download_image(base, probe, progress):
    if platform.machine().lower() not in ('x86_64','amd64'):
        raise ValueError('Automatic AppImage download currently supports x86-64 Linux only. Install a compatible native OpenRGB build for other architectures.')
    base=Path(base); base.mkdir(parents=True,exist_ok=True)
    dest=base/'OpenRGB.AppImage'
    fd,temp=tempfile.mkstemp(prefix='.OpenRGB-',suffix='.AppImage',dir=base)
    try:
        opener=urllib.request.build_opener(OfficialRedirect())
        req=urllib.request.Request(URL,headers={'User-Agent':'SteamOS-RGB-Controller/1.7.0'})
        with os.fdopen(fd,'wb') as output, opener.open(req,timeout=30) as response:
            expected=response.headers.get('Content-Length')
            expected=int(expected) if expected and expected.isdigit() else None
            if expected and expected>MAX_BYTES: raise ValueError('OpenRGB download exceeds safety size limit.')
            digest=hashlib.sha256()
            count=0; deadline=time.monotonic()+240
            while True:
                if time.monotonic()>deadline: raise ValueError('OpenRGB download timed out. Retry setup.')
                chunk=response.read(256*1024)
                if not chunk: break
                count+=len(chunk)
                if count>MAX_BYTES: raise ValueError('OpenRGB download exceeds safety size limit.')
                digest.update(chunk)
                output.write(chunk)
                progress('Downloading official OpenRGB 1.1: '+str(count//(1024*1024))+' MiB'+(' / '+str(expected//(1024*1024))+' MiB' if expected else ''))
            if expected is not None and count!=expected: raise ValueError('Incomplete OpenRGB download.')
        if digest.hexdigest() != IMAGE_SHA256:
            raise ValueError('OpenRGB checksum mismatch. The existing installation was kept.')
        verify_image(temp)
        os.chmod(temp,0o700)
        progress('Checking downloaded OpenRGB executable without hardware detection…')
        probe(temp)
        # Atomic replacement only after verifying the new executable runs.
        os.replace(temp,dest)
        return str(dest)
    finally:
        Path(temp).unlink(missing_ok=True)

def ensure_bridge(venv,progress):
    venv=Path(venv); python=venv/'bin/python'
    def works():
        try:
            p=subprocess.run([str(python),'-c','from openrgb import OpenRGBClient; from openrgb.utils import RGBColor'],capture_output=True,text=True,timeout=15)
            return p.returncode==0
        except (OSError,subprocess.TimeoutExpired): return False
    if works(): return 'Existing SDK bridge verified.'
    progress('Installing or repairing the OpenRGB SDK bridge…')
    # Rebuild only this private virtual environment; keep any previous copy as backup.
    if venv.exists():
        backup=venv.with_name(venv.name+'.backup-'+str(time.time_ns()))
        venv.rename(backup)
    else: backup=None
    try:
        with tempfile.TemporaryDirectory() as folder:
            requirements = Path(folder) / 'bridge.txt'
            requirements.write_text(SDK_REQUIREMENT+'\n')
            for args,limit in [([sys.executable,'-m','venv',str(venv)],120),
                               ([str(python),'-m','pip','--disable-pip-version-check','install',
                                 '--require-hashes','--only-binary=:all:','-r',str(requirements)],180)]:
                p=subprocess.run(args,capture_output=True,text=True,timeout=limit)
                if p.returncode: raise ValueError('SDK bridge install failed: '+(p.stderr or p.stdout)[-1200:])
        if not works(): raise ValueError('SDK bridge failed its import test.')
    except Exception:
        if venv.exists():
            import shutil
            shutil.rmtree(venv)
        if backup is not None: backup.rename(venv)
        raise
    return 'SDK bridge installed and verified.'


# PyPI file identities for standard x86-64 CPython 3.14 on SteamOS.
STEAMOS_FILES = (
    ('pip', '26.3.1', 'pip-26.3.1-py3-none-any.whl', '5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb', 1951159),
    ('setuptools', '84.2.1', 'setuptools-84.2.1-py3-none-any.whl', 'ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2', 876263),
    ('packaging', '26.4', 'packaging-26.4-py3-none-any.whl', '81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2', 140049),
    ('wheel', '0.48.0', 'wheel-0.48.0-py3-none-any.whl', '3217dcc807155e45db462d7ef2431f5ddda0d7273b700d05a67b271ceb1287ab', 33320),
    ('liquidctl', '1.16.0', 'liquidctl-1.16.0-py3-none-any.whl', '9bc686c06ef8029cb7e15d2857a509704907a2722f2d18edf1d046aa4b1ba5a9', 153709),
    ('hidapi', '0.16.0', 'hidapi-0.16.0-cp314-cp314-manylinux_2_28_x86_64.whl', '195a26fdd21906bcb795c59c09d4e0cb40d803200e0bf5640ccd5c4fc995f995', 1763050),
    ('docopt', '0.6.2', 'docopt-0.6.2.tar.gz', '49b3a825280bd66b3aa83585ef59c4a8c82f2c8a522dbe754a8bc8d08c85c491', 25901),
    ('colorlog', '6.12.0', 'colorlog-6.12.0-py3-none-any.whl', '30d392604e9110045a2c2aeefc27d7a017abbab63f3a8aee594eac0801df784e', 12239),
    ('pyusb', '1.3.1', 'pyusb-1.3.1-py3-none-any.whl', 'bf9b754557af4717fe80c2b07cc2b923a9151f5c08d17bdb5345dac09d6a0430', 58465),
    ('pillow', '13.0.0', 'pillow-13.0.0-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'e91c2b1cbeae768c98752e67e717e283d68dae45717b41f2d91eaee648e37b7d', 7142574),
)


def managed_liquidctl(base):
    """Resolve once so a running process keeps its matching UI and driver."""
    import re
    base=Path(base)
    pool=base/'liquidctl-envs'
    marker=pool/'current'
    try:
        if (base.is_symlink() or pool.is_symlink() or marker.is_symlink() or
                not marker.is_file() or marker.stat().st_size>80):
            return None
        name=marker.read_text('ascii').strip()
        if not re.fullmatch(r'build-[a-z0-9_]{8,64}',name):
            return None
        env=pool/name
        cli=env/'bin/liquidctl'
        for node in (pool,marker,env,env/'bin',cli):
            attrs=node.lstat()
            if node.is_symlink() or attrs.st_uid!=os.getuid() or attrs.st_mode & 0o022:
                return None
        if cli.is_file() and os.access(cli,os.X_OK):
            return cli
    except (OSError,ValueError):
        pass
    return None


def _read_pypi(url,host,limit):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            raise ValueError('Unexpected package download redirect.')
    if urlsplit(url).scheme!='https' or urlsplit(url).netloc!=host:
        raise ValueError('Unexpected package source.')
    with urllib.request.build_opener(NoRedirect).open(url,timeout=40) as response:
        data=response.read(limit+1)
    if not data or len(data)>limit:
        raise ValueError('Invalid package size.')
    return data


def _fetch_package(folder, spec):
    import json
    package,version,name,digest,size=spec
    meta=json.loads(_read_pypi(f'https://pypi.org/pypi/{package}/{version}/json','pypi.org',4*1024*1024))
    matches=[a for a in meta['urls'] if a['filename']==name and not a.get('yanked')]
    if len(matches)!=1:
        raise ValueError('Approved package unavailable for '+package)
    data=_read_pypi(matches[0]['url'],'files.pythonhosted.org',size)
    if len(data)!=size or hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError('Package verification failed for '+package)
    file=folder/name
    file.write_bytes(data)
    return file


def _native_bindings(site):
    """Share only the OS SMBus and CRC modules and their real metadata."""
    import importlib.util
    from importlib import metadata
    root=Path('/usr/lib/python3.14/site-packages')
    for name in ('smbus','crcmod'):
        spec=importlib.util.find_spec(name)
        if spec is None or not spec.origin:
            raise ValueError('Missing SteamOS module '+name)
        module=Path(spec.origin)
        if name=='crcmod':
            module=module.parent
        dist=metadata.distribution(name)
        records=[Path(f.locate()).parent for f in dist.files or ()
                 if f.name=='METADATA' and f.parent.name.endswith('.dist-info')]
        if len(records)!=1 or (name=='crcmod' and dist.version!='1.7'):
            raise ValueError('Unexpected SteamOS module metadata for '+name)
        for source in (module,records[0]):
            if source.parent!=root or source.resolve()!=source:
                raise ValueError('Expected a system installation of '+name)
            for part in (source,*source.parents):
                st=part.stat()
                if st.st_uid or st.st_mode & 0o022:
                    raise ValueError('Untrusted system dependency directory.')
            (site/source.name).symlink_to(source)


def _build_dependencies(folder,source):
    from concurrent.futures import ThreadPoolExecutor
    import venv
    venv.EnvBuilder(with_pip=False,symlinks=True).create(folder)
    python=folder/'bin/python'
    site=folder/'lib/python3.14/site-packages'
    _native_bindings(site)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        env=dict(PATH='/usr/bin:/bin',HOME=temp,TMPDIR=temp,LANG='C.UTF-8',
                 PIP_CONFIG_FILE=os.devnull,PYTHONNOUSERSITE='1')
        def run(*args):
            subprocess.run([str(python),'-IB',*map(str,args)],env=env,cwd=temp,
                           timeout=180,check=True,stdin=subprocess.DEVNULL)
        with ThreadPoolExecutor(max_workers=3) as pool:
            files=list(pool.map(lambda pin:_fetch_package(Path(temp),pin),STEAMOS_FILES))
        # Bootstrap only from the verified local pip wheel. No index or build
        # dependencies are consulted when building the pure Python docopt source.
        opts=['--isolated','--disable-pip-version-check','--no-cache-dir','install',
              '--no-index','--no-build-isolation','--no-compile']
        run('-c',"import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('pip',run_name='__main__')",
            files[0],*opts,*files[:4])
        run('-m','pip',*opts,*files[4:])
        run('-m','pip','--isolated','--disable-pip-version-check','check')
        run('-c',SMBUS_PROBE+"""from crcmod import mkCrcFun
from PIL import Image
import hid,usb
if not callable(hid.enumerate) or not callable(mkCrcFun):
    raise SystemExit('Driver dependencies are unavailable.')""")
        run(source/'lcd_repair.py','--check')
        subprocess.run([str(folder/'bin/liquidctl'),'--version'],env=env,cwd=temp,
                       timeout=15,check=True,stdin=subprocess.DEVNULL)


def setup_liquidctl(base,*,previous=False):
    import fcntl
    import shutil
    if os.geteuid()==0:
        raise ValueError('Run user-level setup without sudo.')
    base=Path(base)
    pool=base/'liquidctl-envs'
    if base.is_symlink() or pool.is_symlink():
        raise ValueError('Refusing a symbolic link at the installation directory.')
    pool.mkdir(mode=0o700,parents=True,exist_ok=True)
    for node in (base,pool):
        if node.stat().st_uid!=os.getuid() or node.stat().st_mode & 0o022:
            raise ValueError('The installation directory must be private to your account.')
    fd=os.open(pool,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if previous:
            if not managed_liquidctl(base):
                raise ValueError('No valid managed environment is selected.')
            os.replace(pool/'current',pool/'last-managed')
            return
        folder=Path(tempfile.mkdtemp(prefix='build-',dir=pool))
        try:
            _build_dependencies(folder,Path(__file__).resolve().parent)
            with tempfile.NamedTemporaryFile(mode='w',dir=folder,delete=False) as marker:
                marker.write(folder.name+'\n')
                marker.flush()
                os.fsync(marker.fileno())
            os.replace(marker.name,pool/'current')
        except BaseException:
            if managed_liquidctl(base)!=folder/'bin/liquidctl':
                shutil.rmtree(folder,ignore_errors=True)
            raise
    finally:
        os.close(fd)


SMBUS_PROBE = """from smbus import SMBus
if not all(callable(getattr(SMBus,k,None)) for k in ('read_byte_data','write_byte_data','close')):
    raise SystemExit('SMBus support is incomplete.')
"""


def check_smbus(binary):
    """Check API shape only. No controller is opened and no bus is probed."""
    executable=Path(binary)
    python=executable.parent/'python'
    result=dict(ok=False,command='Liquidctl SMBus module',
                output='Could not verify the optional SMBus module. USB and OpenRGB use separate access. Review Update liquidctl in Diagnostics.')
    if not executable.is_absolute() or executable.name!='liquidctl' or not python.is_file():
        return result
    try:
        probe=subprocess.run([str(python),'-IB','-c',SMBUS_PROBE],stdin=subprocess.DEVNULL,
                             capture_output=True,timeout=8)
        if probe.returncode==0:
            result.update(ok=True,output='SMBus methods present. Hardware access has not been tested.')
    except (OSError,subprocess.TimeoutExpired):
        pass
    return result


if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--check-smbus':
    report=check_smbus(sys.argv[2])
    print(report['output'])
    sys.exit(0 if report['ok'] else 1)


if __name__=='__main__' and sys.argv[1:]==['--previous-liquidctl']:
    try:
        setup_liquidctl(Path.home()/'.local/share/nzxt-rgb-controller',previous=True)
        print('Previous driver detection selected. Check installation before applying settings.')
    except Exception as exc:
        raise SystemExit('Could not switch drivers. '+str(exc))


if __name__=='__main__' and sys.argv[1:]==['--setup-liquidctl']:
    try:
        if (sys.version_info[:2]!=(3,14) or platform.machine()!='x86_64'
                or not sys.flags.isolated or not sys.platform.startswith('linux')):
            raise ValueError('The verified installation requires isolated x86-64 SteamOS Python 3.14.')
        setup_liquidctl(Path.home()/'.local/share/nzxt-rgb-controller')
        print('Verified liquidctl environment selected. Scan again to use it.')
    except Exception as exc:
        raise SystemExit('Setup could not finish. Existing environments kept. '+str(exc))
