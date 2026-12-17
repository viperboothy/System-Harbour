"""Opt-in SteamOS module configuration; no bootloader/initramfs edits."""
import json, os, re, shutil, subprocess, sys, stat
from pathlib import Path

CONF=Path('/etc/modprobe.d/99-nzxt-amdgpu-overdrive.conf')
MASK=Path('/sys/module/amdgpu/parameters/ppfeaturemask')
HEADER='# Managed by NZXT RGB Controller; remove to restore original module configuration.\n'

def mask_value(text):
    value=int(text.strip(),0)
    if not 0<=value<=0xffffffff: raise ValueError('Unexpected AMD feature mask.')
    return value

def owned(text):
    return bool(re.fullmatch(re.escape(HEADER)+r'options amdgpu ppfeaturemask=0x[0-9a-f]{1,8}\n',text))

def managed_status(path=CONF):
    try: return not path.is_symlink() and owned(path.read_text())
    except OSError: return False

def prepare(operation, conf=CONF, mask=MASK, os_release=Path('/etc/os-release'), cmdline=Path('/proc/cmdline'), runner=subprocess.run):
    if operation not in ('enable','restore'): raise ValueError('Unknown driver setup operation.')
    if conf.is_symlink(): raise ValueError('Configuration is a symlink; refusing to change it.')
    exists=conf.exists()
    if exists and (not conf.is_file() or not managed_status(conf)): raise ValueError('Existing configuration is not owned by this application.')
    if operation=='restore':
        if not exists: return {'ok':True,'message':'No application-created driver configuration to remove.'}
        conf.unlink(); return {'ok':True,'message':'Original module configuration restored. Restart to verify. Restore factory fan curve first if available.'}
    if not re.search(r'^ID=[\"\']?steamos[\"\']?\s*$',os_release.read_text(),re.M): raise ValueError('Automatic module setup is currently limited to SteamOS. No changes made.')
    current=mask_value(mask.read_text())
    if exists: return {'ok':True,'message':'Module option already prepared. Restart, or if already restarted, check diagnostics; early boot loading may require distribution-specific configuration.'}
    if current&0x4000: raise ValueError('OverDrive is already active; no driver change needed.')
    if re.search(r'(?:^|\s)amdgpu\.ppfeaturemask=',cmdline.read_text()): raise ValueError('An existing kernel boot parameter controls the feature mask. No changes made.')
    # Use system utilities only. Do not change an immutable root or regenerate boot images.
    modinfo=runner(['/usr/bin/modinfo','-F','filename','amdgpu'],capture_output=True,text=True,timeout=10)
    if modinfo.returncode or not re.search(r'\.ko(?:\.[a-z0-9]+)?\s*$',modinfo.stdout): raise ValueError('Cannot verify that AMDGPU is a loadable module.')
    modprobe=runner(['/usr/bin/modprobe','-c'],capture_output=True,text=True,timeout=15)
    if modprobe.returncode: raise ValueError('Cannot verify existing module options.')
    if re.search(r'^options\s+amdgpu\s+[^\n]*\bppfeaturemask\s*=',modprobe.stdout,re.M): raise ValueError('An existing module feature mask is configured. No changes made.')
    if not conf.parent.is_dir(): raise ValueError('System module configuration directory missing.')
    fd=os.open(conf,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
    try:
        with os.fdopen(fd,'w') as f:
            f.write(HEADER+f'options amdgpu ppfeaturemask=0x{current|0x4000:x}\n');f.flush();os.fsync(f.fileno())
    except BaseException:
        conf.unlink(missing_ok=True); raise
    return {'ok':True,'message':'Module option saved. Restart manually, then verify OverDrive and the fan curve. SteamOS may load AMDGPU before this option is available; boot images were not changed.'}

def request_setup(data,demo=False):
    if demo: raise ValueError('Driver setup disabled in demo mode.')
    if data.get('confirmed') is not True or data.get('operation') not in ('enable','restore'): raise ValueError('Explicit driver setup approval required.')
    pkexec=shutil.which('pkexec')
    if not pkexec or not Path('/usr/bin/python3').is_file(): raise ValueError('Administrator authorization unavailable.')
    code=Path(__file__).read_text()
    try: p=subprocess.run([pkexec,'/usr/bin/python3','-I','-c',code,data['operation']],capture_output=True,text=True,timeout=180)
    except subprocess.TimeoutExpired: raise ValueError('Administrator setup timed out. Check diagnostics before retrying.')
    if p.returncode: raise ValueError((p.stdout or p.stderr or 'Administrator approval cancelled.').strip()[:1200])
    return json.loads(p.stdout)

if __name__=='__main__':
    try: print(json.dumps(prepare(sys.argv[1])))
    except (ValueError,OSError,subprocess.SubprocessError) as e: print(str(e)); sys.exit(1)
