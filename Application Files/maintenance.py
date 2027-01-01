#!/usr/bin/env python3
"""Local, per-user app-file maintenance. Never changes firmware, drivers or permissions."""
import argparse, ast, fcntl, hashlib, json, os, re, shutil, subprocess, tempfile, time
import stat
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
    manifest=json.loads((p/'manifest.json').read_text(),object_pairs_hook=_unique_fields)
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
    if dest.is_symlink() or config.is_symlink(): raise ValueError('Refusing redirected application or configuration directory.')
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
        # A pending update or rollback may soon refer to this copy as its only recovery source.
        for name in (*manifest,'manifest.json'):
            with (stage/name).open('rb') as saved:os.fsync(saved.fileno())
        _sync_directory(stage)
        result=root/('snapshot-'+time.strftime('%Y%m%d-%H%M%S')+'-'+str(time.time_ns()))
        if result.exists() or result.is_symlink():raise ValueError('Snapshot already exists. Retry the operation.')
        stage.rename(result)
        _sync_directory(root)
    return result


def _sync_directory(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)


def atomic_copy(src,dst):
    if dst.is_symlink(): raise ValueError('Refusing symlink application file: '+dst.name)
    if not regular(src):raise ValueError('Snapshot file unavailable: '+src.name)
    fd,tmp=tempfile.mkstemp(prefix='.maintenance-',dir=dst.parent)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(src.read_bytes())
            out.flush()
            os.fchmod(out.fileno(),0o644)
            if dst.suffix=='.py' and dst.exists():
                new=os.fstat(out.fileno())
                if int(dst.stat().st_mtime)==int(new.st_mtime):
                    os.utime(out.fileno(),(new.st_atime,new.st_mtime+1))
            os.fsync(out.fileno())
        os.replace(tmp,dst)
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


# Shared by the controller and the standalone maintenance command. Keep the
# record readable even if an older snapshot has no recovery UI or GPU module.
RECOVERY_OPERATIONS=frozenset(('systemwide_start','static_hold','curve_hold','static_test',
                               'factory_reset','reset','minimum_reset','apply','minimum_pwm','zero_rpm'))


def read_gpu_reminder(path):
    try:
        info=path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=2048:
        raise ValueError('Unsafe cooling reminder.')
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as stream:
        if not os.path.samestat(info,os.fstat(stream.fileno())):
            raise ValueError('Cooling reminder changed.')
        raw=stream.read(2049)
    if len(raw)!=info.st_size or not os.path.samestat(info,path.lstat()):
        raise ValueError('Cooling reminder changed.')
    try:
        entry=json.loads(raw.decode(),object_pairs_hook=_unique_fields)
    except (ValueError,RecursionError):
        raise ValueError('Invalid cooling reminder.') from None
    if not (isinstance(entry,dict) and set(entry)=={'operation','revision','acknowledged','time'}
            and isinstance(entry['operation'],str) and entry['operation'] in RECOVERY_OPERATIONS
            and isinstance(entry['revision'],str) and re.fullmatch('[a-f0-9]{32}',entry['revision'])
            and type(entry['time']) is int and entry['time']>=0 and type(entry['acknowledged']) is bool):
        raise ValueError('Invalid cooling reminder.')
    return entry


def _check_reminders(config,*,can_display):
    try:
        for path in config.iterdir():
            if not path.match('gpu-recovery-*.json'):continue
            reminder=read_gpu_reminder(path)
            if reminder is None or (not can_display and not reminder['acknowledged']):
                raise ValueError()
    except FileNotFoundError:
        if not config.exists() and not config.is_symlink():return
        raise ValueError('GPU recovery information changed. Review cooling before continuing.') from None
    except (OSError,ValueError):
        raise ValueError('Review pending or unreadable GPU recovery in System Harbour before continuing.') from None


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


