#!/usr/bin/env python3
"""Local, per-user app-file maintenance. Never changes firmware, drivers or permissions."""
import argparse, ast, fcntl, hashlib, json, os, re, shutil, subprocess, tempfile, time
from pathlib import Path

# Fixed allowlist: never copy arbitrary executable files from a snapshot.
FILES = tuple('desktop_preferences.py driver_setup.py game_profiles.py gpu_cooling.py desktop_window.py install-window.sh lcd_repair.py controller.py cooling_tools.py portable.py external_rgb.py hardware_inventory.py hardware_capabilities.py cooler_adapters.py system_monitor.py reliability.py beta_features.py storage_health.py storage_history.py BETA_TESTING.md managed_rgb.py rgb_install.py rgb_sdk.py openrgb_setup.sh setup.sh interface.html README.md icon.svg'.split())
EXTRAS = ('maintenance.py','app_updates.py','github_releases.py','update_package.py','ram_access.py','RELEASE_READINESS.md','COMPATIBILITY.md','PRIVACY.md','BUG_REPORT.md','THIRD_PARTY.md','permanent-gpu-auth.sh')
INTERRUPTED = '.system-harbour-update-pending'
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


def _unique_fields(pairs):
    # This maintenance script survives CLI rollbacks to beta.38 and beta.39.
    # Their game_profiles modules do not include a duplicate-key check.
    data={}
    for key,value in pairs:
        if key in data:
            raise ValueError('Duplicate settings field.')
        data[key]=value
    return data


def _rollback_json(path,limit):
    if not regular(path) or path.stat().st_size>limit:
        raise ValueError('Unsafe settings file.')
    return json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=_unique_fields)


def _snapshot_version(source):
    # The beta.38 verifier requires an explicit version and returns None.
    # Both verifier generations check the header and both source constants.
    from update_package import _check_version
    files={n:(source/n).read_bytes() for n in ('cooler_adapters.py','reliability.py','interface.html')}
    header=re.findall(r'<div class="eyebrow">LINUX HARDWARE MANAGEMENT · V([^<]+)</div>',
                      files['interface.html'].decode('utf-8'))
    if len(header)!=1:
        raise ValueError('Snapshot version is unavailable.')
    _check_version(files,header[0])
    return header[0]


def check_profile_compatibility(config, version):
    """Never hand new targeting rules to an older writer that ignores them."""
    match=re.fullmatch(r'1\.9\.0-beta\.([0-9]{1,9})',version or '')
    current=paths()[0]/'liquidctl-envs'/'current'
    if (current.is_symlink() or current.exists()) and (not match or int(match[1])<44) and not re.fullmatch(r'1\.9\.0(?:-rc\.[0-9]+)?',version or ''):
        raise ValueError('Older builds cannot select the managed liquidctl environment. Review the previous driver before using setup.sh previous.')
    # A missing version (legacy CLI snapshot) must receive the strictest checks.
    if (match and int(match[1])>=42) or re.fullmatch(r'1\.9\.0(?:-rc\.[0-9]+)?',version or ''):
        return
    build=int(match[1]) if match else 0
    # Older releases always keep 60 drive snapshots. Do not silently undo
    # an explicit reduction or an opt-out, even for a beta.41 rollback.
    limit=config/'storage-limit.json'
    if limit.exists() or limit.is_symlink():
        try:
            retained=_rollback_json(limit,32)
        except (ValueError,OSError,RecursionError):
            retained=None
        if type(retained) is not int or retained!=60:
            raise ValueError('This version always keeps 60 storage snapshots. Choose beta.42 or later to preserve your storage history limit.')
    if build>=41: return
    startup=config/'startup-profile.json'
    if build<40 and (startup.exists() or startup.is_symlink()):
        try:
            settings=_rollback_json(startup,4096)
            if (not isinstance(settings,dict) or type(settings.get('enabled')) is not bool
                    or type(settings.get('desktop',False)) is not bool
                    or not isinstance(settings.get('name'),str) or not 0<len(settings['name'])<=60):
                raise ValueError()
        except (ValueError,TypeError,OSError,RecursionError):
            raise ValueError('Save a valid startup profile preference before rolling back.') from None
        if settings['enabled'] and settings.get('desktop'):
            raise ValueError('Disable Use desktop profile on launch or disable the startup profile before rolling back.')
    for file in ('game-profiles.json','pending-restore.json'):
        path=config/file
        if not path.is_symlink() and not path.exists():
            continue
        try:
            from game_profiles import GameProfiles
            data=_rollback_json(path,(70 if file=='pending-restore.json' else 64)*1024*1024)
            if file=='pending-restore.json':
                data=data['profiles']
            GameProfiles.validate(data)
        except (ValueError,KeyError,TypeError,AttributeError,ImportError,OSError,RecursionError):
            raise ValueError('Recover unreadable profiles before rolling back.') from None
        if build<40 and any(p.get('individualLighting') for p in data['profiles'].values()):
            raise ValueError('This version cannot preserve individual lighting. Back up and restore compatible profiles before rollback.')
        if any(data.get(k) for k in ('foreground_only','auto_static','foregroundOnly')):
            raise ValueError('Disable foreground-only detection and automatic picture recall before rollback.')
        if build<39 and (data.get('auto_display') or data.get('auto_brightness') or any(
                p.get('displayEnabled') is False or p.get('brightnessEnabled') is False
                for p in data['profiles'].values())):
            raise ValueError('This version cannot preserve the saved Kraken screen choices. Restore compatible profiles before rollback.')


