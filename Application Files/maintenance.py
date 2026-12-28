#!/usr/bin/env python3
"""Local, per-user app-file maintenance. Never changes firmware, drivers or permissions."""
import argparse, ast, fcntl, hashlib, json, os, re, shutil, subprocess, tempfile, time
from pathlib import Path

# Fixed allowlist: never copy arbitrary executable files from a snapshot.
FILES = tuple('desktop_preferences.py driver_setup.py game_profiles.py gpu_cooling.py desktop_window.py install-window.sh lcd_repair.py controller.py cooling_tools.py portable.py external_rgb.py hardware_inventory.py hardware_capabilities.py cooler_adapters.py system_monitor.py reliability.py beta_features.py storage_health.py storage_history.py BETA_TESTING.md managed_rgb.py rgb_install.py rgb_sdk.py openrgb_setup.sh setup.sh interface.html README.md icon.svg'.split())
EXTRAS = ('maintenance.py','app_updates.py','github_releases.py','update_package.py','ram_access.py','RELEASE_READINESS.md','COMPATIBILITY.md','PRIVACY.md','BUG_REPORT.md','THIRD_PARTY.md','permanent-gpu-auth.sh')
LEGACY_BENCHMARK = 'benchmark_demo.py'
OPTIONAL_SNAPSHOT_FILES = EXTRAS + (LEGACY_BENCHMARK,)
SNAPSHOT_NAME = re.compile(r'snapshot-[0-9]{8}-[0-9]{6}-[0-9]{1,20}')


def paths():
    home=Path.home(); config=Path(os.environ.get('XDG_CONFIG_HOME',home/'.config'))/'nzxt-rgb-controller'
    return home/'.local/share/nzxt-rgb-controller',config,home/'.local/bin',Path(os.environ.get('XDG_DATA_HOME',home/'.local/share'))/'applications'


def regular(p):
    return not p.is_symlink() and p.is_file()


def folder(p):
    if p.is_symlink(): raise ValueError('Refusing symlink directory: '+p.name)
    p.mkdir(parents=True,exist_ok=True,mode=0o700)
    return p


def digest(p):
    if not regular(p) or not 0<p.stat().st_size<=16*1024*1024: raise ValueError('Invalid application file: '+p.name)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_manifest(p):
    if p.is_symlink() or not regular(p/'manifest.json') or (p/'manifest.json').stat().st_size>65536:
        raise ValueError('Snapshot manifest unavailable.')
    manifest=json.loads((p/'manifest.json').read_text())
    if not isinstance(manifest,dict) or not set(FILES)<=set(manifest) or not set(manifest)<=set(FILES+OPTIONAL_SNAPSHOT_FILES): raise ValueError('Invalid snapshot manifest.')
    if not all(type(value) is str and re.fullmatch('[0-9a-f]{64}',value) for value in manifest.values()):
        raise ValueError('Invalid snapshot checksum.')
    return manifest


def validate(p):
    manifest=read_manifest(p)
    for name,expected in manifest.items():
        f=p/name
        if digest(f)!=expected: raise ValueError('Snapshot integrity failure: '+name)
        if f.suffix=='.py': ast.parse(f.read_text(encoding='utf-8'),filename=name)
    return manifest


def snapshot(dest,config):
    if not (dest/'controller.py').exists(): return None
    if dest.is_symlink(): raise ValueError('Application directory is a symlink.')
    root=folder(config/'app-rollbacks')
    with tempfile.TemporaryDirectory(prefix='.staging-',dir=root) as tmp:
        stage=Path(tmp)/'snapshot';stage.mkdir(mode=0o700)
        manifest={}
        for name in FILES+OPTIONAL_SNAPSHOT_FILES:
            f=dest/name
            if name in OPTIONAL_SNAPSHOT_FILES and not f.exists(): continue
            manifest[name]=digest(f);shutil.copyfile(f,stage/name)
        (stage/'manifest.json').write_text(json.dumps(manifest,indent=2))
        validate(stage)
        result=root/('snapshot-'+time.strftime('%Y%m%d-%H%M%S')+'-'+str(time.time_ns()))
        stage.rename(result)
    return result


def atomic_copy(src,dst):
    if dst.is_symlink(): raise ValueError('Refusing symlink application file: '+dst.name)
    fd,tmp=tempfile.mkstemp(prefix='.maintenance-',dir=dst.parent)
    try:
        with os.fdopen(fd,'wb') as out: out.write(src.read_bytes());out.flush();os.fsync(out.fileno())
        os.chmod(tmp,0o644);os.replace(tmp,dst)
    finally: Path(tmp).unlink(missing_ok=True)