def _writer_level(version):
    """Last understood 1.9 beta feature boundary, independent of upgrade order.

    This CLI can outlive github_releases.py on rollback. Only the families
    listed here use the corresponding storage, profile and driver formats.
    A new writer format needs an explicit entry and compatibility tests.
    """
    if version is None:  # No update_package.py in a legacy CLI snapshot.
        return 0
    if isinstance(version, str):
        beta = re.fullmatch(r'1\.9\.0-beta\.([1-9][0-9]?)', version)
        if beta and int(beta[1]) <= 47:
            return min(44, int(beta[1]))
        if re.fullmatch(r'(?:1\.9\.0(?:-rc\.[1-9][0-9]{0,8})?|2\.0\.0(?:-(?:beta|rc)\.[1-9][0-9]{0,8})?)', version):
            return 44
        if re.fullmatch(r'1\.[0-8]\.(?:0|[1-9][0-9]{0,8})', version):
            return 0
    raise ValueError('Unknown snapshot format. Use a compatible known-good installer.')


def check_profile_compatibility(config, version):
    """Never hand new targeting rules to an older writer that ignores them."""
    build = _writer_level(version)
    if not (version or '').startswith('2.0.0'):
        # Before beta.40 the software cannot show a pending per-GPU warning.
        _check_reminders(config,can_display=build>=40)
        # Legacy launchers scan even with initialisation disabled. They also
        # silently default to enabled on malformed device startup preferences.
        path=config/'startup.json'
        options={}
        if path.exists() or path.is_symlink():
            try:
                options=_rollback_json(path,4096)
                if (not isinstance(options,dict) or set(options)-{'initialize','openrgb','lcd_repair'}
                        or any(type(v) is not bool for v in options.values())):
                    raise ValueError()
            except (ValueError,TypeError,OSError,RecursionError):
                raise ValueError('Recover unreadable device startup preferences before rollback.') from None
        pending=config/'setup-pending'
        if pending.exists() or pending.is_symlink():
            try:
                if (not regular(pending) or pending.stat().st_size!=2 or pending.read_bytes()!=b'1\n'
                        or not {'initialize','openrgb'}<=options.keys()
                        or _rollback_json(config/'controls.json',2*1024*1024).get('setupCompleted') is not True):
                    raise ValueError()
            except (ValueError,AttributeError,TypeError,OSError,RecursionError):
                raise ValueError('Finish or recover first-run setup before rolling back to a version without the startup pause.') from None
    current=paths()[0]/'liquidctl-envs'/'current'
    if build < 44 and (current.is_symlink() or current.exists()):
        raise ValueError('Older builds cannot select the managed liquidctl environment. Review the previous driver before using setup.sh previous.')
    # Older releases always keep 60 drive snapshots. Do not silently undo
    # an explicit reduction or an opt-out, even for a beta.41 rollback.
    limit=config/'storage-limit.json'
    if build < 42 and (limit.exists() or limit.is_symlink()):
        try:
            retained=_rollback_json(limit,32)
        except (ValueError,OSError,RecursionError):
            retained=None
        if type(retained) is not int or retained!=60:
            raise ValueError('This version always keeps 60 storage snapshots. Choose beta.42 or later to preserve your storage history limit.')
    startup=config/'startup-profile.json'
    if not (version or '').startswith('2.0.0') and (startup.exists() or startup.is_symlink()):
        try:
            settings=_rollback_json(startup,4096)
            if (not isinstance(settings,dict) or set(settings)-{'enabled','name','desktop'}
                    or type(settings.get('enabled')) is not bool
                    or type(settings.get('desktop',False)) is not bool
                    or not isinstance(settings.get('name'),str) or not 0<len(settings['name'])<=60):
                raise ValueError()
        except (ValueError,TypeError,OSError,RecursionError):
            raise ValueError('Save a valid startup profile preference before rolling back.') from None
        if build<40 and settings['enabled'] and settings.get('desktop'):
            raise ValueError('Disable Use desktop profile on launch or disable the startup profile before rolling back.')
    for file in ('game-profiles.json','pending-restore.json'):
        path=config/file
        if not path.is_symlink() and not path.exists():
            continue
        try:
            from game_profiles import GameProfiles
            data=_rollback_json(path,(70 if file=='pending-restore.json' else 64)*1024*1024)
            if file=='pending-restore.json':
                # Retain the earlier profile-only guard. A versioned backup
                # must be usable in live mode, including its control settings.
                if not isinstance(data,dict):raise ValueError('Invalid staged backup.')
                if set(data)!={'profiles'}:
                    supported=(1,2) if (version or '').startswith('2.0.0') else (1,)
                    if type(data.get('schema')) is not int or data['schema'] not in supported:
                        raise ValueError('Unsupported backup format.')
                    from reliability import validate_backup
                    validate_backup(data,False)
                # Check the original choices below, before backup normalisation
                # would turn off automatic picture or brightness recall.
                data=data['profiles']
            if 'schema' in data and (type(data['schema']) is not int or data['schema'] != 1):
                raise ValueError('Unsupported profile format.')
            GameProfiles.validate(data)
        except (ValueError,KeyError,TypeError,AttributeError,ImportError,OSError,RecursionError,OverflowError):
            raise ValueError('Recover unreadable profiles before rolling back.') from None
        if (not (version or '').startswith('2.0.0') and
                (data.get('automation') or any('presentation' in p for p in data['profiles'].values()))):
            raise ValueError('Remove 2.0 automation and display preferences or restore compatible profiles before rollback.')
        if build<40 and any(p.get('individualLighting') for p in data['profiles'].values()):
            raise ValueError('This version cannot preserve individual lighting. Back up and restore compatible profiles before rollback.')
        if build < 41 and any(data.get(k) for k in ('foreground_only','auto_static','foregroundOnly')):
            raise ValueError('Disable foreground-only detection and automatic picture recall before rollback.')
        if build<39 and (data.get('auto_display') or data.get('auto_brightness') or any(
                p.get('displayEnabled') is False or p.get('brightnessEnabled') is False
                for p in data['profiles'].values())):
            raise ValueError('This version cannot preserve the saved Kraken screen choices. Restore compatible profiles before rollback.')