def rollback(dest,config,name):
    if not SNAPSHOT_NAME.fullmatch(name): raise ValueError('Choose a listed snapshot name.')
    source=folder(config/'app-rollbacks')/name
    if source.is_symlink(): raise ValueError('Invalid snapshot.')
    manifest=validate(source)
    if 'update_package.py' in manifest:
        version=_snapshot_version(source)
    else:
        version=None
    check_profile_compatibility(config,version)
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


def recover_update(dest, config):
    """Called only while holding the installer lock after cooling checks."""
    pending = dest / INTERRUPTED
    if dest.is_symlink() or not regular(pending) or pending.stat().st_size > 128:
        raise ValueError('No recoverable update marker. Use a trusted installer.')
    name = pending.read_text('ascii').strip()
    if not SNAPSHOT_NAME.fullmatch(name):
        raise ValueError('Invalid recovery marker.')
    source = folder(config/'app-rollbacks')/name
    manifest = validate(source)
    if set(manifest) != set(FILES + EXTRAS):
        raise ValueError('Incomplete recovery snapshot.')
    for filename in (*[n for n in manifest if n != 'controller.py'], 'controller.py'):
        atomic_copy(source/filename, dest/filename)
    if any(digest(dest/n) != expected for n, expected in manifest.items()):
        raise ValueError('Reinstall from a trusted package.')
    pending.unlink()


def require_revoked_gpu():
    if Path('/var/lib/system-harbour-gpu/gpu_cooling.py').exists() or Path('/etc/systemd/system/system-harbour-gpu.socket').exists():
        raise ValueError('Revoke permanent GPU authorisation before rollback or uninstall.')


def require_idle():
    require_revoked_gpu()
    if not Path('/run/systemd/system').is_dir(): return
    result=subprocess.run(['/usr/bin/systemctl','show','nzxt-gpu-cooling-session.service','--property=ActiveState','--value'],capture_output=True,text=True,timeout=8)
    if result.stdout.strip() not in ('inactive','failed'): raise ValueError('Background GPU service active or unverified. Stop it and verify factory cooling first.')


def uninstall(dest,config,bin_dir,apps):
    require_revoked_gpu()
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
    parser.add_argument('operation',choices=('list','snapshot','rollback','uninstall','recover'))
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
            if args.operation=='recover':
                recover_update(dest,config)
                print('Previous installation restored. Profiles retained.')
            elif (dest/INTERRUPTED).exists() or (dest/INTERRUPTED).is_symlink():
                raise ValueError('An interrupted update needs recovery or a manual reinstall first.')
            elif args.operation=='rollback':
                if not (bin_dir/'nzxt-rgb-controller').is_file(): raise ValueError('Application is not installed. Reinstall from the desired package instead.')
                rollback(dest,config,args.snapshot_name or '');print('Application files restored. Profiles retained; review before applying.')
            else:
                uninstall(dest,config,bin_dir,apps);print('Application removed. Profiles, snapshots, maintenance tool and optional dependencies retained.')
    except (OSError,ValueError,TypeError,SyntaxError,subprocess.SubprocessError) as e: parser.exit(1,'Maintenance refused: '+str(e)+'\n')

if __name__=='__main__': main()
