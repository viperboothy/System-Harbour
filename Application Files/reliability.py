"""Local reliability tools and explicitly qualified startup of the existing GPU service."""
from contextlib import contextmanager
import fcntl
import json
import math
import os
import platform
import re
import shutil
import sys
import tempfile
import threading
import hashlib
import time
from pathlib import Path
from managed_rgb import ManagedRGB

VERSION='2.0.0-beta.1'
MAX_BACKUP=70*1024*1024


def finite(v):
    # json.loads also accepts integers too large for conversion to float.
    return type(v) in (int,float) and -sys.float_info.max<=v<=sys.float_info.max


def validation_summary(data):
    """Recompute evidence from samples; never grant cooling approval."""
    if not isinstance(data,dict): raise ValueError('Invalid recording.')
    rows=data.get('samples',[])
    if not isinstance(rows,list) or len(rows)>2400 or any(not isinstance(r,dict) for r in rows):
        raise ValueError('Invalid samples.')
    valid=[r for r in rows if finite(r.get('t'))]
    if any(b['t']<=a['t'] for a,b in zip(valid,valid[1:])): raise ValueError('Sample timestamps out of order.')
    if valid and not finite(valid[-1]['t']-valid[0]['t']):raise ValueError('Invalid sample duration.')
    limits={'cpu':90,'gpuHotspot':90,'gpuMemory':90,'liquid':40}
    stats={}; phases={'high_gpu_load':0,'other_load':0,'unobserved':0}
    for key,limit in limits.items():
        values=[r[key] for r in valid if finite(r.get(key)) and 0<=r[key]<=125]
        seconds=sum(b['t']-a['t'] for a,b in zip(valid,valid[1:]) if b['t']-a['t']<=12 and all(finite(r.get(key)) and limit<=r[key]<=125 for r in (a,b)))
        stats[key]={'count':len(values),'max':max(values) if values else None,'avg':round(sum(values)/len(values),2) if values else None,'test_limit':limit,'seconds_at_or_above':round(seconds,1),'result':'review' if values and max(values)>=limit else 'observed below test limit' if values else 'not measured'}
    for a,b in zip(valid,valid[1:]):
        dt=b['t']-a['t']
        if dt>12 or not all(finite(r.get('gpuLoad')) for r in (a,b)): phases['unobserved']+=dt
        elif min(a['gpuLoad'],b['gpuLoad'])>=90: phases['high_gpu_load']+=dt
        else: phases['other_load']+=dt
    return {'samples':len(valid),'coverage_seconds':round(sum(phases.values()),1),'phases_seconds':{k:round(v,1) for k,v in phases.items()},'thermal':stats,'custom_cooling_validated':False,'demo':data.get('demo') is True,'note':'Observational evidence only. Durations count adjacent samples above the threshold, not interpolated crossings. Not a hardware safety certificate.'}


def read_json(path,limit=MAX_BACKUP):
    from game_profiles import unique_keys
    return json.loads(_local_bytes(path,limit).decode('utf-8'),object_pairs_hook=unique_keys)


# Versioned presentation preferences live alongside the 1.9 stores. Keeping
# those stores byte-identical lets an older approved writer roll back safely.
DASHBOARD_WIDGETS = ('readings', 'history', 'controls', 'devices')
SETTINGS_SCHEMA = 2
SETTINGS_LIMIT = 2 * 1024 * 1024
SETTINGS_FILES = {
    'game-profiles.json': 64 * 1024 * 1024,
    'controls.json': SETTINGS_LIMIT, 'lcd-display.json': 8 * 1024 * 1024,
    'dashboard.json': 16384, 'dashboard-ui.json': 16384,
    'startup-profile.json': 4096, 'startup-gpu.json':16384, 'startup.json': 4096, 'desktop.json': 4096,
    'master-lighting.json': 4096, 'storage-limit.json': 32, 'workspace.json': SETTINGS_LIMIT,
}


def dashboard_defaults():
    return dict(order=list(DASHBOARD_WIDGETS), view='expanded', refresh=1000, minutes=15)


def validate_dashboard(value):
    if not isinstance(value, dict) or set(value) != set(dashboard_defaults()):
        raise ValueError('Invalid dashboard layout.')
    order = value['order']
    if (not isinstance(order, list) or len(order) != len(DASHBOARD_WIDGETS)
            or any(order.count(key) != 1 for key in DASHBOARD_WIDGETS)
            or value['view'] not in ('compact', 'expanded')
            or type(value['refresh']) is not int or value['refresh'] not in (1000, 2000, 5000)
            or type(value['minutes']) is not int or value['minutes'] not in (1, 5, 15, 60)):
        raise ValueError('Choose a supported layout, refresh rate and history range.')
    return dict(value, order=list(order))


def settings_validators():
    from cooling_tools import validate_cooling_workspace
    from beta_features import validate_lighting_workspace
    from game_profiles import validate_lcd_workspace
    return {'dashboard': validate_dashboard, 'cooling': validate_cooling_workspace,
            'display': validate_lcd_workspace,
            'lighting': validate_lighting_workspace}


def preset_exchange(request):
    """Validate in both directions. Imports return data for review, never apply it."""
    from beta_features import validate_light_preset
    from game_profiles import unique_keys
    from game_profiles import validate_lcd_layout
    validators={'lighting':validate_light_preset,'display':validate_lcd_layout}
    category=request.get('category')
    limits={'lighting':8192,'display':8192}
    if not isinstance(category,str) or category not in validators:
        raise ValueError('Unknown preset type.')
    if set(request)=={'operation','category','text'}:
        text=request['text']
        if not isinstance(text,str) or len(text.encode())>limits[category]:
            raise ValueError('Preset file exceeds its size limit.')
        try:
            data=json.loads(text,object_pairs_hook=unique_keys)
        except (ValueError,RecursionError):
            raise ValueError('Choose valid preset JSON without duplicate fields.') from None
        if (not isinstance(data,dict) or set(data)!={'schema','type','preset'}
                or type(data['schema']) is not int or data['schema']!=1 or data['type']!=category):
            raise ValueError('Unknown preset format or version.')
        preset=data['preset']
    elif set(request)=={'operation','category','preset'}:
        preset=request['preset']
    else:
        raise ValueError('Provide one preset or one file.')
    clean=validators[category](preset)
    serialized=json.dumps(dict(schema=1,type=category,preset=clean),allow_nan=False,ensure_ascii=False,indent=2)+'\n'
    if len(serialized.encode())>limits[category]:
        raise ValueError('Preset is too large.')
    return dict(preset=clean,text=serialized)


def validate_workspace(data):
    validators = settings_validators()
    if (not isinstance(data, dict) or set(data) - {'schema', 'dashboard', *validators}
            or type(data.get('schema')) is not int or data['schema'] != SETTINGS_SCHEMA
            or 'dashboard' not in data):
        raise ValueError('Unknown settings format. Keep the original and use a compatible version.')
    result = {'schema': SETTINGS_SCHEMA}
    for key, validate in validators.items():
        if key in data:
            result[key] = validate(data[key])
    if len(json.dumps(result, allow_nan=False).encode()) > SETTINGS_LIMIT // 2:
        raise ValueError('Settings are too large. Remove unused presets.')
    return result


def _local_bytes(path, limit):
    import stat
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise ValueError('Unsafe or oversized local settings file.')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        opened=os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev,opened.st_ino)!=(info.st_dev,info.st_ino):
            raise ValueError('Settings changed during backup. Reopen and try again.')
        data = stream.read(limit + 1)
    after = path.lstat()
    if (len(data) != info.st_size or
            (info.st_ino,info.st_dev,info.st_mtime_ns,info.st_ctime_ns) !=
            (after.st_ino,after.st_dev,after.st_mtime_ns,after.st_ctime_ns)):
        raise ValueError('Settings changed during backup. Reopen and try again.')
    return data