def _mark_rollback(dest,previous):
    fd,tmp=tempfile.mkstemp(prefix='.rollback-',dir=dest)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as out:
            out.write(previous.name+'\n')
            out.flush()
            os.fsync(out.fileno())
        os.link(tmp,dest/INTERRUPTED,follow_symlinks=False)
        _sync_directory(dest)
    finally:Path(tmp).unlink(missing_ok=True)


def _copy_snapshot(source,dest,manifest,*,keep_maintenance=False):
    # Older launchers do not check the pending marker. While replacing those
    # files, leave no runnable entry point until the other files are checked.
    entry=dest/'controller.py'
    if regular(entry) and INTERRUPTED.encode() not in entry.read_bytes():
        entry.unlink()
        _sync_directory(dest)
    for name,expected in manifest.items():
        if name in ('controller.py','maintenance.py'):continue
        atomic_copy(source/name,dest/name)
        if digest(dest/name)!=expected:raise ValueError('Rollback copy verification failed: '+name)
    if LEGACY_BENCHMARK not in manifest:
        (dest/LEGACY_BENCHMARK).unlink(missing_ok=True)
    _sync_directory(dest)
    # An earlier maintenance command may not implement recover. Keep the
    # working command through the bulk copy, even if the manifest lists it first.
    if not keep_maintenance:
        atomic_copy(source/'maintenance.py',dest/'maintenance.py')
        if digest(dest/'maintenance.py')!=manifest['maintenance.py']:
            raise ValueError('Maintenance copy verification failed.')
        _sync_directory(dest)
    atomic_copy(source/'controller.py',entry)
    if digest(entry)!=manifest['controller.py']:raise ValueError('Controller copy verification failed.')
    _sync_directory(dest)


