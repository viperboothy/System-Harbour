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


def _image_destination(base):
    _private_directory(base)
    target=base/'OpenRGB.AppImage'
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError('Review the existing OpenRGB installation before continuing.')
    return target


def import_approved_image(base,source):
    """Copy a local file after terminal consent. No download, execution or publisher claim."""
    import stat
    base=Path(base)
    image=Path(source)
    if (os.geteuid()==0 or image.suffix!='.AppImage' or image.is_symlink()
            or not image.is_file()):
        raise ValueError('Select a regular local AppImage as your desktop user.')
    target=_image_destination(base)
    with os.fdopen(os.open(image,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as src:
        info=os.fstat(src.fileno())
        if not stat.S_ISREG(info.st_mode) or not 1024**2<=info.st_size<=MAX_BYTES:
            raise ValueError('Incomplete or oversized OpenRGB image.')
        header=src.read(20)
        # User imports may target other architectures. Only the automatic
        # x86-64 download path checks a specific upstream file digest.
        if len(header)!=20 or header[:4]!=b'\x7fELF' or header[8:11] not in (b'AI\x01',b'AI\x02'):
            raise ValueError('The selected file does not have an AppImage header.')
        fd,temp=tempfile.mkstemp(prefix='.OpenRGB-',dir=base)
        try:
            with os.fdopen(fd,'wb') as out:
                out.write(header)
                remaining=info.st_size-len(header)
                while remaining:
                    chunk=src.read(min(remaining,256*1024))
                    if not chunk:raise ValueError('The selected AppImage changed while importing.')
                    out.write(chunk)
                    remaining-=len(chunk)
                if src.read(1) or os.fstat(src.fileno()).st_mtime_ns!=info.st_mtime_ns:
                    raise ValueError('The selected AppImage changed while importing.')
                out.flush()
                os.fchmod(out.fileno(),0o700)
                os.fsync(out.fileno())
            os.replace(temp,target)
        finally:Path(temp).unlink(missing_ok=True)

def download_image(base, probe, progress):
    if platform.machine().lower() not in ('x86_64','amd64'):
        raise ValueError('Automatic AppImage download currently supports x86-64 Linux only. Install a compatible native OpenRGB build for other architectures.')
    base=Path(base); base.mkdir(parents=True,exist_ok=True)
    dest=_image_destination(base)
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
            output.flush()
            os.fsync(output.fileno())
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

QT_REQUIREMENT = 'PySide6>=6.8,<7'
GENERIC_REQUIREMENT = 'liquidctl==1.16.0'
OPTIONAL_ENVS = {'sdk':'openrgb-venv','window':'window-venv','generic':'venv'}


def _pending_path(venv):
    return venv.with_name('.'+venv.name+'-installing')


def environment_ready(venv):
    """A process may not start the interpreter of a partially built environment."""
    marker=_pending_path(Path(venv))
    return not (marker.exists() or marker.is_symlink())


def driver_ready(binary):
    """Enforce the pending marker for the generic driver, including aliases on PATH."""
    venv=Path.home()/'.local/share/nzxt-rgb-controller/venv'
    if environment_ready(venv):return True
    path=Path(binary)
    target=venv/'bin/liquidctl'
    try:return path!=target and path.resolve()!=target.resolve()
    except (OSError,RuntimeError):return False


def _private_directory(path):
    import stat
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o022:
        raise ValueError('Use an installation directory private to your desktop account.')


def _recover_environment(venv):
    """Recover an interrupted in-place build. Virtual environment launchers use absolute paths."""
    import re
    import stat
    marker=_pending_path(venv)
    if environment_ready(venv):return
    st=marker.lstat()
    if (not stat.S_ISREG(st.st_mode) or st.st_size>96 or st.st_uid!=os.getuid() or st.st_mode & 0o022):
        raise ValueError('Review the interrupted environment before retrying.')
    previous,_,identity=marker.read_text('ascii').strip().partition('\n')
    if previous!='new' and not re.fullmatch(re.escape(venv.name)+r'\.backup-[0-9]{1,24}',previous):
        raise ValueError('Invalid recovery marker. Previous environments kept.')
    backup=None if previous=='new' else venv.with_name(previous)
    if venv.exists() or venv.is_symlink():_private_directory(venv)
    # Legacy markers have only a basename. For new builds distinguish the
    # original directory from a partial one even if the backup disappeared.
    if identity:
        if backup is None:raise ValueError('Invalid recovery marker.')
        original=backup if backup.exists() else venv
        if not original.exists():raise ValueError('Previous environment missing. Review setup before retrying.')
        st=original.lstat()
        if identity!=f'{st.st_dev}:{st.st_ino}':
            raise ValueError('Previous environment changed. Review setup before retrying.')
    if backup is not None and not backup.exists() and not backup.is_symlink():
        # Interrupted before moving the original or after restoring it.
        _private_directory(venv)
    else:
        if backup is not None:_private_directory(backup)
        if venv.exists():
            partial=venv.with_name(venv.name+'.incomplete-'+str(time.time_ns()))
            if partial.exists() or partial.is_symlink():raise ValueError('Incomplete copy already exists. Retry setup.')
            venv.rename(partial)
        if backup is not None:backup.rename(venv)
    marker.unlink()


def _prepare_optional(venv,kind,progress):
    """Use one installer for terminal and graphical requests. No elevation or device probes."""
    import fcntl
    if kind not in OPTIONAL_ENVS or os.geteuid()==0:
        raise ValueError('Run optional component setup from your desktop account without sudo.')
    venv=Path(venv)
    parent=venv.parent
    parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    _private_directory(parent)
    fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        _recover_environment(venv)
        if venv.exists() or venv.is_symlink():
            _private_directory(venv)
            if (venv/'bin').exists() or (venv/'bin').is_symlink():_private_directory(venv/'bin')
        with tempfile.TemporaryDirectory(prefix='.setup-',dir=parent) as temp:
            return _build_optional(venv,kind,progress,temp)
    finally:
        os.close(fd)


def _build_optional(venv,kind,progress,temp):
    python=str(venv/'bin/python')
    env=dict(PATH=os.defpath,HOME=temp,TMPDIR=temp,LANG='C.UTF-8',
             PIP_CONFIG_FILE=os.devnull,PYTHONNOUSERSITE='1')
    def run(args,timeout):
        # Avoid retaining resolver logs containing personal paths or index URLs.
        return subprocess.run(args,timeout=timeout,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=temp,env=env,umask=0o077).returncode==0
    def works():
        try:
            if kind=='generic':return run([str(venv/'bin/liquidctl'),'--version'],15)
            probe=('from openrgb import OpenRGBClient; from openrgb.utils import RGBColor' if kind=='sdk' else
                   'from PySide6 import __version_info__ as v; from PySide6.QtWebEngineWidgets import QWebEngineView; '
                   'raise SystemExit(0 if (6,8)<=v[:2]<(7,0) else 1)')
            return run([python,'-IB','-c',probe],20)
        except (OSError,subprocess.SubprocessError):return False
    label={'sdk':'SDK bridge','window':'Qt window','generic':'liquidctl environment'}[kind]
    if kind!='generic' and works():return 'Existing '+label+' verified.'
    progress('Preparing '+label+' in your home folder…')
    if kind=='sdk':
        requirements=Path(temp)/'bridge.txt'
        requirements.write_text(SDK_REQUIREMENT+'\n')
        packages=['--require-hashes','--only-binary=:all:','-r',str(requirements)]
    elif kind=='window':
        packages=['--only-binary=:all:',QT_REQUIREMENT]
    else:
        packages=['--upgrade',GENERIC_REQUIREMENT]
    pip=[python,'-IB','-m','pip','--isolated','--disable-pip-version-check','--no-input','--no-cache-dir']
    backup=venv.with_name(venv.name+'.backup-'+str(time.time_ns())) if venv.exists() else None
    marker=_pending_path(venv)
    record='new'
    if backup is not None:
        if backup.exists() or backup.is_symlink():raise ValueError('Previous copy already exists. Retry setup.')
        st=venv.lstat()
        record=f'{backup.name}\n{st.st_dev}:{st.st_ino}'
    # Only publish a complete journal. No existing marker may be replaced.
    staged=Path(temp)/'recovery'
    with staged.open('x',encoding='ascii') as out:
        os.fchmod(out.fileno(),0o600)
        out.write(record+'\n')
        out.flush()
        os.fsync(out.fileno())
    os.link(staged,marker,follow_symlinks=False)
    try:
        if backup is not None:venv.rename(backup)
        venv.mkdir(mode=0o700)
        if not run([sys.executable,'-IB','-m','venv',str(venv)],120):
            raise ValueError('The Python virtual environment could not be created.')
        if not run(pip+['install',*packages],600 if kind!='sdk' else 180):
            raise ValueError(label+' download or installation failed. Check connectivity and package compatibility.')
        if not run(pip+['check'],30) or not works():
            raise ValueError(label+' failed its dependency or startup check.')
        marker.unlink()
    except BaseException:
        _recover_environment(venv)
        raise
    return label+' installed and verified.'


def ensure_bridge(venv,progress):
    return _prepare_optional(venv,'sdk',progress)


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


def managed_liquidctl(base,marker_name='current'):
    """Resolve once so a running process keeps its matching UI and driver."""
    base=Path(base)
    pool=base/'liquidctl-envs'
    if marker_name not in ('current','prepared','last-managed'):return None
    marker=pool/marker_name
    try:
        if (base.is_symlink() or pool.is_symlink() or marker.is_symlink() or
                not marker.is_file() or marker.stat().st_size>80):
            return None
        info=marker.lstat()
        if info.st_uid!=os.getuid() or info.st_mode & 0o022:
            return None
        return _build_cli(pool,marker.read_text('ascii').strip())
    except (OSError,ValueError):
        return None


def _build_cli(pool,name):
    import re
    if not re.fullmatch(r'build-[a-z0-9_]{8,64}',name):
        return None
    try:
        env=pool/name
        cli=env/'bin/liquidctl'
        for node in (pool.parent,pool,env,env/'bin',cli):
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


def _build_dependencies(folder,source,progress=None):
    from concurrent.futures import ThreadPoolExecutor
    import venv
    venv.EnvBuilder(with_pip=False,symlinks=True).create(folder)
    python=folder/'bin/python'
    site=folder/'lib/python3.14/site-packages'
    if progress:progress('native')
    _native_bindings(site)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        env=dict(PATH='/usr/bin:/bin',HOME=temp,TMPDIR=temp,LANG='C.UTF-8',
                 PIP_CONFIG_FILE=os.devnull,PYTHONNOUSERSITE='1')
        def run(*args):
            subprocess.run([str(python),'-IB',*map(str,args)],env=env,cwd=temp,
                           timeout=180,check=True,stdin=subprocess.DEVNULL)
        if progress:progress('download')
        with ThreadPoolExecutor(max_workers=3) as pool:
            files=list(pool.map(lambda pin:_fetch_package(Path(temp),pin),STEAMOS_FILES))
        if progress:progress('build')
        # Bootstrap only from the verified local pip wheel. No index or build
        # dependencies are consulted when building the pure Python docopt source.
        opts=['--isolated','--disable-pip-version-check','--no-cache-dir','install',
              '--no-index','--no-build-isolation','--no-compile']
        run('-c',"import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('pip',run_name='__main__')",
            files[0],*opts,*files[:4])
        run('-m','pip',*opts,*files[4:])
        if progress:progress('check')
        run('-m','pip','--isolated','--disable-pip-version-check','check')
        run('-c',SMBUS_PROBE+"""from crcmod import mkCrcFun
from PIL import Image
import hid,usb
if not callable(hid.enumerate) or not callable(mkCrcFun):
    raise SystemExit('Driver dependencies are unavailable.')""")
        run(source/'lcd_repair.py','--check')
        subprocess.run([str(folder/'bin/liquidctl'),'--version'],env=env,cwd=temp,
                       timeout=15,check=True,stdin=subprocess.DEVNULL)


def setup_liquidctl(base,*,previous=False,stage=False,progress=None):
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
        _check_markers(base)
        if previous:
            if not managed_liquidctl(base):
                raise ValueError('No valid managed environment is selected.')
            os.replace(pool/'current',pool/'last-managed')
            return
        folder=Path(tempfile.mkdtemp(prefix='build-',dir=pool))
        try:
            if stage:
                _build_dependencies(folder,Path(__file__).resolve().parent,progress)
            else:
                _build_dependencies(folder,Path(__file__).resolve().parent)
            cli=_build_cli(pool,folder.name)
            if not cli:raise ValueError('The new driver build is incomplete or untrusted.')
            _check_markers(base)
            if stage:
                if progress:progress('ready')
                _marker(pool,'prepared',cli)
            else:
                _activate(base,cli)
        except BaseException:
            if managed_liquidctl(base,'prepared' if stage else 'current')!=folder/'bin/liquidctl':
                shutil.rmtree(folder,ignore_errors=True)
            raise
    finally:
        os.close(fd)


SMBUS_PROBE = """from smbus import SMBus
if not all(callable(getattr(SMBus,k,None)) for k in ('read_byte_data','write_byte_data','close')):
    raise SystemExit('SMBus support is incomplete.')
"""


def check_smbus(binary,*,verify_binary=False):
    """Check API shape only. No controller is opened and no bus is probed."""
    executable=Path(binary)
    python=executable.parent/'python'
    result=dict(ok=False,command='Liquidctl SMBus module',
                output='Could not verify the optional SMBus module. USB and OpenRGB use separate access. Review Update liquidctl in Diagnostics.')
    if not executable.is_absolute() or executable.name!='liquidctl' or not driver_ready(executable) or not python.is_file():
        return result
    try:
        if verify_binary:
            version=subprocess.run([str(executable),'--version'],stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8)
            if version.returncode or not driver_ready(executable):return result
        probe=subprocess.run([str(python),'-IB','-c',SMBUS_PROBE],stdin=subprocess.DEVNULL,
                             capture_output=True,timeout=8)
        if probe.returncode==0:
            result.update(ok=True,output='SMBus methods present. Hardware access has not been tested.')
    except (OSError,subprocess.TimeoutExpired):
        pass
    return result



def platform_status():
    """No hardware probes or network. Record only compatibility-relevant fields."""
    try:info=platform.freedesktop_os_release()
    except (OSError,ValueError):info={}
    os_id=info.get('ID','unknown')
    machine=platform.machine()
    version=platform.python_version()
    supported=(sys.platform.startswith('linux') and os_id=='steamos' and machine=='x86_64'
               and sys.version_info[:2]==(3,14) and os.geteuid()!=0)
    return dict(system=os_id,version=info.get('VERSION_ID','unknown'),architecture=machine,
                python=version,managed_setup=supported)


def selection_info(base,active=None):
    """The API exposes choices and a change token, never driver paths or commands."""
    markers=('current','prepared','last-managed')
    paths=[managed_liquidctl(base,n) for n in markers]
    current,ready,previous=paths
    token=hashlib.sha256()
    for p in paths:
        token.update((p.parent.parent.name if p else '-').encode('ascii')+b'\0')
    return dict(managed=bool(current),prepared=bool(ready and ready!=current),
                previous=bool(previous and previous!=current),
                using_managed=bool(current and active and Path(active)==current),
                selection=token.hexdigest()[:32])


def _marker(pool,name,cli):
    with tempfile.NamedTemporaryFile(mode='w',dir=pool,delete=False) as out:
        tmp=Path(out.name)
        try:
            out.write(cli.parent.parent.name+'\n')
            out.flush()
            os.fsync(out.fileno())
            os.replace(tmp,pool/name)
        finally:
            tmp.unlink(missing_ok=True)


def _check_markers(base):
    for name in ('current','prepared','last-managed'):
        entry=base/'liquidctl-envs'/name
        if entry.is_symlink() or entry.exists() and not managed_liquidctl(base,name):
            raise ValueError('An environment marker needs manual review.')


def _activate(base,cli):
    """Called under the pool lock. Stage both selections before changing either."""
    pool=base/'liquidctl-envs'
    old=managed_liquidctl(base)
    if not old:
        _marker(pool,'current',cli)
        return
    previous=managed_liquidctl(base,'last-managed')
    with tempfile.TemporaryDirectory(prefix='.choice-',dir=pool,ignore_cleanup_errors=True) as directory:
        stage=Path(directory)
        _marker(stage,'current',cli)
        _marker(stage,'last-managed',old)
        if previous:_marker(stage,'undo',previous)
        os.replace(stage/'last-managed',pool/'last-managed')
        try:
            os.replace(stage/'current',pool/'current')
        except OSError:
            if previous:os.replace(stage/'undo',pool/'last-managed')
            else:(pool/'last-managed').unlink(missing_ok=True)
            raise


def select_driver(base,choice,expected):
    """Only change the managed marker. A scan and any control remain separate actions."""
    import fcntl
    base=Path(base)
    pool=base/'liquidctl-envs'
    if choice not in ('legacy','prepared','last-managed') or os.geteuid()==0:
        raise ValueError('Choose a driver from your desktop account.')
    for node in (base,pool):
        info=node.lstat()
        if node.is_symlink() or info.st_uid!=os.getuid() or info.st_mode&0o022:
            raise ValueError('Use a private application directory.')
    fd=os.open(pool,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        state=selection_info(base)
        if state['selection']!=expected:
            raise ValueError('The available drivers changed. Refresh before choosing.')
        _check_markers(base)
        old=managed_liquidctl(base)
        if choice=='legacy':
            if not old:raise ValueError('No managed driver selected.')
            os.replace(pool/'current',pool/'last-managed')
        else:
            cli=managed_liquidctl(base,choice)
            if not cli or cli==old:raise ValueError('That driver is no longer available.')
            _activate(base,cli)
    finally:
        os.close(fd)


def _driver_phase(phase):
    """Child checkpoint. Parent closure and explicit cancellation have the same result."""
    import select
    if select.select([sys.stdin],[],[],0)[0]:
        raise InterruptedError('Cancelled before selecting a driver.')
    print('HARBOUR_SETUP '+phase,flush=True)


class DriverPreparation:
    """Single unprivileged staging worker. Never selects a driver or restarts hardware."""
    phases={'starting':(2,'Starting isolated dependency setup.'),
            'native':(10,'Checking the system SMBus and CRC modules.'),
            'download':(20,'Downloading and verifying pinned packages.'),
            'build':(55,'Installing into a new private environment.'),
            'check':(80,'Checking dependencies, image handling and driver methods.'),
            'complete':(100,'Driver prepared. Choose it separately for the next scan.'),
            'failed':(0,'Preparation failed. Check connectivity, space and system modules. The active driver was kept.'),
            'cancelling':(0,'Cancelling at the next preparation step. The current download or installer must finish first.'),
            'cancelled':(0,'Cancelled. The active driver is unchanged.'),
            'idle':(0,'Optional. Preparing a driver leaves the current selection in place.')}

    def __init__(self):
        import threading
        self.lock=threading.RLock()
        self.phase='idle'
        self.process=None
        self.thread=None
        self.attempt=None

    def state(self):
        with self.lock:
            progress,message=self.phases[self.phase]
            return dict(active=self.process is not None,phase=self.phase,percent=progress,message=message,
                        attempt=self.attempt)

    def start(self,attempt=None):
        import threading
        import secrets
        with self.lock:
            if self.process is not None:raise ValueError('Setup is already running.')
            if not platform_status()['managed_setup']:
                raise ValueError('Verified preparation needs the standard SteamOS x86-64 Python 3.14 environment.')
            self.process=subprocess.Popen(['/usr/bin/python3','-IB',str(Path(__file__).resolve()),'--stage-liquidctl'],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                env=dict(HOME=str(Path.home()),PATH='/usr/bin:/bin',LANG='C.UTF-8'),
                start_new_session=True)
            self.phase='starting'
            self.attempt=attempt or secrets.token_hex(16)
            self.thread=threading.Thread(target=self._watch,args=(self.process,),name='private-driver-setup',daemon=True)
            self.thread.start()
            return self.state()

    def _watch(self,process):
        try:
            for line in process.stdout:
                if line.startswith(b'HARBOUR_SETUP '):
                    name=line[14:].strip().decode('ascii','ignore')
                    with self.lock:
                        if name in ('native','download','build','check') and self.phase!='cancelling':
                            self.phase=name
        except (ValueError,OSError):
            self.cancel()
        finally:
            result=process.wait()
            with self.lock:
                process.stdout.close()
                if not process.stdin.closed:process.stdin.close()
                self.phase='complete' if result==0 else 'cancelled' if self.phase=='cancelling' or result==2 else 'failed'
                self.process=None

    def cancel(self,attempt=None):
        with self.lock:
            if attempt is not None and self.attempt!=attempt:
                raise ValueError('Driver preparation changed. Review the current task before cancelling.')
            if self.process and not self.process.stdin.closed:
                self.phase='cancelling'
                self.process.stdin.close()
            return self.state()


if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--import-approved-image':
    if not sys.flags.isolated:raise SystemExit('Use the OpenRGB setup dialog.')
    try:
        import_approved_image(Path.home()/'.local/share/nzxt-rgb-controller',sys.argv[2])
    except ValueError as exc:
        raise SystemExit(str(exc))
    except OSError:
        raise SystemExit('Could not import this AppImage. Check free space and local access.')
    raise SystemExit(0)


if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--prepare-optional':
    kind=sys.argv[2]
    if not sys.flags.isolated or kind not in OPTIONAL_ENVS:
        raise SystemExit('Choose a supported optional component in isolated mode.')
    try:
        print(_prepare_optional(Path.home()/'.local/share/nzxt-rgb-controller'/OPTIONAL_ENVS[kind],kind,print))
    except ValueError as exc:
        raise SystemExit(str(exc))
    except (OSError,subprocess.SubprocessError):
        raise SystemExit('Optional setup failed. Check free space and access, then retry from your desktop account.')
    raise SystemExit(0)

if __name__=='__main__' and sys.argv[1:]==['--stage-liquidctl']:
    try:
        if not sys.flags.isolated or not platform_status()['managed_setup']:
            raise ValueError('Unsupported Python or platform.')
        setup_liquidctl(Path.home()/'.local/share/nzxt-rgb-controller',stage=True,progress=_driver_phase)
    except InterruptedError:
        raise SystemExit(2)
    except Exception:
        raise SystemExit(1)
    raise SystemExit(0)

if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--check-smbus':
    report=check_smbus(sys.argv[2],verify_binary=True)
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