def _configuration_copy(config, demo, files):
    """Private local rescue copy only. Never an importable permission grant."""
    if not files:
        return
    import maintenance
    if not callable(getattr(maintenance,'_sync_directory',None)):
        raise ValueError('Repair the application from a verified package before migrating settings.')
    root = backup_folder(config,demo)
    with tempfile.TemporaryDirectory(dir=root, prefix='.copy-') as tmp:
        stage = Path(tmp)
        for name, content in files.items():
            with os.fdopen(os.open(stage / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as out:
                out.write(content)
                out.flush()
                os.fsync(out.fileno())
            if _local_bytes(stage/name,len(content))!=content:
                raise OSError('The settings recovery copy could not be verified.')
        maintenance._sync_directory(stage)
        stage.rename(root / ('settings-before-' + str(time.time_ns())))
        maintenance._sync_directory(root)
        maintenance._sync_directory(config)


def read_settings_files(config, demo, *, include_setup=False):
    files = {}
    limits = dict(SETTINGS_FILES)
    if not demo:
        limits['updates.json'] = 1024
        if include_setup:limits['setup-pending'] = 4096
    for name in config.glob(prefix(demo)+'lighting-*.json'):
        base = name.name.removeprefix(prefix(demo))
        if re.fullmatch('lighting-[a-f0-9]{16}\\.json',base):
            limits[base] = 65536
    for name, limit in limits.items():
        path = config / (prefix(demo)+name)
        if path.exists() or path.is_symlink():
            files[name] = _local_bytes(path,limit)
    return files


@contextmanager
def _settings_lock(config):
    """Serialise staging, restores and workspace changes, including across processes."""
    fd=os.open(config,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


class WorkspaceSettings:
    """No device commands. Older writers ignore the separate, additive store."""
    def __init__(self, config, demo):
        self.config = Path(config)
        self.demo = demo
        self.path = self.config / (prefix(demo)+'workspace.json')
        self.lock = threading.RLock()
        self.data = dict(schema=SETTINGS_SCHEMA,dashboard=dashboard_defaults())
        self.warning = ''
        self.revision = 0
        self.source = None
        self.fresh = False
        self.damaged = {}
        try:
            if self.config.is_symlink():
                raise ValueError('Settings must use a local directory.')
            self.config.mkdir(mode=0o700,parents=True,exist_ok=True)
            with self.directory_lock():
                self._check_preferences()
                if self.damaged:
                    self.warning=('Unreadable settings in '+', '.join(self.damaged)+'. Automatic startup is paused. '
                                  'Recover the affected preferences in General before restarting.')
                    return
                self._load()
        except (OSError,ValueError,TypeError,KeyError,RecursionError,AttributeError,OverflowError):
            self.warning = ('Settings could not be migrated. Automatic startup is paused. '
                            'Keep the original files and recover settings in General before restarting.')

    def directory_lock(self):
        return _settings_lock(self.config)

    def _check_preferences(self):
        """Check legacy settings on every open, including after migration or a rollback."""
        from game_profiles import unique_keys
        from portable import PortableController
        limits={name:SETTINGS_FILES[name] for name in ('startup.json','startup-profile.json','controls.json')}
        if not self.demo:limits['setup-pending']=4096
        for name,limit in limits.items():
            path=self.config/(prefix(self.demo)+name)
            if not path.exists() and not path.is_symlink():continue
            raw=_local_bytes(path,limit)
            try:
                if name=='setup-pending':
                    if raw!=b'1\n':raise ValueError('Invalid setup state.')
                    continue
                data=json.loads(raw.decode(),object_pairs_hook=unique_keys)
                if name=='controls.json':
                    PortableController.validate_control_preferences(data)
                elif name=='startup-profile.json':
                    _startup_choice(data)
                elif (not isinstance(data,dict) or set(data)-{'initialize','openrgb','lcd_repair'}
                        or any(type(v) is not bool for v in data.values())):
                    raise ValueError('Invalid startup preferences.')
            except (ValueError,TypeError,RecursionError,OverflowError):
                self.damaged[name]=raw

    def _repair_preferences(self):
        if not self.damaged:raise ValueError('No unreadable preferences found.')
        files=read_settings_files(self.config,self.demo,include_setup=True)
        if any(files.get(name)!=raw for name,raw in self.damaged.items()):
            raise ValueError('Preferences changed. Reopen System Harbour before recovering.')
        _configuration_copy(self.config,self.demo,files)
        if files!=read_settings_files(self.config,self.demo,include_setup=True):
            raise ValueError('Settings changed during recovery. Reopen System Harbour.')
        for name in self.damaged:
            path=self.config/(prefix(self.demo)+name)
            if name=='setup-pending':
                from desktop_preferences import atomic_text
                atomic_text(path,'1\n')
            else:
                value={'startup.json':{'initialize':False,'openrgb':False,'lcd_repair':False},
                       'startup-profile.json':{'enabled':False,'name':'Default'},
                       'controls.json':{'setupCompleted':False}}[name]
                ManagedRGB.atomic_json(path,value)
        self.damaged.clear()
        self.warning='Preferences recovered. Quit completely and reopen before changing settings.'
        self.revision+=1
        return self.state()

    def _load(self):
        from game_profiles import GameProfiles, unique_keys
        from portable import PortableController
        if self.path.exists() or self.path.is_symlink():
            self.source = _local_bytes(self.path,SETTINGS_LIMIT)
            raw = json.loads(self.source.decode(),object_pairs_hook=unique_keys)
            if not isinstance(raw,dict) or type(raw.get('schema')) is not int or raw['schema'] != 1:
                self.data = validate_workspace(raw)
                return
            if set(raw) != {'schema','dashboard'} or not isinstance(raw['dashboard'],dict):
                raise ValueError('Invalid legacy layout.')
            self.data['dashboard'] = validate_dashboard({**dashboard_defaults(), **raw['dashboard']})
        files = read_settings_files(self.config,self.demo)
        self.fresh = not files
        if self.fresh and not self.demo:
            # A new installation must not initialise hardware before the first
            # choice. Persist the pause across cancellation, crashes and restarts.
            pending=self.config/'setup-pending'
            if not pending.exists():
                with os.fdopen(os.open(pending,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600),'w') as marker:
                    marker.write('1\n')
                    marker.flush()
                    os.fsync(marker.fileno())
        if self.source is None:
            # Inherit the old presentation cadence. Hardware watchdogs retain
            # their own deadlines, even when a five-second redraw was chosen.
            if 'controls.json' in files:
                prefs = PortableController.validate_control_preferences(
                    json.loads(files['controls.json'].decode(),object_pairs_hook=unique_keys))
                rate = prefs.get('liveInterval')
                if rate in ('1000','2000','5000'):
                    self.data['dashboard']['refresh'] = int(rate)
            if 'game-profiles.json' in files:
                GameProfiles.validate(json.loads(files['game-profiles.json'].decode(),object_pairs_hook=unique_keys))
        _configuration_copy(self.config,self.demo,files)
        if files != read_settings_files(self.config,self.demo):
            raise ValueError('Configuration changed during migration.')
        self._write(self.data)

    def prepare_first_run(self,controller):
        if self.demo or self.warning:return
        pending=self.config/'setup-pending'
        try:
            start=controller.startup_path
            if start.is_symlink() or start.exists():
                raw=read_json(start,4096)
                if not isinstance(raw,dict) or any(
                    key in raw and type(raw[key]) is not bool for key in controller.startup_options
                ):
                    raise ValueError('Invalid startup preferences.')
            if not pending.exists() and not pending.is_symlink():return
            if _local_bytes(pending,8)!=b'1\n':raise ValueError('Invalid setup state.')
            if not start.exists():controller.save_startup({'initialize':False,'openrgb':False})
            if controller.control_preferences.get('setupCompleted') is True:
                pending.unlink()
                return
            controller.setup_pending=True
            controller.startup_done=controller.external_startup_done=True
            controller.startup_reports=[dict(ok=True,command='Welcome',
                output='Choose discovery in setup. Automatic device initialisation is paused.')]
        except (OSError,ValueError,TypeError,RecursionError):
            self.warning='Could not read first-run or startup settings. Keep the original files and review startup before continuing.'

    def rescue(self, desktop=None):
        """Capture settings before wizard changes. Never import an approval from a rescue copy."""
        def capture():
            files=read_settings_files(self.config,self.demo,include_setup=True)
            if not self.demo and desktop is not None:
                entry=desktop.login_copy()
                if entry is not None:files['login-entry.txt']=entry
            return files
        with self.lock,self.directory_lock():
            if self.warning:raise ValueError(self.warning)
            files=capture()
            _configuration_copy(self.config,self.demo,files)
            if files!=capture():
                raise ValueError('Settings changed during backup. Review them before continuing.')
        return {'saved':True}

    def _write(self, value):
        checked = validate_workspace(value)
        if self.path.is_symlink():
            raise ValueError('Refusing redirected settings.')
        current = _local_bytes(self.path,SETTINGS_LIMIT) if self.path.exists() else None
        if current != self.source:
            raise ValueError('Local settings changed. Reopen the application before saving.')
        from desktop_preferences import atomic_text
        text = json.dumps(checked,allow_nan=False,separators=(',',':'))+'\n'
        atomic_text(self.path,text)
        self.source = text.encode()
        self.data = checked

    def state(self):
        from copy import deepcopy
        with self.lock:
            return dict(settings=deepcopy(self.data),revision=self.revision,warning=self.warning,
                        fresh=self.fresh,damaged=list(self.damaged))

    def change(self, request):
        with self.lock,self.directory_lock():
            if (type(request.get('revision')) is not int or request['revision'] != self.revision):
                raise ValueError('Settings changed. Refresh before saving.')
            if request.get('operation')=='settings_repair':
                if set(request)!={'operation','revision','confirmed'} or request['confirmed'] is not True:
                    raise ValueError('Confirm recovery of unreadable preferences.')
                return self._repair_preferences()
            if self.damaged:raise ValueError(self.warning)
            if request.get('operation') == 'settings_defaults':
                if set(request) != {'operation','revision','confirmed'} or request['confirmed'] is not True:
                    raise ValueError('Confirm restoring workspace defaults.')
                if self.path.is_symlink():
                    raise ValueError('Refusing redirected settings.')
                files = read_settings_files(self.config,self.demo)
                _configuration_copy(self.config,self.demo,files)
                new = dict(schema=SETTINGS_SCHEMA,dashboard=dashboard_defaults())
            else:
                section = request.get('section')
                if self.warning:
                    raise ValueError(self.warning)
                if (set(request) != {'operation','revision','section','value'} or
                        request['operation'] != 'settings_save' or section not in settings_validators()):
                    raise ValueError('Choose one settings section.')
                new = {**self.data,section:request['value']}
            self._write(new)
            self.revision += 1
            return self.state()


def history(config,demo):
    import heapq
    import stat
    folder=Path(config)/('demo-session-reports' if demo else 'session-reports')
    out=[]
    if Path(config).is_symlink() or folder.is_symlink() or not folder.is_dir():return out
    def candidates():
        try:
            for path in folder.glob('system-harbour-session-*.json'):
                try:info=path.lstat()
                except OSError:continue
                if stat.S_ISREG(info.st_mode) and 0<info.st_size<=6*1024*1024:
                    yield info.st_mtime_ns,path
        except OSError:return
    for _,path in heapq.nlargest(30,candidates()):
        try:
            d=read_json(path,6*1024*1024)
            if type(d.get('schema')) is not int or d['schema']!=1 or d.get('demo') is not demo:continue
            row={'file':path.name,'title':str(d.get('title','Recording'))[:100],
                 'started':d.get('started'),'gpu':d.get('gpuPCI'),'identity':d.get('identity'),
                 'summary':validation_summary(d)}
            json.dumps(row,allow_nan=False)
            out.append(row)
        except (OSError,ValueError,TypeError,AttributeError,RecursionError,OverflowError):continue
    return out


def prefix(demo): return 'demo-' if demo else ''


def clean_preferences(d):
    from portable import PortableController
    d=PortableController.validate_control_preferences(d)
    # Imported drafts cannot confer approvals or enable startup actions.
    return {k:v for k,v in d.items() if k not in ('authorisationDraft','rememberAuthorisationSelections','gpuRememberAdmin','gpuAutoSave','rememberLCD','extAutoConfig','extReadRam','gpuDraft','setupCompleted','masterRadiatorStop','gpuSafetyAdvisories')}


def validate_backup(d,demo):
    from game_profiles import GameProfiles
    fields={'schema','demo','profiles','controls'}
    if not isinstance(d,dict) or type(d.get('schema')) is not int or d['schema'] not in (1,2):
        raise ValueError('Unsupported backup format.')
    if d['schema']==2:fields.add('workspace')
    if set(d)!=fields or d['demo'] is not demo:raise ValueError('Invalid backup or wrong simulation mode.')
    profiles=GameProfiles.validate(d['profiles']); profiles['enabled']=False
    profiles['auto_static']=profiles['auto_display']=profiles['auto_brightness']=False
    result=dict(schema=d['schema'],demo=demo,profiles=profiles,controls=clean_preferences(d['controls']))
    if d['schema']==2:result['workspace']=validate_workspace(d['workspace'])
    # Check the size of each file after normalisation, including whitespace.
    for k,name in (('profiles','game-profiles.json'),('controls','controls.json'),('workspace','workspace.json')):
        if k in result and len(json.dumps(result[k],indent=2,allow_nan=False))+1>SETTINGS_FILES[name]:
            raise ValueError('A backup component exceeds its local storage limit.')
    if len(json.dumps(result,indent=2,allow_nan=False))+1>MAX_BACKUP:raise ValueError('Backup too large.')
    return result


def backup_folder(config,demo):
    p=Path(config)/(prefix(demo)+'backups')
    if p.is_symlink(): raise ValueError('Backup folder is a symlink; use a local directory.')
    p.mkdir(mode=0o700,parents=True,exist_ok=True); return p


def write_backup(config,demo,profiles,controls,*,include_workspace=True):
    record=dict(schema=1,demo=demo,profiles=profiles,controls=controls)
    workspace=Path(config)/(prefix(demo)+'workspace.json')
    if include_workspace and (workspace.exists() or workspace.is_symlink()):
        record.update(schema=2,workspace=read_json(workspace,SETTINGS_LIMIT))
    d=validate_backup(record,demo)
    payload=json.dumps(d,allow_nan=False,indent=2)
    if len(payload.encode())>MAX_BACKUP: raise ValueError('Backup too large.')
    fd,name=tempfile.mkstemp(prefix='system-harbour-backup-',suffix='.json',dir=backup_folder(config,demo))
    try:
        with os.fdopen(fd,'w') as f: f.write(payload); f.flush(); os.fsync(f.fileno())
    except BaseException:
        Path(name).unlink(missing_ok=True); raise
    return Path(name)


def _verify_json_file(path,value,limit):
    # Compare the exact private JSON representation. Coercive Python equality
    # would accept a number in place of an explicitly chosen boolean.
    expected=(json.dumps(value,indent=2,allow_nan=False)+'\n').encode()
    try:
        if _local_bytes(path,limit)==expected:return
    except ValueError:
        pass
    raise OSError('Could not verify the saved settings. Keep the recovery copy.')


def stage_backup(config,demo,d):
    data=validate_backup(d,demo)
    config=Path(config)
    p=config/(prefix(demo)+'pending-restore.json')
    with _settings_lock(config) as fd:
        previous=None
        if p.exists() or p.is_symlink():
            previous=_local_bytes(p,MAX_BACKUP)
            _configuration_copy(config,demo,{'pending-restore.json':previous})
            if previous!=_local_bytes(p,MAX_BACKUP):
                raise ValueError('Staged backup changed. Review it before replacing it.')
        try:
            ManagedRGB.atomic_json(p,data)
            _verify_json_file(p,data,MAX_BACKUP)
            os.fsync(fd)
        except OSError:
            _restore_bytes(p,previous)
            os.fsync(fd)
            raise
    return p


def stage_backup_text(config,demo,text):
    from game_profiles import unique_keys
    if not isinstance(text,str) or len(text.encode())>6*1024*1024:
        raise ValueError('Choose a JSON file of at most 6 MiB or restore from local backups.')
    try:
        record=json.loads(text,object_pairs_hook=unique_keys)
    except (ValueError,RecursionError):
        raise ValueError('Invalid backup. Use complete JSON without duplicate fields.') from None
    return stage_backup(config,demo,record)


def archive_original(path,demo):
    """Make a private, byte-for-byte rescue copy outside the restore picker."""
    from game_profiles import store_identity
    before=store_identity(path)
    if before is None: raise ValueError('Profile file no longer exists.')
    fd,name=tempfile.mkstemp(prefix='original-profiles-',suffix='.json',dir=backup_folder(path.parent,demo))
    try:
        with os.fdopen(fd,'wb') as out,os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW),'rb') as source:
            shutil.copyfileobj(source,out)
            out.flush(); os.fsync(out.fileno())
        if before!=store_identity(path): raise ValueError('Profile file changed during recovery.')
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
    return Path(name)


def _restore_bytes(path,original):
    """Only undo writes to named configuration files from this restore."""
    if original is None:
        path.unlink(missing_ok=True)
        return
    fd,tmp=tempfile.mkstemp(prefix='.restore-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def apply_pending(config,demo):
    """Before loading controllers: validate all, back up previous files, roll back on error."""
    config=Path(config); p=config/(prefix(demo)+'pending-restore.json')
    if p.is_symlink(): raise ValueError('Restore file must be local.')
    if not p.exists(): return ''
    with _settings_lock(config) as fd:
        if not p.exists() and not p.is_symlink():return ''
        return _apply_pending_locked(config,demo,p,fd)


def _apply_pending_locked(config,demo,p,fd):
    from game_profiles import default_profile, GameProfiles, unique_keys
    pending=_local_bytes(p,MAX_BACKUP)
    d=validate_backup(json.loads(pending.decode(),object_pairs_hook=unique_keys),demo)
    names={'profiles':'game-profiles.json','controls':'controls.json',
           'startup':'startup-profile.json','gpu':'startup-gpu.json'}
    if 'workspace' in d:names['workspace']='workspace.json'
    paths={k:config/(prefix(demo)+v) for k,v in names.items()}
    def contents(key):
        path=paths[key]
        if path.exists() or path.is_symlink():return _local_bytes(path,SETTINGS_FILES[names[key]])
        return None
    old={key:contents(key) for key in paths}
    safe_profiles={'profiles':{'Default':default_profile()},'games':{},'applications':{},
                   'desktop':'Default','enabled':False}
    controls={}
    damaged=None
    workspace_ok=False
    invalid=(ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError)
    # A damaged original is kept as bytes, never treated as a source of approvals.
    if old['profiles'] is not None:
        try:safe_profiles=GameProfiles.validate(json.loads(old['profiles'].decode(),object_pairs_hook=unique_keys))
        except invalid:damaged=archive_original(paths['profiles'],demo)
    if old['controls'] is not None:
        try:controls=clean_preferences(json.loads(old['controls'].decode(),object_pairs_hook=unique_keys))
        except invalid:pass
    if old.get('workspace') is not None:
        try:
            validate_workspace(json.loads(old['workspace'].decode(),object_pairs_hook=unique_keys))
            workspace_ok=True
        except invalid:pass
    _configuration_copy(config,demo,{names[k]:raw for k,raw in old.items() if raw is not None})
    previous=write_backup(config,demo,safe_profiles,controls,include_workspace=workspace_ok)
    if pending!=_local_bytes(p,MAX_BACKUP) or any(contents(k)!=raw for k,raw in old.items()):
        raise ValueError('Settings changed during restore. Review your files and reopen.')
    changed=[]
    disabled={'enabled':False,'name':'Default'}
    def verify_startup():
        _verify_json_file(paths['startup'],disabled,SETTINGS_FILES[names['startup']])
        if contents('gpu') is not None:raise OSError('Could not disable startup cooling.')
    try:
        # Disable startup before switching identities. On interruption the
        # pending backup is fully revalidated at the next launch.
        changed.append('startup')
        ManagedRGB.atomic_json(paths['startup'],disabled)
        changed.append('gpu')
        paths['gpu'].unlink(missing_ok=True)
        os.fsync(fd)
        verify_startup()
        for k in ('profiles','controls','workspace'):
            if k in paths:
                changed.append(k)
                ManagedRGB.atomic_json(paths[k],d[k])
        os.fsync(fd)
        verify_startup()
        for k in ('profiles','controls','workspace'):
            if k in paths:_verify_json_file(paths[k],d[k],SETTINGS_FILES[names[k]])
        if pending!=_local_bytes(p,MAX_BACKUP):
            raise ValueError('Staged backup changed during restore. Review it before reopening.')
        p.unlink()
    except (OSError,ValueError):
        # A write can fail after replacement. Do not re-enable startup until
        # the original profiles have been restored, checked and synced.
        for key in reversed(changed):
            if key in ('gpu','startup'):os.fsync(fd)
            if contents(key)!=old[key]:
                _restore_bytes(paths[key],old[key])
                if contents(key)!=old[key]:raise OSError('Keep the recovery copy and review settings.')
        os.fsync(fd)
        raise
    os.fsync(fd)
    return ('Backup restored. Previous configuration saved to '+previous.name+'. '+
            ('Damaged profiles retained as '+damaged.name+'. ' if damaged else '')+
            'Automation and approvals require reconfiguration.')


def _startup_choice(d):
    # A malformed Desktop switch must never fall back to applying a stale
    # named profile. Keep the original available for explicit recovery.
    if (not isinstance(d,dict) or set(d) not in ({'enabled','name'},{'enabled','name','desktop'})
            or type(d.get('desktop',False)) is not bool or type(d['enabled']) is not bool
            or not isinstance(d['name'],str) or not 0<len(d['name'])<=60):
        raise ValueError('Choose a saved profile.')
    return {'enabled':d['enabled'],'name':d['name'],**({'desktop':True} if d.get('desktop') else {})}


def startup_settings(config,demo):
    try:
        return _startup_choice(read_json(Path(config)/(prefix(demo)+'startup-profile.json'),4096))
    except (OSError,ValueError,TypeError,RecursionError):pass
    return {'enabled':False,'name':'Default'}


def save_startup(config,demo,d,profiles):
    _startup_choice(d)
    if d['name'] not in profiles:
        raise ValueError('Choose a saved profile.')
    ManagedRGB.atomic_json(Path(config)/(prefix(demo)+'startup-profile.json'),d); return d


def startup_lighting(server):
    """Resolve the startup preference exactly once after hardware preparation.

    Lighting follows the explicit LCD options. Cooling is only a dashboard selection.
    A startup selection occupies the initial desktop state; detected games or
    schedules may then switch normally and return to the configured desktop.
    """
    c=server.controller; p=server.profiles
    with p.apply_lock:
        if getattr(c,'setup_pending',False):
            return {'message':'Finish setup before automatic startup.','selected':False,'state':p.state()}
        if getattr(server,'startup_lighting_attempted',False):
            return {**getattr(server,'startup_profile_result',{'message':'Startup profile already checked.','selected':False}),'state':p.state()}
        d=startup_settings(c.config,c.demo)
        if d.get('desktop'): d['name']=p.data['desktop']
        if not (getattr(c,'startup_done',False) and getattr(c,'external_startup_done',False)):
            # Do not consume the one-time attempt when the hardware is not ready.
            return {'message':'Waiting for hardware startup before loading the startup profile.','pending':True,'selected':False}
        server.startup_lighting_attempted=True
        outcome={'message':'Startup profile disabled.','selected':False}
        try:
            if getattr(c,'startup_blocked',''):
                outcome={'message':c.startup_blocked,'selected':False,'ok':False}
            elif p.recovery:
                outcome={'message':p.status,'selected':False,'ok':False}
            elif d['enabled']:
                if d['name'] not in p.state()['profiles']:
                    outcome={'message':'Saved startup profile no longer exists. Choose another in Settings.','selected':False,'ok':False}
                else:
                    try:
                        result=p.apply(d['name'],automatic=True)
                        outcome={'message':'Startup profile '+d['name']+': '+result['state']['status'],
                                 'ok':result['ok'],'selected':True,'name':d['name']}
                    except (OSError,ValueError,RuntimeError) as e:
                        # Keep the requested dashboard selection without claiming
                        # that a failed lighting command or any fan command ran.
                        with p.lock:
                            p.active=d['name']; p.switch_revision+=1; p.lighting_dashboard=None
                            p.cooling_status='Cooling settings selected; fans unchanged.'
                            p.status='Startup lighting not applied: '+str(e)[:500]
                        outcome={'message':'Startup profile '+d['name']+' selected; lighting failed: '+str(e)[:500],
                                 'ok':False,'selected':True,'name':d['name']}
                    with p.lock:
                        if p.data['enabled']:
                            p.last='desktop'; p.candidate=None; p.samples=0
                            if d['name']!=p.data['desktop']:
                                p.status+=' Startup overrides '+p.data['desktop']+' until a game, application or schedule takes over.'
                                outcome['message']=p.status
            server.startup_profile_result=outcome
            return {**outcome,'state':p.state()}
        finally:
            with p.lock: p.startup_pending=False


def startup_gpu_signature(profile):
    # RGB or unrelated radiator edits do not invalidate a tested GPU curve.
    c=profile.get('cooling',{})
    values={'cooling':{k:c.get(k) for k in ('gpu','preset','gpuFloor')},
            'draft':profile.get('dashboardDraft',{}).get('gpuDraft')}
    return hashlib.sha256(json.dumps(values,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def startup_gpu_target(pci,profile):
    """Recalculate the same device-specific GPU editor plan used by the dashboard."""
    import gpu_cooling as gpu
    dev=gpu.amd_device(pci)
    identity={'pci':pci,'driver':'amdgpu','kernel':os.uname().release,
              **{k:gpu.read(dev/k) for k in ('vendor','device','subsystem_vendor','subsystem_device','revision','vbios_version')}}
    if not all(identity[k] for k in ('vendor','device','subsystem_vendor','subsystem_device')):
        raise ValueError('GPU identity incomplete.')
    row=next((r for r in gpu.gpus() if r['pci']==pci),None)
    if not row or not row.get('fan_control') or not row.get('fan_diagnostics',{}).get('zero_rpm_editable'):
        raise ValueError('Background GPU cooling requires a supported AMD curve and editable Zero RPM.')
    c=profile.get('cooling',{})
    if c.get('gpu') is not True: raise ValueError('The chosen startup profile does not include GPU cooling.')
    info=row['fan_control']; draft=profile.get('dashboardDraft',{}).get('gpuDraft')
    valid_draft=False
    if draft and draft.get('pci')==pci and draft.get('name')==row['name']:
        try: gpu.validate_curve(info,draft.get('points')); valid_draft=True
        except ValueError: pass
    if valid_draft:
        if draft.get('method')!='custom' or draft.get('zero') is not False:
            raise ValueError('Startup GPU cooling requires a temperature-dependent curve with Zero RPM off.')
        points=draft['points']
    else:
        preset=c.get('preset'); floor=c.get('gpuFloor')
        if preset not in ('quiet','balanced','performance','full'):
            raise ValueError('Choose Quiet, Balanced, Performance or Maximum with Zero RPM off.')
        if preset!='full' and floor is not None and (type(floor) is not int or not info['duty_min']<=floor<=100):
            raise ValueError('Saved minimum is outside the detected GPU driver range.')
        points=[[t,100 if preset=='full' else min(100,d+15) if preset=='performance' else max(30,info['duty_min'],d-8) if preset=='quiet' and t<65 else d] for t,d in info['suggested']]
        if preset!='full' and floor is not None:
            points=[[t,floor if i==0 else max(floor,d)] for i,(t,d) in enumerate(points)]
        gpu.validate_curve(info,points)
    spec={'points':points,'zero':False}
    gpu.validate_supervised_curve(gpu.read(gpu.curve_path(pci)),spec)
    return identity,spec


def startup_gpu_idle(obs):
    # Unknown load/thermal/response telemetry does not qualify for an automatic start.
    from gpu_cooling import MAX_IDLE_UTILIZATION
    if not isinstance(obs,dict): return False
    r,m,rpm=(obs.get(k) for k in ('pwm_raw','pwm_max','fan_rpm'))
    return (finite(obs.get('hotspot')) and 0<obs['hotspot']<70 and
            finite(obs.get('memory_temperature')) and 0<obs['memory_temperature']<90 and
            finite(obs.get('utilization')) and 0<=obs['utilization']<=MAX_IDLE_UTILIZATION and
            type(r) is int and type(m) is int and m>0 and 0<=r<=m and
            type(rpm) is int and rpm>=0)


class StartupGPU:
    """One explicit, device-bound opt-in; no boot service or authentication fallback."""
    def __init__(self,server,manual_launch):
        self.server=server; self.manual_launch=manual_launch
        self.c=server.controller; self.p=server.profiles
        self.path=Path(self.c.config)/(prefix(self.c.demo)+'startup-gpu.json')
        self.lock=threading.RLock()
        self.attempted=False; self.message='Not yet checked this launch.'

    def record(self):
        try:
            d=read_json(self.path,16384)
            if (isinstance(d,dict) and set(d)=={'schema','name','signature','identity','spec'}
                and type(d['schema']) is int and d['schema']==1
                and isinstance(d['name'],str) and 1<=len(d['name'])<=60
                and isinstance(d['signature'],str) and re.fullmatch('[0-9a-f]{64}',d['signature'])
                and isinstance(d['identity'],dict) and isinstance(d['identity'].get('pci'),str)
                and isinstance(d['spec'],dict) and set(d['spec'])=={'points','zero'} and d['spec']['zero'] is False
                and isinstance(d['spec']['points'],list) and d['spec']['points']
                and all(isinstance(p,list) and len(p)==2 and all(type(v) is int for v in p)
                        for p in d['spec']['points'])):
                return d
        except (OSError,ValueError,TypeError,RecursionError): pass
        return None

    def state(self):
        with self.lock:
            d=self.record()
            return {'enabled':bool(d) and not self.c.demo,'profile':d['name'] if d else '',
                    'pci':d['identity']['pci'] if d else '', 'message':self.message,
                    'attempted':self.attempted,'available':not self.c.demo}

    def profile(self):
        start=startup_settings(self.c.config,self.c.demo); state=self.p.state()
        if getattr(self.c,'setup_pending',False):raise ValueError('Finish setup before configuring startup cooling.')
        if getattr(self.c,'startup_blocked',''): raise ValueError(self.c.startup_blocked)
        if state.get('recovery'): raise ValueError('Recover profiles before enabling startup GPU cooling.')
        if start.get('desktop'): start['name']=state['desktop']
        if not start['enabled'] or start['name'] not in state['profiles']:
            raise ValueError('Choose and enable a startup profile first.')
        return start['name'],state['profiles'][start['name']]

    def approvals(self):
        prefs=self.c.control_preferences
        a=prefs.get('authorisationDraft',{})
        if not (prefs.get('rememberAuthorisationSelections') is True and prefs.get('gpuRememberAdmin') is True
                and a.get('gpuFanConfirm') is True and a.get('gpuSystemwideConfirm') is True):
            raise ValueError('Save the GPU, background cooling and remembered administrator approvals in Settings → Authorisation.')

    def arm(self,data):
        import gpu_cooling as gpu
        with self.lock,self.p.apply_lock,gpu.CURVE_LOCK:
            if self.c.demo or data.get('confirmed') is not True:
                raise ValueError('Explicit physical fan verification is required on real hardware.')
            self.approvals()
            if gpu.permanent_state()!='ready': raise ValueError('Install or repair permanent GPU authorisation first.')
            name,profile=self.profile()
            pci=data.get('pci')
            identity,spec=startup_gpu_target(pci,profile)
            started=gpu.lease_clock()
            state=gpu.systemwide_status(); detail=state.get('detail',{})
            if not (state.get('state')=='active' and state.get('holding') is True and detail.get('pci')==pci
                    and detail.get('profile')==spec and detail.get('response_state')=='matching'):
                raise ValueError('Start the exact startup profile curve using background GPU cooling. Wait for its verified matching fan response, then enable auto-start.')
            dev=gpu.amd_device(pci)
            obs=gpu.fan_observation(dev)
            if (gpu.detected_conflicts() or not startup_gpu_idle(obs)
                    or (gpu.parse_curve(gpu.read(gpu.curve_path(pci))) or {}).get('points')!=spec['points']
                    or not gpu.supervised_match(obs,gpu.curve_duty(spec['points'],obs['hotspot']),False,False)[1]
                    or gpu.interrupted_sample(started,gpu.lease_clock())):
                raise ValueError('Live idle fan response, firmware curve or competing software does not qualify.')
            ManagedRGB.atomic_json(self.path,{'schema':1,'name':name,'signature':startup_gpu_signature(profile),'identity':identity,'spec':spec})
            # Arming never starts a second service this launch.
            self.attempted=True
            self.message='Enabled for '+name+' on the next manual app launch. Supervised idle use only.'
            return self.state()

    def disable(self):
        with self.lock:
            if not self.c.demo: self.path.unlink(missing_ok=True)
            self.attempted=True; self.message='Automatic GPU startup disabled. Any running cooling must be stopped separately.'
            return self.state()

    def start(self,visible):
        import gpu_cooling as gpu
        with self.lock:
            if self.attempted: return self.state()
            if not getattr(self.server,'startup_lighting_attempted',False) and not self.c.demo:
                return {**self.state(),'pending':True,'message':'Waiting for startup profile selection.'}
            self.attempted=True
            d=self.record()
            if not d or self.c.demo:
                self.message='Automatic GPU startup disabled.'; return self.state()
            try:
                if not self.manual_launch or visible is not True:
                    raise ValueError('Only a visible, manually opened application can start this supervised test; login or hidden startup skipped.')
                with self.p.apply_lock,gpu.CURVE_LOCK:
                    name,profile=self.profile()
                    if (name!=d['name'] or startup_gpu_signature(profile)!=d['signature'] or
                        self.p.state().get('active')!=name):
                        raise ValueError('Startup GPU profile changed or is no longer active. Requalify the selected curve.')
                    self.approvals()
                    if gpu.PERMANENT_SETUP_BUSY.is_set() or gpu.permanent_state()!='ready':
                        raise ValueError('Permanent GPU authorisation is not ready. No password prompt will be started.')
                    identity,spec=startup_gpu_target(d['identity']['pci'],profile)
                    if identity!=d['identity'] or spec!=d['spec']:
                        raise ValueError('GPU, kernel or curve changed. Requalify the selected curve.')
                    state=gpu.systemwide_status()
                    if state.get('systemwide'):
                        self.message='Background GPU cooling is already running; left unchanged.'
                        return self.state()
                    if state.get('state')!='inactive': raise ValueError('Background service is not confirmed inactive; review Cooling settings.')
                    if gpu._SESSION is not None and gpu._SESSION.poll() is None:
                        raise ValueError('An administrator cooling session is already open; no automatic change made.')
                    # Match the existing root helper's narrow LACT-only service
                    # takeover rule. Never stop another tool or change boot enablement.
                    conflicts=gpu.detected_conflicts()
                    allow_lact=self.c.control_preferences.get('authorisationDraft',{}).get('gpuStopLact') is True
                    lact_only=bool(conflicts) and set(conflicts)<= {'lact','lactd','lact-daemon','lactd.service'} and 'lactd.service' in conflicts
                    if conflicts and not (allow_lact and lact_only):
                        raise ValueError('Competing GPU cooling software detected: '+', '.join(conflicts)+'. Close competing tools manually; automatic stopping requires saved LACT approval and the active lactd.service.')
                    # Pass a saved approval even if no conflict is currently detected:
                    # the root helper independently rechecks before applying the curve.
                    started=gpu.lease_clock()
                    if (not startup_gpu_idle(gpu.fan_observation(gpu.amd_device(identity['pci'])))
                            or gpu.interrupted_sample(started,gpu.lease_clock())):
                        raise ValueError('GPU is not confirmed idle or required telemetry is unavailable.')
                    # Use only the already installed fixed root helper. It independently
                    # revalidates curve, conflicts, recovery, and the 40-second response.
                    # The "permanent" sentinel refuses to fall back to a password prompt.
                    from cooling_tools import mark_recovery
                    mark_recovery(self.c.config,identity['pci'],'systemwide_start',automatic=True)
                    if gpu.interrupted_sample(started,gpu.lease_clock()):
                        raise ValueError('GPU idle reading expired before startup. Verify cooling before retrying.')
                    result=gpu.session_request('permanent',None,json.dumps({'operation':'systemwide_start','pci':identity['pci'],'points':spec,'stop_lact':allow_lact}))
                    if not result.get('ok') or not result.get('systemwide'):
                        raise ValueError(result.get('message','Background GPU service did not launch.'))
                    self.message='Startup GPU cooling launched; waiting for live fan-response verification. Supervised idle only; two-hour maximum.'+(' LACT service stop authorised; waiting for the worker to verify the conflict is cleared.' if lact_only else '')
            except (OSError,ValueError,RuntimeError,TypeError,KeyError,IndexError,TimeoutError) as e:
                self.message='Automatic GPU startup skipped or failed: '+str(e)[:500]
            return self.state()


def inventory(controller):
    from hardware_inventory import read, motherboard
    if controller.demo: return {'demo':True,'cpu':'Demo CPU','memory_gib':32,'storage':[],'gpu':[],'motherboard':{},'coolers':[],'os':'Demo','kernel':'Demo'}
    cpu=next((line.partition(':')[2].strip() for line in read(Path('/proc/cpuinfo')).splitlines() if line.startswith('model name')), 'Unavailable')
    mem=next((line.split()[1] for line in read(Path('/proc/meminfo')).splitlines()
              if line.startswith('MemTotal:') and len(line.split())>1),'')
    def quantity(value):
        if 0<len(value)<=20 and value.isascii() and value.isdigit():return int(value)
        return None
    mem=quantity(mem)
    try:blocks=sorted(Path('/sys/block').glob('*'))
    except OSError:blocks=[]
    storage=[]
    for p in blocks:
        if p.name.startswith(('loop','ram','zram','dm-')): continue
        size=quantity(read(p/'size'))
        storage.append({'device':p.name,'model':read(p/'device/model') or 'Unavailable',
                        'bytes':size*512 if size is not None else None,'health':'Not checked'})
    try:
        from gpu_cooling import gpus
        cards=gpus()
    except (ImportError,OSError,ValueError,RuntimeError,TypeError,KeyError):cards=[]
    try:os_name=platform.freedesktop_os_release().get('PRETTY_NAME','Linux')
    except (OSError,ValueError,AttributeError):os_name='Linux'
    try:board=motherboard()
    except (OSError,ValueError,TypeError,KeyError):board={}
    external=getattr(getattr(controller,'external',None),'inventory',None)
    return {'demo':False,'cpu':cpu,'memory_gib':round(mem/1024**2,1) if mem is not None else None,
            'os':os_name,'kernel':platform.release(),'motherboard':board,
            'gpu':[{k:g.get(k) for k in ('name','pci','driver','vendor')} for g in _inventory_rows(cards)],
            'storage':storage,
            'coolers':[{'name':d.get('name'),'caps':d.get('caps'),'usable':d.get('usable')}
                       for d in _inventory_rows(controller.devices)],
            'ram':[{k:r.get(k) for k in ('Locator','Manufacturer','Part Number','Size','Type')}
                   for r in _inventory_rows(external.get('ram') if isinstance(external,dict) else None)]}


def _inventory_rows(rows):
    if isinstance(rows,(list,tuple)):
        yield from (r for r in rows if isinstance(r,dict))


def dependency_status(c):
    return {'demo':c.demo,'python':platform.python_version(),'liquidctl':'Simulation' if c.demo else 'Detected' if c.binary and Path(c.binary).is_file() and os.access(c.binary,os.X_OK) else 'Not available (optional on systems without USB coolers)','OpenRGB':'Simulation' if c.demo else c.external.connection_health(),'smartctl':'Simulation' if c.demo else 'Available' if shutil.which('smartctl') else 'Not installed (optional storage health)', 'Konsole':'Available' if shutil.which('konsole') else 'Unavailable','update_source':'GitHub Releases · viperboothy/System-Harbour · check manually in Settings → Updates.'}


class BackendUsage:
    """Python backend only, not Qt, GPU workers or OpenRGB. One logical CPU = 100%."""
    def __init__(self):
        import threading
        self.lock=threading.Lock(); self.previous=None; self.last=None
    def sample(self, clock=time.monotonic, cpu=time.process_time):
        with self.lock:
            now=clock()
            if self.previous and now-self.previous[0]<1: return self.last.copy()
            used=cpu(); rss=None
            try:
                with open('/proc/self/status',encoding='utf-8') as f:
                    rss=next((int(line.split()[1])*1024 for line in f if line.startswith('VmRSS:')),None)
            except (OSError,ValueError,IndexError): pass
            percent=None if self.previous is None else round(max(0,used-self.previous[1])/(now-self.previous[0])*100,1)
            self.previous=(now,used);self.last={'cpu_percent':percent,'rss_bytes':rss,'scope':'Python backend only'}
            return self.last.copy()

BACKEND_USAGE=BackendUsage()


def local_backups(config,demo):
    folder=backup_folder(config,demo); rows=[]
    for p in folder.glob('system-harbour-backup-*.json'):
        try:
            if p.is_symlink() or not p.is_file(): continue
            st=p.stat()
            if 0<st.st_size<=MAX_BACKUP: rows.append({'name':p.name,'bytes':st.st_size,'modified':st.st_mtime})
        except OSError: continue
    return sorted(rows,key=lambda r:r['modified'],reverse=True)[:50]


def stage_local_backup(config,demo,name):
    if not isinstance(name,str) or not re.fullmatch(r'system-harbour-backup-[A-Za-z0-9_-]+\.json',name): raise ValueError('Choose an existing local backup.')
    path=backup_folder(config,demo)/name
    if not path.is_file() or path.is_symlink(): raise ValueError('Backup unavailable.')
    return stage_backup(config,demo,read_json(path))


def diagnostic_report(c):
    """Select fields and reject common identifiers in free-form device labels. Review before sharing."""
    inv=inventory(c)
    def model(v):
        if not isinstance(v,str): return None
        if (len(v)>160 or not v.isprintable() or any(x in v for x in ('/','\\',':','@','='))
                or re.search(r'\b(?:serial(?:number)?|s[.]?n|token|password|user(?:name)?|uuid|bearer)\b'
                             r'|[0-9a-f]{24}|(?:[0-9a-f]{2}-){5}[0-9a-f]{2}'
                             r'|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',v,re.I)):
            return 'Omitted'
        return v
    def fields(row,keys):
        if not isinstance(row,dict):row={}
        return {k:model(row.get(k)) for k in keys}
    def capacity(n):
        return n if type(n) is int and 0<=n<2**64 else None
    memory=inv.get('memory_gib')
    if type(memory) not in (int,float) or not 0<=memory<2**32:memory=None
    return {'schema':1,'version':VERSION,'demo':bool(c.demo),'os':model(inv.get('os')),'kernel':model(inv.get('kernel')),
            'cpu':model(inv.get('cpu')),'memory_gib':memory,
            'motherboard':fields(inv.get('motherboard',{}),('board_vendor','board_name','board_version','bios_version')),
            'gpu':[fields(g,('name','driver','vendor')) for g in _inventory_rows(inv.get('gpu'))],
            'coolers':[{'name':model(d.get('name')),'usable':d.get('usable') is True}
                       for d in _inventory_rows(inv.get('coolers'))],
            'storage':[{'model':model(d.get('model')),'bytes':capacity(d.get('bytes'))}
                       for d in _inventory_rows(inv.get('storage'))],
            'discovery':{'completed':bool(getattr(c,'scanned',False)),'successful':bool(getattr(c,'scan_ok',False))},
            'dependencies':{'python':platform.python_version(),'liquidctl_available':bool(c.binary),'smartctl_available':bool(shutil.which('smartctl'))},
            'note':'Limited local inventory. No raw logs or cooling validation. Review before sharing.'}


def save_diagnostic(config,demo,report):
    if not isinstance(report,dict) or report.get('schema')!=1 or report.get('demo') is not demo or report.get('version')!=VERSION:
        raise ValueError('Generate a diagnostic report first.')
    payload=json.dumps(report,allow_nan=False,indent=2)
    if len(payload.encode())>256*1024: raise ValueError('Diagnostic report too large.')
    folder=Path(config)/(prefix(demo)+'diagnostics')
    if folder.is_symlink() or folder.parent.is_symlink(): raise ValueError('Choose a local diagnostic folder.')
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='system-harbour-diagnostic-',suffix='.json',dir=folder)
    try:
        with os.fdopen(fd,'w') as f: f.write(payload);f.flush();os.fsync(f.fileno())
    except BaseException:
        Path(name).unlink(missing_ok=True);raise
    return Path(name)


# Local averages only. Nothing here is used by cooling control, approval or startup.
_TREND_LOCK = threading.Lock()
_TREND_DAYS = (0, 7, 30, 90)
_TREND_METRICS = {'cpu': 150, 'gpuCore': 150, 'gpuHotspot': 150, 'gpuMemory': 150,
                  'liquid': 100, 'rpm': 50000, 'rad': 50000, 'pump': 50000,
                  'gpuLoad': 100, 'cpuLoad': 100, 'gpuDuty': 100}
_TREND_GROUPS = ('idle', 'game', 'high', 'mixed')


def session_hint(demo=False):
    """Describe the inherited session environment without probing games or hardware."""
    if demo:
        return 'Demo session'
    desktop = ' '.join(os.getenv(key, '') for key in
                       ('XDG_CURRENT_DESKTOP', 'XDG_SESSION_DESKTOP', 'DESKTOP_SESSION')).lower()
    if 'gamescope' in desktop or os.getenv('GAMESCOPE_WAYLAND_DISPLAY'):
        return 'Gamescope detected · Gaming Mode unconfirmed'
    return 'Desktop session detected' if desktop.strip() else 'Session type unavailable'


def _trend_value(key, value):
    return (key in _TREND_METRICS and type(value) in (int, float)
            and 0 <= value <= _TREND_METRICS[key])


def _valid_day(row):
    if (not isinstance(row, dict) or set(row) != {'day','source','group','metrics'}
            or type(row['day']) is not int or not 0<=row['day']<=253402300799//86400 or not isinstance(row['source'], str)
            or not re.fullmatch('[a-f0-9]{32}', row['source']) or row['group'] not in _TREND_GROUPS
            or not isinstance(row['metrics'], dict) or not row['metrics']):
        return False
    return all(isinstance(pair, list) and len(pair)==2 and _trend_value(key, pair[0])
               and type(pair[1]) is int and 0 < pair[1] <= 1440
               for key, pair in row['metrics'].items())


def _load_trends(path):
    if not path.exists():
        return {'days':0, 'revision':'0', 'rows':[], 'last':0}
    d = read_json(path, 2*1024*1024)
    if (not isinstance(d, dict) or set(d) != {'days','revision','rows','last'}
            or type(d['days']) is not int or d['days'] not in _TREND_DAYS
            or not isinstance(d['revision'], str) or not re.fullmatch('[0-9]{1,24}',d['revision'])
            or type(d['last']) is not int or not 0<=d['last']<=253402300799 or not isinstance(d['rows'], list)
            or len(d['rows']) > 720 or not all(_valid_day(row) for row in d['rows'])):
        raise ValueError('Invalid local trends. Clear the saved trends to start again.')
    return d


def health_trends(config, demo, data, now=None):
    """Keep bounded daily means of one-minute windows, separated by device and workload."""
    path = Path(config)/(prefix(demo)+'health-trends.json')
    now = int(time.time() if now is None else now)
    day = now // 86400
    action = data.get('action')
    fields = {'read':set(), 'save':{'days','confirmed'}, 'clear':{'confirmed'},
              'sample':{'group','metrics','revision'}}
    # Older 1.9 editors did not include the reviewed revision on save.
    if action=='save' and 'revision' in data:
        fields['save'].add('revision')
    if (not isinstance(action,str) or action not in fields
            or set(data) != {'operation','action','source'} | fields[action]
            or data['operation'] != 'health_trends'
            or not isinstance(data['source'], str) or not 1 <= len(data['source']) <= 1024):
        raise ValueError('Invalid trend request.')
    if action in ('save','clear') and data['confirmed'] is not True:
        raise ValueError('Confirm this local trend change first.')
    source = hashlib.sha256(data['source'].encode('utf-8')).hexdigest()[:32]
    with _TREND_LOCK:
        if Path(config).is_symlink() or path.is_symlink():
            raise ValueError('Invalid local trend file.')
        if action=='clear':
            path.unlink(missing_ok=True)
        d = _load_trends(path)
        previous_days=d['days']
        if action=='save':
            if 'revision' in data and data['revision']!=d['revision']:
                raise ValueError('Trend preferences changed. Refresh before saving.')
            if type(data['days']) is not int or data['days'] not in _TREND_DAYS:
                raise ValueError('Choose a supported retention period.')
            d.update(days=data['days'], revision=str(time.time_ns()))
        if d['days'] and (now<d['last'] or any(r['day']>day for r in d['rows'])):
            raise ValueError('Check the system time. Daily trends paused to preserve previous data.')
        previous = len(d['rows'])
        keep=min(previous_days,d['days'])
        rows = d['rows'] = [r for r in d['rows'] if day-keep < r['day'] <= day]
        changed = previous != len(rows) or action=='save'
        if action=='sample':
            if not d['days'] or data['revision'] != d['revision']:
                raise ValueError('Trend preferences changed. Refresh the trend view.')
            metrics = data['metrics']
            if (data['group'] not in _TREND_GROUPS or not isinstance(metrics, dict)
                    or not metrics or not all(_trend_value(k,v) for k,v in metrics.items())):
                raise ValueError('Invalid trend sample.')
            if not 0 <= now-d['last'] < 60:
                row = next((r for r in rows if r['day']==day and r['source']==source
                            and r['group']==data['group']), None)
                if row is None:
                    row = {'day':day, 'source':source, 'group':data['group'], 'metrics':{}}
                    rows.append(row)
                for k, value in metrics.items():
                    mean, n = row['metrics'].get(k, [0,0])
                    if n < 1440:
                        row['metrics'][k] = [round(mean + (value-mean)/(n+1), 6), n+1]
                d['last'] = now
                rows[:] = rows[-720:]
                changed = True
        if changed:
            if d['days']:
                ManagedRGB.atomic_json(path,d)
            else:
                path.unlink(missing_ok=True)
                # Return the same revision a subsequent read of the empty
                # store will see. An immediate new opt-in must be reviewable.
                d['revision']='0'
        return {'days':d['days'], 'revision':d['revision'], 'session':session_hint(demo),
                'rows':[{'date':time.strftime('%Y-%m-%d', time.gmtime(r['day']*86400)),
                         'group':r['group'], 'metrics':r['metrics']}
                        for r in rows if r['source']==source]}


# A separate opt-in from daily averages and disk history. Only one small UTC
# window is rewritten per minute plus the expiring window when it becomes due.
_TIMELINE_WIDTH = 6 * 3600
_TIMELINE_SLOTS = 7 * 86400 // _TIMELINE_WIDTH + 1
_TIMELINE_METRICS = {**_TREND_METRICS, 'power':3000, 'memoryPercent':100,
                     'swapPercent':100, 'vramPercent':100, 'case1':50000,
                     'case2':50000, 'case3':50000, 'pumpDuty':100, 'radDuty':100}
_TIMELINE_LOCK = threading.Lock()


def _timeline_id(value):
    return isinstance(value,str) and re.fullmatch('[0-9a-f]{32}',value) is not None


def _timeline_values(metrics):
    return (isinstance(metrics,dict) and bool(metrics)
            and all(k in _TIMELINE_METRICS and type(v) in (int,float)
                    and 0 <= v <= _TIMELINE_METRICS[k] for k,v in metrics.items()))


def _timeline_rows(path,slot):
    if path.is_symlink():
        raise ValueError('History requires local files.')
    if not path.exists():
        return []
    rows=read_json(path,1024*1024)
    if not isinstance(rows,list) or not rows or len(rows)>_TIMELINE_WIDTH//60:
        raise ValueError('Unexpected sensor history file. Review or clear local history.')
    previous=-60
    for row in rows:
        if (not isinstance(row,dict) or set(row)!={'t','source','group','game','metrics'}
                or type(row['t']) is not int or not 0<=row['t']<=253402300799
                or row['t']-previous<60 or row['t']//_TIMELINE_WIDTH%_TIMELINE_SLOTS!=slot
                or not _timeline_id(row['source']) or row['group'] not in _TREND_GROUPS
                or row['game'] is not None and (row['group']!='game' or not _timeline_id(row['game']))
                or not _timeline_values(row['metrics'])):
            raise ValueError('Invalid sensor history. Review or clear local history.')
        previous=row['t']
    return rows


def _timeline_preferences(path):
    if path.is_symlink():
        raise ValueError('History requires local files.')
    if not path.exists():
        return dict(days=0,revision='0',scope='',last=0)
    data=read_json(path,1024)
    if (not isinstance(data,dict) or set(data)!={'days','revision','scope','last'}
            or type(data['days']) is not int or data['days'] not in (1,7)
            or not _timeline_id(data['revision']) or not _timeline_id(data['scope'])
            or type(data['last']) is not int or not 0<=data['last']<=253402300799):
        raise ValueError('Invalid timeline settings. Clear local sensor history to reset them.')
    return data


def health_timeline(config,demo,data,now=None):
    """Local minute means for one device selection. Never stores or exports paths or titles."""
    operations={'read':set(), 'clear':{'confirmed'}, 'save':{'confirmed','days','revision'},
                'sample':{'group','metrics','game','revision'}}
    action=data.get('action')
    if (not isinstance(action,str) or action not in operations
            or set(data)!={'operation','action','source'}|operations[action]
            or data['operation']!='health_timeline' or not isinstance(data['source'],str)
            or not 1<=len(data['source'])<=2048):
        raise ValueError('Invalid timeline request.')
    if action in ('save','clear') and data['confirmed'] is not True:
        raise ValueError('Confirm the sensor history change first.')
    if action=='save' and (type(data['days']) is not int or data['days'] not in (1,7)):
        raise ValueError('Choose one or seven days of history.')
    if action=='sample' and (not _timeline_values(data['metrics']) or data['group'] not in _TREND_GROUPS
            or data['game'] is not None and (data['group']!='game' or not _timeline_id(data['game']))):
        raise ValueError('Invalid timeline reading.')
    root=Path(config)
    if root.is_symlink():
        raise ValueError('History requires a local directory.')
    base=prefix(demo)+'sensor-timeline'
    path=root/(base+'.json')
    parts=[root/(base+'-%02d.json'%slot) for slot in range(_TIMELINE_SLOTS)]
    now=int(time.time() if now is None else now)
    with _TIMELINE_LOCK:
        if action=='clear':
            # Stop saving first, even if cleanup fails. Never follow links.
            for item in (path,*parts):
                if item.is_symlink() or item.exists() and not item.is_file():
                    raise ValueError('Unexpected sensor history file. Check local storage.')
                item.unlink(missing_ok=True)
        state=_timeline_preferences(path)
        previous_days=state['days']
        if action in ('sample','save') and (data['revision']!=state['revision']
                                           or action=='sample' and not state['days']):
            raise ValueError('Sensor history preferences changed. Refresh before saving.')
        if action=='save':
            if not state['days']:
                if any(p.exists() or p.is_symlink() for p in parts):
                    raise ValueError('Orphaned sensor history. Clear it before enabling history.')
                state['scope']=os.urandom(16).hex()
            state.update(days=data['days'],revision=os.urandom(16).hex())
        reply=dict(days=state['days'],revision=state['revision'],rows=[])
        if not state['days']:return reply
        if now<state['last']:
            raise ValueError('Check the system time. Sensor history is paused to preserve previous data.')
        def scoped(kind,value):
            return hashlib.sha256((state['scope']+kind+value).encode()).hexdigest()[:32]
        source=scoped('device',data['source'])
        # A longer opt-in applies prospectively. Prune against the old
        # limit too, including after a suspension with no intervening read.
        cutoff=now-min(previous_days,state['days'])*86400
        current=now//_TIMELINE_WIDTH%_TIMELINE_SLOTS
        if action=='sample':
            if state['last'] and now-state['last']<60:return reply
            # A minute may be durable while its watermark is still pending.
            # In the first minute of a new UTC window that row is in the
            # previous slot. Check it without scanning the week every poll.
            latest=state['last'] or -60
            if now%_TIMELINE_WIDTH<60:
                previous=(current-1)%_TIMELINE_SLOTS
                prior=_timeline_rows(parts[previous],previous)
                if prior:latest=max(latest,prior[-1]['t'])
                if latest>now:raise ValueError('Sensor history is ahead of the system clock. Check the time.')
            # Also prune after long gaps, including minimisation and suspend.
            first=(state['last']-state['days']*86400)//_TIMELINE_WIDTH
            stop=cutoff//_TIMELINE_WIDTH+1
            slots={i%_TIMELINE_SLOTS for i in range(max(first,stop-_TIMELINE_SLOTS),stop)}
            slots.add(current)
        else:
            slots=range(_TIMELINE_SLOTS)
        for slot in slots:
            original=_timeline_rows(parts[slot],slot)
            if original and original[-1]['t']>now:
                raise ValueError('Sensor history is ahead of the system clock. Check the time.')
            rows=[r for r in original if r['t']>cutoff]
            if action=='sample' and slot==current:
                if rows:latest=max(latest,rows[-1]['t'])
                if now-latest>=60:
                    game=scoped('game',data['game']) if data['game'] else None
                    row=dict(t=now,source=source,group=data['group'],game=game,
                             metrics={k:round(v,2) for k,v in data['metrics'].items()})
                    rows.append(row)
                    reply['rows'].append(row)
                    latest=now
                state['last']=latest
            elif action!='sample':
                reply['rows'].extend(r for r in rows if r['source']==source)
            if rows!=original:
                if rows:ManagedRGB.atomic_json(parts[slot],rows)
                else:parts[slot].unlink()
        if action in ('save','sample'):
            ManagedRGB.atomic_json(path,state)
        reply['rows'].sort(key=lambda r:r['t'])
        for row in reply['rows']:row.pop('source')
        return reply


SETUP_OPERATIONS=('setup_state','prepare_driver','cancel_driver','select_driver',
                  'setup_backup','removal_review')


def setup_request(server,data):
    """Narrow desktop setup requests. No arbitrary paths, shell commands or hardware writes."""
    import app_updates
    import maintenance
    import rgb_install
    import subprocess
    c=server.controller
    job=server.driver_preparation
    base=Path.home()/'.local/share/nzxt-rgb-controller'
    operation=data.get('operation')
    def summary():
        system=rgb_install.platform_status()
        available=system['managed_setup'] and not c.demo
        info=rgb_install.selection_info(base,c.binary) if not c.demo else dict(
            managed=False,prepared=False,previous=False,using_managed=False,selection='demo')
        installed=False
        if not c.demo:
            try:
                app_updates.installed_paths()
                installed=True
            except (ValueError,OSError):pass
        return dict(platform=system,driver=info,job=job.state(),can_prepare=available,
                    installed=installed,can_remove=installed and os.access('/usr/bin/kdialog',os.X_OK),
                    pending=c.setup_pending,dependencies=dependency_status(c))
    if data=={'operation':'setup_state'}:return summary()
    if operation in ('cancel_driver','prepare_driver'):
        if not isinstance(data.get('attempt'),str) or not re.fullmatch('[a-f0-9]{32}',data['attempt']):
            raise ValueError('Refresh the driver task before continuing.')
    if operation=='cancel_driver' and set(data)=={'operation','attempt'}:
        job.cancel(data['attempt'])
        return summary()
    if (operation=='setup_backup' and set(data)<={'operation','confirmed','reviewed'}
            and data.get('confirmed') is True):
        reviewed=data.get('reviewed',{})
        if not isinstance(reviewed,dict) or set(reviewed)-{'desktop','updates','startup'}:
            raise ValueError('Invalid setup preferences.')
        if c.startup_blocked:raise ValueError(c.startup_blocked)
        with server.profiles.lock,c.dashboard_lock:
            desktop=getattr(server,'desktop',None)
            if 'desktop' in reviewed and (c.demo or desktop is None or reviewed['desktop']!=desktop.state()):
                raise ValueError('Desktop login preferences changed. Reopen setup before saving.')
            if 'updates' in reviewed and (c.demo or reviewed['updates']!=app_updates.preferences(c)):
                raise ValueError('Update preferences changed. Reopen setup before saving.')
            if 'startup' in reviewed and reviewed['startup']!={k:c.startup_options[k] for k in ('initialize','openrgb')}:
                raise ValueError('Device startup preferences changed. Reopen setup before saving.')
            return server.workspace.rescue(desktop)
    if c.demo or c.startup_blocked:
        raise ValueError('This operation requires the installed desktop app with working settings.')
    if data.get('confirmed') is not True or data.get('factory_verified') is not True:
        raise ValueError('Stop all tests and verify physical factory cooling before continuing.')
    fields={'operation','confirmed','factory_verified'}
    if operation=='select_driver':fields|={'choice','selection'}
    if operation=='prepare_driver':fields.add('attempt')
    if operation not in ('prepare_driver','select_driver','removal_review') or set(data)!=fields:
        raise ValueError('Choose a supported setup operation.')
    with job.lock,server.profiles.apply_lock:
        if operation!='removal_review' and server.profiles.state()['enabled']:
            raise ValueError('Pause automatic profile switching before changing drivers.')
        app_updates.require_idle(server)
        if operation=='removal_review':
            dest,_=app_updates.installed_paths()
            maintenance.require_revoked_gpu()
            if not os.access('/usr/bin/kdialog',os.X_OK):
                raise ValueError('The desktop removal window needs KDialog.')
            subprocess.Popen(['/usr/bin/python3','-IB',str(dest/'maintenance.py'),'review-removal'],
                             stdin=subprocess.DEVNULL,start_new_session=True)
            return {'review':True}
        if operation=='prepare_driver':
            job.start(data['attempt'])
        else:
            rgb_install.select_driver(base,data['choice'],data['selection'])
        return summary()