def rollback(dest,config,name):
    if not isinstance(name,str) or not SNAPSHOT_NAME.fullmatch(name):raise ValueError('Choose a listed snapshot name.')
    pending=dest/INTERRUPTED
    if pending.exists() or pending.is_symlink():
        raise ValueError('Recover the interrupted operation before rollback.')
    if config.is_symlink():raise ValueError('Refusing redirected configuration.')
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
    if not previous or not set(FILES+EXTRAS)<=set(read_manifest(previous)):
        raise ValueError('A complete installed version is required for safe rollback. Use the trusted installer.')
    _mark_rollback(dest,previous)
    try:
        _copy_snapshot(source,dest,manifest,keep_maintenance=True)
    except BaseException:
        # Failed recovery deliberately leaves the pointer for a later attempt.
        recover_update(dest,config)
        raise
    pending.unlink()
    _sync_directory(dest)
    return previous


def recover_update(dest, config):
    """Called only while holding the installer lock after cooling checks."""
    pending = dest / INTERRUPTED
    if config.is_symlink() or dest.is_symlink() or not regular(pending) or pending.stat().st_size > 128:
        raise ValueError('No recoverable update marker. Use a trusted installer.')
    name = pending.read_text('ascii').strip()
    if not SNAPSHOT_NAME.fullmatch(name):
        raise ValueError('Invalid recovery marker.')
    source = folder(config/'app-rollbacks')/name
    manifest = validate(source)
    if set(manifest)-{LEGACY_BENCHMARK} != set(FILES + EXTRAS):
        raise ValueError('Incomplete recovery snapshot.')
    if any((dest/n).is_symlink() for n in FILES+OPTIONAL_SNAPSHOT_FILES):
        raise ValueError('Application contains symlinks.')
    _copy_snapshot(source,dest,manifest)
    if any(digest(dest/n) != expected for n, expected in manifest.items()):
        raise ValueError('Reinstall from a trusted package.')
    pending.unlink()
    _sync_directory(dest)


def require_revoked_gpu():
    markers=(Path('/var/lib/system-harbour-gpu/gpu_cooling.py'),Path('/run/system-harbour-gpu.sock'),
             Path('/etc/systemd/system/system-harbour-gpu.socket'),Path('/etc/systemd/system/system-harbour-gpu@.service'))
    if any(p.exists() or p.is_symlink() for p in markers):
        raise ValueError('Revoke permanent GPU authorisation before rollback or uninstall.')


def require_idle():
    require_revoked_gpu()
    if not Path('/run/systemd/system').is_dir(): return
    result=subprocess.run(['/usr/bin/systemctl','show','nzxt-gpu-cooling-session.service','--property=ActiveState','--value'],capture_output=True,text=True,timeout=8)
    if result.returncode or result.stdout.strip()!='inactive':
        raise ValueError('Background GPU service active or unverified. Stop it and verify factory cooling first.')


def _reviewed_installation(dest,config,bin_dir,apps):
    """Limit a desktop confirmation to the files and instance that were reviewed."""
    marker=dest/INTERRUPTED
    if marker.is_symlink() or marker.exists():
        raise ValueError('Recover the interrupted installation before removal.')
    if any(p.is_symlink() for p in (dest,config,bin_dir,apps,config.parent/'autostart')):
        raise ValueError('Refusing redirected installation paths.')
    paths=[dest/name for name in FILES+EXTRAS]
    for path in (dest/LEGACY_BENCHMARK,bin_dir/'nzxt-rgb-controller',
                 apps/'nzxt-rgb-controller.desktop',config.parent/'autostart'/'nzxt-rgb-controller.desktop'):
        if path.is_symlink() or path.exists():paths.append(path)
    snapshot={}
    for path in paths:
        info=path.lstat()
        snapshot[path]=(info.st_dev,info.st_ino,info.st_ctime_ns,digest(path))
    return snapshot


