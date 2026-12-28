"""Install the official, pinned x86-64 AppImage without sudo or system changes."""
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
