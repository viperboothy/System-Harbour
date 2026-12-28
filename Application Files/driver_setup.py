"""Opt-in SteamOS module configuration; no bootloader/initramfs edits."""
import json, os, re, shutil, subprocess, sys, stat, time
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

def driver_status(conf=CONF, mask=MASK, boot_info=Path('/proc/stat'), cmdline=Path('/proc/cmdline')):
    """Compare the live OverDrive bit with our saved option, without changing either."""
    managed=False
    try:
        enabled=bool(mask_value(mask.read_text()) & 0x4000)
    except (OSError,ValueError):
        enabled=None

    def report(state,message):
        return dict(state=state, managed=managed, overdrive=enabled, message=message)

    try:
        info=conf.lstat()
    except FileNotFoundError:
        info=None
    except OSError:
        return report('unknown','Could not inspect the saved AMD driver setting.')
    if info is not None:
        if not stat.S_ISREG(info.st_mode) or info.st_size>1024:
            return report('conflict','The AMD driver configuration is not a recognised System Harbour file.')
        try:
            text=conf.read_text()
        except (OSError,ValueError):
            return report('unknown','Could not read the saved AMD driver setting.')
        managed=owned(text)
        if not managed or not (mask_value(text.rsplit('=',1)[-1]) & 0x4000):
            return report('conflict','The AMD driver configuration differs from the expected System Harbour setting.')
    if enabled is True:
        return report('enabled','AMD OverDrive is enabled. Check the selected GPU for fan curve support.')
    if enabled is None:
        return report('unknown','Could not read the active AMD OverDrive setting.')
    try:
        if re.search(r'(?:^|\s)amdgpu\.ppfeaturemask=',cmdline.read_text()):
            return report('conflict','An existing boot parameter controls AMD OverDrive. Check GPU diagnostics before changing it.')
        if not managed:
            return report('unconfigured','AMD OverDrive is disabled. No System Harbour driver setting is saved.')
        boot=re.search(r'^btime[ \t]+([0-9]+)$',boot_info.read_text(),re.M)
        if boot:
            # /proc/stat records only whole seconds. Do not guess if the
            # timestamps overlap or the clock cannot establish their order.
            started=int(boot.group(1))
            saved=info.st_mtime
            now=time.time()
            if 0<started<=now and 0<saved<=now:
                if saved>=started+1:
                    return report('restart_required','The AMD setting was saved after startup. Restart SteamOS, then check GPU fan control again.')
                if saved<started:
                    return report('not_applied','AMD OverDrive is still disabled after restart. Review GPU diagnostics for driver loading issues.')
    except (OSError,ValueError):
        pass
    return report('unknown','AMD OverDrive is disabled. Could not verify whether the saved setting predates this boot.')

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