def rollback(dest,config,name):
    if not SNAPSHOT_NAME.fullmatch(name): raise ValueError('Choose a listed snapshot name.')
    source=folder(config/'app-rollbacks')/name
    if source.is_symlink(): raise ValueError('Invalid snapshot.')
    manifest=validate(source)
    # Keep the maintenance tool itself current, so recovery remains available.
    folder(dest)
    if any((dest/n).is_symlink() for n in FILES+OPTIONAL_SNAPSHOT_FILES): raise ValueError('Application contains symlinks.')
    previous=snapshot(dest,config)
    try:
        for n in manifest:
            if n not in ('maintenance.py', LEGACY_BENCHMARK):
                atomic_copy(source/n,dest/n)
        # A rollback to an older release can restore its benchmark.
        benchmark = dest/LEGACY_BENCHMARK
        if LEGACY_BENCHMARK in manifest:
            atomic_copy(source/LEGACY_BENCHMARK, benchmark)
        else:
            benchmark.unlink(missing_ok=True)
    except BaseException:
        if previous:
            for n in validate(previous):
                if n!='maintenance.py': atomic_copy(previous/n,dest/n)
        raise
    return previous


def require_revoked_gpu():
    if Path('/var/lib/system-harbour-gpu/gpu_cooling.py').exists() or Path('/etc/systemd/system/system-harbour-gpu.socket').exists():
        raise ValueError('Revoke permanent GPU authorisation before rollback or uninstall.')


def require_idle():
    require_revoked_gpu()
    if not Path('/run/systemd/system').is_dir(): return
    result=subprocess.run(['/usr/bin/systemctl','show','nzxt-gpu-cooling-session.service','--property=ActiveState','--value'],capture_output=True,text=True,timeout=8)
    if result.stdout.strip() not in ('inactive','failed'): raise ValueError('Background GPU service active or unverified. Stop it and verify factory cooling first.')


def uninstall(dest,config,bin_dir,apps):
    if Path('/var/lib/system-harbour-gpu/gpu_cooling.py').exists() or Path('/etc/systemd/system/system-harbour-gpu.socket').exists():
        raise ValueError('Revoke permanent GPU authorisation in Settings → Authorisation before uninstalling.')
    # Retain data, optional venvs, dependencies, and the maintenance command itself.
    for n in FILES+tuple(n for n in OPTIONAL_SNAPSHOT_FILES if n!='maintenance.py'):
        if (dest/n).is_symlink(): raise ValueError('Refusing symlink application file.')
    launcher=bin_dir/'nzxt-rgb-controller'; entry=apps/'nzxt-rgb-controller.desktop'; auto=config.parent/'autostart'/'nzxt-rgb-controller.desktop'
    for f in (launcher,entry,auto):
        if f.is_symlink(): raise ValueError('Refusing symlink launcher or desktop entry.')
    if launcher.exists() and ('controller.py' not in launcher.read_text() or 'nzxt-rgb-controller' not in launcher.read_text()): raise ValueError('Unrecognised launcher.')
    if entry.exists() and 'Name=System Harbour' not in entry.read_text().splitlines(): raise ValueError('Unrecognised desktop entry.')
    if auto.exists() and 'X-NZXT-Controller-Managed=true' not in auto.read_text().splitlines(): raise ValueError('Autostart entry belongs to another configuration.')
    snapshot(dest,config)
    for n in FILES+tuple(n for n in OPTIONAL_SNAPSHOT_FILES if n!='maintenance.py'): (dest/n).unlink(missing_ok=True)
    for f in (launcher,entry,auto): f.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('list','snapshot','rollback','uninstall'))
    parser.add_argument('snapshot_name',nargs='?')
    parser.add_argument('--factory-cooling-verified',action='store_true',help='Confirm tests stopped, factory cooling verified, optional driver/OS changes reverted if needed, and app fully exited.')
    args=parser.parse_args();dest,config,bin_dir,apps=paths()
    try:
        folder(config)
        if args.operation=='list':
            root=config/'app-rollbacks'
            if root.is_symlink(): raise ValueError('Invalid snapshot directory.')
            for p in sorted(root.glob('snapshot-*'),reverse=True):
                if not p.is_symlink() and p.is_dir():
                    try: validate(p);print(p.name)
                    except (ValueError,OSError,SyntaxError): print(p.name+' (invalid)')
            return
        if args.operation=='snapshot':
            # Installer already holds the instance lock; snapshot performs no live writes.
            result=snapshot(dest,config);print(result or 'Fresh installation: no snapshot needed.');return
        if not args.factory_cooling_verified: raise ValueError('Explicit factory-cooling verification required; see --help.')
        if (config/'desktop-instance.lock').is_symlink(): raise ValueError('Invalid lock file.')
        with (config/'desktop-instance.lock').open('a+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);require_idle()
            if args.operation=='rollback':
                if not (bin_dir/'nzxt-rgb-controller').is_file(): raise ValueError('Application is not installed. Reinstall from the desired package instead.')
                rollback(dest,config,args.snapshot_name or '');print('Application files restored. Profiles retained; review before applying.')
            else:
                uninstall(dest,config,bin_dir,apps);print('Application removed. Profiles, snapshots, maintenance tool and optional dependencies retained.')
    except (OSError,ValueError,TypeError,SyntaxError,subprocess.SubprocessError) as e: parser.exit(1,'Maintenance refused: '+str(e)+'\n')

if __name__=='__main__': main()