def uninstall(dest,config,bin_dir,apps):
    require_revoked_gpu()
    if any(folder.is_symlink() for folder in (dest,config,bin_dir,apps,config.parent/'autostart')):
        raise ValueError('Refusing a redirected application or launcher directory.')
    _check_reminders(config,can_display=False)
    # Retain data, optional venvs, dependencies, and the maintenance command itself.
    for n in FILES+tuple(n for n in OPTIONAL_SNAPSHOT_FILES if n!='maintenance.py'):
        if (dest/n).is_symlink() or ((dest/n).exists() and not regular(dest/n)):
            raise ValueError('Refusing symlink or non-regular application file.')
    launcher=bin_dir/'nzxt-rgb-controller'; entry=apps/'nzxt-rgb-controller.desktop'; auto=config.parent/'autostart'/'nzxt-rgb-controller.desktop'
    for f in (launcher,entry,auto):
        if f.is_symlink() or (f.exists() and not regular(f)):
            raise ValueError('Refusing symlink or non-regular launcher or desktop entry.')
    if launcher.exists() and ('controller.py' not in launcher.read_text() or 'nzxt-rgb-controller' not in launcher.read_text()): raise ValueError('Unrecognised launcher.')
    if entry.exists() and 'Name=System Harbour' not in entry.read_text().splitlines(): raise ValueError('Unrecognised desktop entry.')
    if auto.exists() and 'X-NZXT-Controller-Managed=true' not in auto.read_text().splitlines(): raise ValueError('Autostart entry belongs to another configuration.')
    snapshot(dest,config)
    for n in FILES+tuple(n for n in OPTIONAL_SNAPSHOT_FILES if n!='maintenance.py'): (dest/n).unlink(missing_ok=True)
    for f in (launcher,entry,auto): f.unlink(missing_ok=True)


def review_removal():
    """Separate desktop process, so quitting the controller precedes all file changes."""
    dialog=['/usr/bin/kdialog','--title','Remove System Harbour']
    def show(option,message):
        return subprocess.run([*dialog,option,message],text=True,capture_output=True,check=False)
    try:
        dest,config,bin_dir,apps=paths()
        if (os.geteuid()==0 or dest.is_symlink() or config.is_symlink()
                or not regular(dest/'maintenance.py') or not regular(dest/'controller.py')
                or dest.resolve()!=Path(__file__).resolve().parent):
            raise ValueError('Open removal from the installed application as your desktop user.')
        require_revoked_gpu()
        reviewed=_reviewed_installation(dest,config,bin_dir,apps)
        result=show('--inputbox',
            'Keep this window open. Stop all tests and services, verify physical factory cooling, '
            'then quit System Harbour completely, including the tray.\n\n'
            'Removal snapshots the application and removes its managed files and launchers. '
            'Personal settings, backups, optional dependencies, permissions and the maintenance command stay. '
            'Cancel to keep the app.\n\n'
            'Only after checking cooling and quitting, type REMOVE to confirm.')
        if result.returncode or result.stdout.strip()!='REMOVE':return False
        lock_path=config/'desktop-instance.lock'
        if not regular(lock_path):raise ValueError('Application lock unavailable. Reopen the installed app first.')
        with os.fdopen(os.open(lock_path,os.O_RDWR|os.O_NOFOLLOW),'r+') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('The controller is still open. Quit fully before confirming.') from None
            require_idle()
            if (not regular(lock_path) or not os.path.samestat(os.fstat(lock.fileno()),lock_path.stat())
                    or reviewed!=_reviewed_installation(dest,config,bin_dir,apps)):
                raise ValueError('Installation changed or interrupted. Recover or repair it before removal.')
            uninstall(dest,config,bin_dir,apps)
        show('--msgbox','Application removed. Settings, snapshots, drivers and the maintenance command were kept.')
        return True
    except (OSError,ValueError,TypeError,AttributeError,SyntaxError,RecursionError,subprocess.SubprocessError) as exc:
        reason=str(exc) if type(exc) is ValueError else 'Check installation files and restore a known-good package if needed.'
        show('--error','Removal could not finish. '+reason)
        return False


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('list','snapshot','rollback','uninstall','recover','review-removal'))
    parser.add_argument('snapshot_name',nargs='?')
    parser.add_argument('--factory-cooling-verified',action='store_true',help='Confirm tests stopped, factory cooling verified, optional driver/OS changes reverted if needed, and app fully exited.')
    args=parser.parse_args();dest,config,bin_dir,apps=paths()
    try:
        if args.operation=='review-removal':
            review_removal();return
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
