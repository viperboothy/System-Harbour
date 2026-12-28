"""Local Steam game detection and opt-in master lighting and manually applied cooling profiles. No Steam API or network."""
import json
from datetime import datetime
from copy import deepcopy
import os
from pathlib import Path
import re
import stat
import fcntl
from contextlib import contextmanager
import threading
import time
from managed_rgb import ManagedRGB

EFFECTS={'fixed','rainbow','breathing','spectrum-cycle'}

def appid(value):
    return isinstance(value,str) and re.fullmatch(r'[1-9][0-9]{0,9}',value) is not None

def lighting(s):
    if not isinstance(s,dict) or not isinstance(s.get('color'),str) or not re.fullmatch(r'[a-fA-F0-9]{6}',s['color']) or type(s.get('brightness')) is not int or not 0<=s['brightness']<=100 or s.get('effect') not in EFFECTS or type(s.get('off')) is not bool:
        raise ValueError('Invalid lighting profile.')
    return {k:s[k] for k in ('color','brightness','effect','off')}

DEFAULT_NAME='Default'

def default_cooling():
    return {'preset':'balanced','gpu':True,'radiator':True,'caseFans':True,
            'gpuFloor':None,'radiatorFloor':None,'caseFloor':None,'radiatorStop':False,'stopTemp':28}

def default_profile():
    return {'color':'8000ff','brightness':100,'effect':'fixed','off':False,'cooling':default_cooling()}

def cooling_settings(value):
    if not isinstance(value,dict) or value.get('preset') not in ('zero','quiet','balanced','performance','full'):
        raise ValueError('Invalid cooling preset.')
    out={'preset':value['preset']}
    for key in ('gpu','radiator','caseFans','radiatorStop'):
        if type(value.get(key)) is not bool: raise ValueError('Invalid cooling selection.')
        out[key]=value[key]
    for key,minimum in (('gpuFloor',0),('radiatorFloor',15),('caseFloor',15)):
        v=value.get(key)
        if v is not None and (type(v) is not int or not minimum<=v<=100): raise ValueError('Invalid cooling duty.')
        out[key]=v
    stop=value.get('stopTemp')
    if type(stop) is not int or not 25<=stop<=30: raise ValueError('Invalid radiator stop threshold.')
    out['stopTemp']=stop
    if out['preset']!='zero' and out['radiatorStop']: raise ValueError('Fan stop requires Zero RPM preset.')
    out['radiatorStop']=out['preset']=='zero'
    return out

def combined_profile(value):
    out=lighting(value)
    for key in ('lightingEnabled','displayEnabled','brightnessEnabled'):
        if key in value:
            if type(value[key]) is not bool: raise ValueError('Invalid profile inclusion setting.')
            if not value[key]: out[key]=False
    out['cooling']=cooling_settings(value['cooling']) if value.get('cooling') is not None else default_cooling()
    if 'thermalLighting' in value:
        from beta_features import validate_thermal_rules
        out['thermalLighting']=validate_thermal_rules(value['thermalLighting'])
    if 'dashboardDraft' in value:
        out['dashboardDraft']=dashboard_draft(value['dashboardDraft'])
    if 'display' in value:
        out['display']=validate_display(value['display'])
    if 'individualLighting' in value:
        from beta_features import validate_devices
        out['individualLighting']=validate_devices(value['individualLighting'])
    return out

# Per-profile editor drafts are not hardware authorisations or commands.
DRAFT_VALUES={'effect','speed','extMode','extColor','radiatorCoolingChoice','hubCoolingChoice','coolMode','duty','stopTemp','ct0','cd0','ct1','cd1','ct2','cd2','hubFanChannel','hubDuty','lcdMode','imageRotation','orientation'}
DRAFT_FLAGS={'optimiseGIF','simpleGIF','orientationOffset'}
def dashboard_draft(value):
    from portable import PortableController
    if not isinstance(value,dict) or set(value)-DRAFT_VALUES-DRAFT_FLAGS-{'lightingDraft','gpuDraft'}:
        raise ValueError('Invalid per-profile dashboard draft.')
    return PortableController.validate_control_preferences(value)

def validate_display(value):
    if not isinstance(value,dict) or set(value)!={'device','brightness','record'} or not isinstance(value['device'],str) or not 0<len(value['device'])<=200 or type(value['brightness']) is not int or not 0<=value['brightness']<=100:
        raise ValueError('Invalid profile display.')
    if value['record'] is not None:
        from portable import PortableController
        record=PortableController.validate_saved_lcd(value['record'])
        if record['device']!=value['device']: raise ValueError('Profile display device mismatch.')
    return value

def display_summary(display):
    return {'brightness':display['brightness'],'mode':display['record']['settings']['mode'] if display['record'] else None}

def steam_library(home=None):
    home=Path.home() if home is None else Path(home)
    roots={home/'.steam/steam',home/'.local/share/Steam',home/'.var/app/com.valvesoftware.Steam/.local/share/Steam'}
    for root in list(roots):
        try:
            text=(root/'steamapps/libraryfolders.vdf').read_text(errors='replace')
            for path in re.findall(r'"path"\s*"((?:\\.|[^"\\])*)"',text):
                roots.add(Path(path.replace('\\\\','\\').replace('\\"','"')))
        except OSError: pass
    games={}
    for root in sorted(roots):
        for p in (root/'steamapps').glob('appmanifest_*.acf'):
            ident=p.stem.removeprefix('appmanifest_')
            if not appid(ident): continue
            try:
                text=p.read_text(errors='replace')
                match=re.search(r'"name"\s*"((?:\\.|[^"\\])*)"',text,re.I)
                if match: games[ident]=match[1].replace('\\"','"').replace('\\\\','\\')[:160]
            except OSError: pass
    return games

def running_games(proc=Path('/proc'),uid=None,pid=None):
    uid=os.getuid() if uid is None else uid
    found=set()
    for p in ([Path(proc)/str(pid)] if pid is not None else Path(proc).iterdir()):
        if not p.name.isdigit(): continue
        try:
            if p.stat().st_uid!=uid: continue
            # Do not retain or report any other environment variables.
            with (p/'environ').open('rb') as f: data=f.read(1024*1024)
            for field in data.split(b'\0'):
                if field.startswith(b'SteamAppId='):
                    ident=field.split(b'=',1)[1].decode('ascii','ignore')
                    if appid(ident): found.add(ident)
        except OSError: continue
    return found

def application_id(value):
    if not isinstance(value,str) or len(value)>1024 or any(ord(c)<32 or ord(c)==127 for c in value): return False
    kind,sep,path=value.partition(':')
    if not sep: return False
    if kind=='exe': return path.startswith('/') and path==os.path.normpath(path) and path!='/'
    if kind=='wine': return path.lower().endswith('.exe') and (path.startswith('/') or re.match(r'^[A-Za-z]:[\\/]',path) is not None)
    return False

def running_applications(proc=Path('/proc'),uid=None,pid=None):
    """Read executable identities of same-user processes; never execute a selection."""
    uid=os.getuid() if uid is None else uid
    found={}
    for p in ([Path(proc)/str(pid)] if pid is not None else Path(proc).iterdir()):
        if not p.name.isdigit(): continue
        try:
            if p.stat().st_uid!=uid: continue
            exe=os.readlink(p/'exe')
            if exe.endswith(' (deleted)'): continue
            name=Path(exe).name
            if not re.fullmatch(r'(?:wine(?:64)?(?:-preloader)?|wineserver(?:64)?|python[0-9.]*|bash|sh|dash|zsh|fish|flatpak|bwrap|env|node|java|electron)',name,re.I):
                ident='exe:'+exe
                if application_id(ident): found[ident]=name
            if re.fullmatch(r'wine(?:64)?(?:-preloader)?',name,re.I):
                with (p/'cmdline').open('rb') as f: args=f.read(65536).split(b'\0')
                if args:
                    path=os.fsdecode(args[0]); ident='wine:'+path
                    if application_id(ident): found[ident]=re.split(r'[\\/]',path)[-1]
        except (OSError,ValueError,UnicodeError): continue
    return found

def schedule_settings(value, profiles):
    if not isinstance(value,dict) or set(value)!={'profile','start','end'} or not isinstance(value['profile'],str) or value['profile'] not in profiles:
        raise ValueError('Select a valid scheduled profile.')
    for key in ('start','end'):
        if not isinstance(value[key],str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',value[key]):
            raise ValueError('Use local time in HH:MM format.')
    if value['start']==value['end']: raise ValueError('Schedule start and end must differ.')
    return dict(value)


def scheduled_profile(schedule, now=None):
    if not schedule: return None
    now=datetime.now().strftime('%H:%M') if now is None else now
    start,end=schedule['start'],schedule['end']
    active=start<=now<end if start<end else now>=start or now<end
    return schedule['profile'] if active else None

def sleep_time():
    # CLOCK_BOOTTIME includes suspend on Linux, monotonic time does not.
    if not hasattr(time,'CLOCK_BOOTTIME'): return 0
    return time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()


SCREEN_OPTIONS=('auto_brightness','auto_display','auto_static')
AUTOMATION_OPTIONS=(*SCREEN_OPTIONS,'foreground_only')


def foreground_supported():
    # XWayland cannot reliably describe native Wayland windows.
    return (os.environ.get('XDG_SESSION_TYPE','').lower()=='x11'
            and bool(os.environ.get('DISPLAY')) and os.access('/usr/bin/xprop',os.X_OK))


def foreground_pid():
    """Return a local PID only for an unchanged, readable X11 active window."""
    import subprocess
    if not foreground_supported(): return None
    def query(prop,*target):
        return subprocess.run(['/usr/bin/xprop',*target,prop],capture_output=True,
                              timeout=0.7,check=True,env={**os.environ,'LC_ALL':'C'}).stdout.strip()
    try:
        active=query('_NET_ACTIVE_WINDOW','-root')
        match=re.fullmatch(rb'_NET_ACTIVE_WINDOW\(WINDOW\): window id # (0x[0-9a-fA-F]{1,8})',active)
        if not match or not int(match[1],16): return None
        value=query('_NET_WM_PID','-id',match[1].decode('ascii'))
        pid=re.fullmatch(rb'_NET_WM_PID\(CARDINAL\) = ([1-9][0-9]{0,8})',value)
        if pid and query('_NET_ACTIVE_WINDOW','-root')==active:
            number=int(pid[1])
            if (Path('/proc')/str(number)).stat().st_uid==os.getuid(): return number
    except (OSError,subprocess.SubprocessError):
        pass
    return None



def store_identity(path):
    """Distinguish a normal first launch from a damaged or replaced file."""
    try:
        info=path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size>64*1024*1024:
        raise ValueError('Expected a local profile file of at most 64 MiB.')
    return info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns


def unique_keys(pairs):
    data={}
    for key,value in pairs:
        if key in data:
            raise ValueError('Duplicate profile data.')
        data[key]=value
    return data


class GameProfiles:
    def __init__(self,controller):
        self.controller=controller; self.lock=threading.RLock(); self.apply_lock=threading.RLock()
        self.path=controller.config/('demo-game-profiles.json' if controller.demo else 'game-profiles.json')
        self.data={'profiles':{DEFAULT_NAME:default_profile()},'games':{},'applications':{},'desktop':DEFAULT_NAME,
                   'enabled':False,'auto_brightness':False,'auto_display':False,'auto_static':False,'foreground_only':False}
        self.detection_reason=''
        self._wake=None
        self.trigger=None
        self.display_status=None
        self.display_revision=0
        self._screen_job=None
        self.events=[]
        self.lighting_report=None
        self.hold=None
        self.conflict_status=None
        self.recovery=None
        self.revision=0
        self._identity=None
        self.status='Automatic switching off'; self.active=None; self.cooling_status=''; self.switch_revision=0; self.lighting_dashboard=None; self.startup_pending=False; self.last=None; self.candidate=None; self.samples=0
        raw=None
        try:
            self._identity=store_identity(self.path)
            if self._identity is not None:
                raw=json.loads(self.path.read_text(encoding='utf-8'),object_pairs_hook=unique_keys)
                self.data=self.validate(raw)
        except (OSError,ValueError,TypeError,RecursionError,KeyError,AttributeError):
            self._salvage(raw)
        self.closed=threading.Event(); self.thread=None

    def _salvage(self,raw):
        """Expose valid entries for inspection. Never overwrite the original on load."""
        raw=raw if isinstance(raw,dict) else {}
        entries=raw.get('profiles')
        valid={}; invalid=[]
        if isinstance(entries,dict) and len(entries)<=100:
            for name,profile in entries.items():
                try:
                    one=self.validate({'profiles':{name:profile},'games':{},'enabled':False})
                    valid[name]=one['profiles'][name]
                except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
                    invalid.append(name[:60])
        self.recovery={'invalid':invalid,'valid':len(valid)}
        self.status='Profiles are read-only. Recover the valid entries or restore a backup in Settings.'
        if not valid: return
        if raw.get('desktop') in list(valid): self.data['desktop']=raw['desktop']
        for key,check in [('games',appid),('applications',application_id)]:
            pairs=raw.get(key)
            if isinstance(pairs,dict) and len(pairs)<=1000:
                self.data[key]={k:v for k,v in pairs.items() if check(k) and isinstance(v,str) and v in valid}
        try:
            self.data['schedule']=schedule_settings(raw.get('schedule'),valid)
        except ValueError:
            pass
        self.data['profiles'].update(valid)

    @contextmanager
    def _writing(self,recovering=False):
        # The directory lock also serialises first saves across local windows.
        fd=os.open(self.path.parent,os.O_DIRECTORY|os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            if self.recovery and not recovering:
                raise ValueError(self.status)
            if self._identity!=store_identity(self.path):
                raise ValueError('Profiles changed on disk. Reopen System Harbour before saving.')
            yield
        finally:
            os.close(fd)

    def _persist(self,data):
        if len(json.dumps(data,indent=2,allow_nan=False))>64*1024*1024-1:
            raise ValueError('Profile graphics storage limit reached. Remove unused profiles.')
        with self._writing():
            if self._identity and data==self.data: return
            # Save a normal, restorable backup before the first per-device override.
            def customised(d):
                return any(p.get('individualLighting') for p in d['profiles'].values())
            if self._identity and customised(data) and not customised(self.data):
                from reliability import write_backup
                write_backup(self.path.parent,self.controller.demo,self.data,getattr(self.controller,'control_preferences',{}))
            ManagedRGB.atomic_json(self.path,data)
            self._identity=store_identity(self.path)
            self.revision+=1

    def recover(self,confirmed):
        from reliability import archive_original, prefix
        with self.apply_lock,self.lock,self._writing(recovering=True):
            if confirmed is not True or not self.recovery or not self.recovery['valid']:
                raise ValueError('Confirm recovery of valid profiles, or restore a backup.')
            recovered=self.validate(self.data)
            if len(json.dumps(recovered,indent=2))>=64*1024*1024:
                raise ValueError('Recovered profiles exceed the storage limit.')
            saved=archive_original(self.path,self.controller.demo)
            base=prefix(self.controller.demo)
            # Leave startup disabled even if a write is interrupted.
            ManagedRGB.atomic_json(self.path.with_name(base+'startup-profile.json'),{'enabled':False,'name':DEFAULT_NAME})
            self.path.with_name(base+'startup-gpu.json').unlink(missing_ok=True)
            ManagedRGB.atomic_json(self.path,recovered)
            self._identity=store_identity(self.path)
            self.data=recovered
            self.recovery=None
            self.revision+=1
            self.status='Recovered valid profiles. Automation is off. Original retained in backups as '+saved.name+'.'
            return self.state()
    @staticmethod
    def validate(d):
        if not isinstance(d,dict) or not isinstance(d.get('profiles'),dict) or not isinstance(d.get('games'),dict) or type(d.get('enabled')) is not bool: raise ValueError('Invalid profiles.')
        profiles=d['profiles']; games=d['games']; applications=d.get('applications',{}); desktop=d.get('desktop','')
        if not isinstance(applications,dict) or len(applications)>1000 or any(not application_id(k) or not isinstance(v,str) or v not in profiles for k,v in applications.items()): raise ValueError('Invalid application assignments.')
        if len(profiles)>100 or len(games)>1000 or any(not isinstance(k,str) or not k.strip() or len(k)>60 or k in ('__proto__','constructor','prototype') for k in profiles): raise ValueError('Invalid profile names.')
        profiles={k:combined_profile(v) for k,v in profiles.items()}
        profiles.setdefault(DEFAULT_NAME,default_profile())
        profiles[DEFAULT_NAME].setdefault('cooling',default_cooling())
        if not isinstance(desktop,str) or desktop and desktop not in profiles or any(not appid(k) or not isinstance(v,str) or v not in profiles for k,v in games.items()) or d['enabled'] and not desktop: raise ValueError('Choose a valid desktop profile before enabling automation.')
        out={'profiles':profiles,'games':dict(games),'applications':dict(applications),'desktop':desktop or DEFAULT_NAME,'enabled':d['enabled']}
        for key in AUTOMATION_OPTIONS:
            if type(d.get(key,False)) is not bool: raise ValueError('Invalid display switching option.')
            out[key]=d.get(key,False)
        if d.get('schedule') is not None: out['schedule']=schedule_settings(d['schedule'],profiles)
        return out
    def state(self):
        with self.lock:
            # Do not send large graphics with profile lists or recurring status polls.
            profiles={name:{**{k:v for k,v in p.items() if k!='display'},**({'display':display_summary(p['display'])} if 'display' in p else {})} for name,p in self.data['profiles'].items()}
            return deepcopy({**self.data,'profiles':profiles,'status':self.status,'active':self.active,'cooling_status':self.cooling_status,'switch_revision':self.switch_revision,
                             'lighting_dashboard':self.lighting_dashboard,'trigger':self.trigger,'lighting_report':self.lighting_report,
                             'foreground_supported':foreground_supported(),'detection_reason':self.detection_reason,
                             'hold':self.hold,'recovery':self.recovery,'profile_revision':self.revision,
                             'display_revision':self.display_revision,'display_status':self.display_status,'events':self.events})
    def save(self,d,capture=None,expected_revision=None):
        with self.apply_lock,self.lock:
            if self.recovery: raise ValueError(self.status)
            if expected_revision is not None and expected_revision!=self.revision:
                raise ValueError('Profiles have changed. Refresh before saving.')
            # A partial or stale client save must never erase or reset Default.
            # An explicit replacement is still allowed so users can customise it.
            if isinstance(d,dict) and isinstance(d.get('profiles'),dict) and DEFAULT_NAME not in d['profiles']:
                d={**d,'profiles':{**d['profiles'],DEFAULT_NAME:self.data['profiles'][DEFAULT_NAME]}}
            # The browser receives only summaries. Preserve the private image copies on edits.
            if isinstance(d,dict) and isinstance(d.get('profiles'),dict):
                d={**{key:self.data[key] for key in AUTOMATION_OPTIONS},**d}
                profiles={}
                for name,p in d['profiles'].items():
                    if not isinstance(p,dict): raise ValueError('Invalid profile.')
                    p={k:v for k,v in p.items() if k!='display'}
                    old=self.data['profiles'].get(name,{})
                    if 'display' in old: p['display']=old['display']
                    for key in ('brightnessEnabled','displayEnabled','individualLighting'):
                        if key not in p and key in old: p[key]=old[key]
                    if 'thermalLighting' in old and 'thermalLighting' not in p: p['thermalLighting']=old['thermalLighting']
                    if 'dashboardDraft' in old and 'dashboardDraft' not in p: p['dashboardDraft']=old['dashboardDraft']
                    profiles[name]=p
                d={**d,'profiles':profiles}
            if capture is not None:
                if not isinstance(d,dict) or not isinstance(d.get('profiles'),dict): raise ValueError('Invalid profiles.')
                if not isinstance(capture,dict) or set(capture)!={'name','brightness'} or not isinstance(capture['name'],str) or capture['name'] not in d['profiles'] or type(capture['brightness']) is not int or not 0<=capture['brightness']<=100: raise ValueError('Invalid display capture.')
                device=getattr(self.controller,'selected',{}).get('nzxt-kraken')
                if device:
                    dest=d['profiles'][capture['name']]
                    if dest.get('displayEnabled') is False:
                        record=self._existing_graphic(dest,device)
                    else:
                        record=self.controller.read_saved_lcd()
                        if record and record['device']!=device: record=None
                    d['profiles'][capture['name']]['display']={'device':device,'brightness':capture['brightness'],'record':record}
            if isinstance(d,dict) and 'applications' not in d: d={**d,'applications':{k:v for k,v in self.data['applications'].items() if v in d.get('profiles',{})}}
            if isinstance(d,dict) and isinstance(d.get('schedule'),dict) and isinstance(d['schedule'].get('profile'),str) and d['schedule']['profile'] not in d.get('profiles',{}): d={**d,'schedule':None}
            d=self.validate(d)
            self._persist(d)
            previous,self.data=self.data,d
            removed=self.active and self.active not in d['profiles']
            switched=d['enabled']!=previous['enabled']
            if switched or removed or any(d[k]!=previous[k] for k in SCREEN_OPTIONS) or (
                    self.active and any(previous['profiles'][self.active].get(k)!=d['profiles'][self.active].get(k)
                    for k in ('display','displayEnabled','brightnessEnabled'))):
                self._clear_screen()
            if removed:
                self.active=None; self.trigger=None; self.lighting_report=None; self.lighting_dashboard=None
            if switched or removed or d['foreground_only']!=previous['foreground_only']:
                self.detection_reason=''
                self._wake=None
                self._reset_detector()
            elif d['desktop']!=previous['desktop'] and self.last=='desktop':
                self.last=None; self.candidate=None; self.samples=0
        return self.state()

    def organise(self,operation,source,destination,expected_revision):
        """Copy private media server-side. Renaming must not replay a switch."""
        from reliability import startup_settings, save_startup, prefix, read_json
        with self.apply_lock,self.lock:
            if self.recovery: raise ValueError(self.status)
            if type(expected_revision) is not int or self.revision!=expected_revision:
                raise ValueError('Refresh profiles before continuing.')
            if operation not in ('rename','duplicate') or not isinstance(source,str) or source not in self.data['profiles']:
                raise ValueError('Choose an existing profile.')
            rename=operation=='rename'
            if rename and source==DEFAULT_NAME: raise ValueError('Default cannot be renamed. Duplicate it instead.')
            if not isinstance(destination,str) or destination.strip()!=destination or re.search(r'[\x00-\x1f\x7f]',destination):
                raise ValueError('Enter a valid profile name.')
            data=deepcopy(self.data)
            profiles=data['profiles']
            if destination in profiles: raise ValueError('That profile already exists.')
            profiles[destination]=deepcopy(profiles[source])
            if rename:
                del profiles[source]
                for group in ('games','applications'):
                    data[group]={k:destination if v==source else v for k,v in data[group].items()}
                if data['desktop']==source: data['desktop']=destination
                if data.get('schedule',{}).get('profile')==source: data['schedule']['profile']=destination
            data=self.validate(data)
            config,demo=self.path.parent,self.controller.demo
            start=startup_settings(config,demo)
            change_start=rename and start['name']==source
            # The GPU permission is qualified for the original name only.
            # Never move an automatic hardware approval to a different profile.
            gpu_path=config/(prefix(demo)+'startup-gpu.json')
            if rename and gpu_path.exists() and read_json(gpu_path,16384).get('name')==source:
                raise ValueError('Disable automatic GPU startup before renaming this profile. Requalify it after renaming.')
            if change_start:
                save_startup(config,demo,{**start,'name':destination},profiles)
            try:
                self._persist(data)
            except (OSError,ValueError,TypeError):
                if change_start: save_startup(config,demo,start,self.data['profiles'])
                raise
            self.data=data
            if rename:
                if self.active==source:
                    self.active=destination
                    if self.hold: self.hold['name']=destination
                    if self._screen_job: self._screen_job['target']=destination
                    if self.display_status: self.display_status['target']=destination
                    self.status='Active profile renamed to '+destination+'. Hardware unchanged.'
                for field in ('candidate','last'):
                    key=getattr(self,field)
                    if key in ('profile:'+source,'schedule:'+source):
                        setattr(self,field,key.split(':',1)[0]+':'+destination)
            return self.state()

    def _reset_detector(self):
        self.last=None; self.candidate=None; self.samples=0
        self.hold=None; self.conflict_status=None
        self.status='Waiting for game or application detection' if self.data['enabled'] else 'Automatic switching off'
    @staticmethod
    def _existing_graphic(profile,device):
        previous=profile.get('display')
        if previous and previous['device']!=device:
            raise ValueError('Saved screen belongs to another Kraken. Select the matching device.')
        return previous['record'] if previous else None

    def patch_dashboard(self,name,patch):
        """Atomically merge only the fields the user edited; no hardware writes or automation reset."""
        with self.apply_lock,self.lock:
            if self.recovery: raise ValueError(self.status)
            if not isinstance(name,str) or name not in self.data['profiles']: raise ValueError('Unknown profile.')
            if not isinstance(patch,dict) or not patch or set(patch)-{'lighting','cooling','draft','capture_display','lcd_brightness','individualLighting'}: raise ValueError('Invalid dashboard patch.')
            d=deepcopy(self.data); profile=d['profiles'][name]
            if 'individualLighting' in patch:
                if not isinstance(patch['individualLighting'],dict): raise ValueError('Invalid individual lighting settings.')
                profile['individualLighting']={**profile.get('individualLighting',{}),**patch['individualLighting']}
            if 'lighting' in patch:
                changes=patch['lighting']
                if not isinstance(changes,dict) or set(changes)-{'color','brightness','effect','off'}: raise ValueError('Invalid lighting edit.')
                profile.update(lighting({**profile,**changes}))
            if 'cooling' in patch:
                changes=patch['cooling']
                if not isinstance(changes,dict) or set(changes)-set(default_cooling()): raise ValueError('Invalid cooling edit.')
                profile['cooling']=cooling_settings({**profile['cooling'],**changes})
            if 'draft' in patch:
                changes=dashboard_draft(patch['draft'])
                profile['dashboardDraft']=dashboard_draft({**profile.get('dashboardDraft',{}),**changes})
            if 'capture_display' in patch or 'lcd_brightness' in patch:
                if 'capture_display' in patch and 'lcd_brightness' in patch:
                    raise ValueError('Choose a single display edit.')
                brightness=patch.get('lcd_brightness',patch.get('capture_display'))
                if type(brightness) is not int or not 0<=brightness<=100: raise ValueError('Invalid display brightness.')
                device=getattr(self.controller,'selected',{}).get('nzxt-kraken')
                if not device or not getattr(self.controller,'kraken_initialized',False): raise ValueError('Compatible initialized Kraken unavailable.')
                if 'lcd_brightness' in patch:
                    record=self._existing_graphic(profile,device)
                else:
                    record=self.controller.read_saved_lcd()
                    if record and record['device']!=device: record=None
                profile['display']=validate_display({'device':device,'brightness':brightness,'record':record})
            d=self.validate(d)
            self._persist(d)
            self.data=d
            if name==self.active and any(k in patch for k in ('lighting','individualLighting')):
                self._wake=None
            if name==self.active and ('capture_display' in patch or 'lcd_brightness' in patch or any(k in patch.get('draft',{}) for k in ('lcdMode','imageRotation','orientation','optimiseGIF','simpleGIF','orientationOffset'))):
                self._clear_screen()
            return self.state()

    def _clear_screen(self):
        """Called with the profile and apply locks held. Invalidate even a successful job on edits."""
        self._screen_job=None
        if self.display_status is not None:
            self.display_status=None
            self.display_revision+=1

    def cancel_display(self):
        with self.apply_lock,self.lock:
            self._clear_screen()
            return self.state()

    def _event(self,lighting,target=None,report=None):
        # Never include controller logs, device identities, game processes or graphics in this history.
        self.events.insert(0,{'time':int(time.time()),'trigger':self.trigger,'target':target or self.active,
                              'lighting':lighting,'display':(self.display_status or {}).get('state','skipped'),
                              'retries':(self.display_status or {}).get('retries',0),
                              'lighting_report':deepcopy(report)})
        del self.events[30:]

    def _new_screen_job(self,name,profile):
        wanted=set()
        if self.data['auto_brightness'] and profile.get('brightnessEnabled',True): wanted.add('brightness')
        record=(profile.get('display') or {}).get('record') or {}
        static=record.get('settings',{}).get('mode')=='static'
        if (self.data['auto_display'] or (static and self.data['auto_static'])) and profile.get('displayEnabled',True):
            wanted.add('mode')
        return {'target':name,'wanted':wanted,'display':profile.get('display'),'retries':0,
                'edit':getattr(self.controller,'lcd_edit_id',0),'connection':getattr(self.controller,'lcd_reconnect_id',0),
                'static':static and self.data['auto_static'],'sleep':sleep_time(),'results':{},'pending':wanted.copy()}

    def _screen_attempt(self,job,resumed=False):
        """Called under apply_lock, never while holding lock across USB I/O."""
        display=job['display']
        pending=job['pending']
        wanted=job['wanted']
        outcomes=job['results']
        if not display or not wanted:
            job['pending']=set()
            message='No Kraken screen saved for this profile.' if not display else 'Screen settings excluded from this profile.'
            return {'state':'skipped','message':message,'brightness':None,'mode':None,'target':job['target'],
                    'brightness_applied':False,'mode_applied':False,'retries':0,'retryable':False,'ok':False}
        try:
            if not hasattr(self.controller,'profile_screen'):
                results={key:('skipped','Kraken switching is unavailable in this controller.') for key in pending}
            else:
                if job.get('static'):
                    results=self.controller.profile_screen(display,pending,job['edit'],resumed,allow_static=True)
                else:
                    results=self.controller.profile_screen(display,pending,job['edit'],resumed)
        except (ValueError,OSError,RuntimeError):
            results={key:('failed','Kraken screen command failed.') for key in pending}
        outcomes.update(results)
        failed={k for k,r in outcomes.items() if r[0] in ('failed','busy')}
        job['pending']=failed if job['retries']<2 else set()
        accepted={k for k,r in outcomes.items() if r[0]=='accepted'}
        state='pending' if job['pending'] else 'failed' if failed else 'accepted' if accepted==wanted else 'skipped'
        messages=[]
        if 'brightness' in accepted: messages.append('Kraken brightness '+str(display['brightness'])+'% accepted.')
        if 'mode' in accepted: messages.append(outcomes['mode'][1] or 'Kraken display mode accepted.')
        for key in sorted(wanted-accepted):
            if outcomes[key][1] not in messages: messages.append(outcomes[key][1])
        if state=='pending': messages.append('Retrying on the next stable check.')
        if accepted: messages.append('Verify the physical LCD.')
        return {'state':state,'message':' '.join(messages),'target':job['target'],'retries':job['retries'],
                'brightness':display['brightness'] if 'brightness' in wanted else None,
                'mode':display_summary(display)['mode'] if 'mode' in wanted else None,
                'brightness_applied':'brightness' in accepted,'mode_applied':'mode' in accepted,
                'ok':state=='accepted','retryable':state in ('failed','skipped')}

    def _publish_screen(self,result):
        self.display_revision+=1
        self.display_status=result
        if result and result.get('brightness_applied'):
            if self.lighting_dashboard is None: self.lighting_dashboard={'nzxt':None,'external':{}}
            self.lighting_dashboard['lcd_brightness']=result['brightness']

    def _continue_screen(self,manual=False):
        """The existing three-second detector owns all retries. Never reissue successful operations."""
        job=self._screen_job
        if not job or not job['wanted'] or not job['display'] or self.closed.is_set(): return
        c=self.controller
        if getattr(c,'lcd_edit_id',0)!=job['edit']:
            with self.lock: self._clear_screen()
            return
        resumed=getattr(c,'lcd_reconnect_id',0)!=job['connection'] or sleep_time()-job['sleep']>1
        if resumed:
            job=self._new_screen_job(self.active,self.data['profiles'][self.active])
            self._screen_job=job
        elif manual:
            job['pending']={k for k,r in job['results'].items() if r[0]!='accepted'}
            job['retries']=0
        elif job['pending']:
            job['retries']+=1
        if not job['pending']: return
        result=self._screen_attempt(job,resumed)
        with self.lock:
            self._publish_screen(result)
            self._event('unchanged')

    def retry_display(self,name):
        with self.apply_lock:
            if (not self.data['enabled'] or name!=self.active or not self._screen_job or
                    self.samples<2 or self.candidate!=self.last or not (self.display_status or {}).get('retryable')):
                raise ValueError('Select a stable, active automatic profile with a pending screen issue.')
            self._continue_screen(manual=True)
            return self.state()

    def set_hold(self,name,until=None):
        """Hold the current selection without writing to any device."""
        with self.apply_lock,self.lock:
            if not self.data['enabled'] or not self.active or name!=self.active:
                raise ValueError('Apply a profile and enable automatic switching before holding it.')
            if until is not None and (type(until) is not int or not time.time()<until<=time.time()+86400):
                raise ValueError('Choose a hold time within the next 24 hours.')
            self.hold={'name':name,'until':until}
            self.conflict_status=None
            self._clear_screen()
            self.status='Automatic switching paused. Holding '+name+'.'
            return self.state()

    def resume(self):
        with self.apply_lock,self.lock:
            if self.hold: self._reset_detector()
            return self.state()

    def apply(self,name,automatic=False,trigger=None):
        with self.apply_lock:
            with self.lock:
                if self.recovery: raise ValueError(self.status)
                if not isinstance(name,str) or name not in self.data['profiles']: raise ValueError('Unknown profile.')
                profile=self.data['profiles'][name]
                settings=lighting(profile)
                cooling=profile.get('cooling')
                display=profile.get('display')
                mode=profile.get('displayEnabled',True)
                brightness=profile.get('brightnessEnabled',True)
                # An omitted screen is an instruction to leave the LCD alone.
                settings['rgb_only']=True
                if profile.get('individualLighting'):
                    settings['individualLighting']=deepcopy(profile['individualLighting'])
                trigger=(trigger or ('startup' if self.startup_pending else 'game')) if automatic else 'manual'
                follow=automatic and self.data['enabled'] and any(self.data[k] for k in SCREEN_OPTIONS)
                self._screen_job=self._new_screen_job(name,profile) if follow else None
            lighting_skipped=profile.get('lightingEnabled') is False
            display_result=self._screen_attempt(self._screen_job) if follow else None
            try:
                result={'ok':True,'results':[],'sync_summary':'Lighting not included in this profile.'} if lighting_skipped else self.controller.action('sync_rgb',settings)
            except (OSError,ValueError,RuntimeError):
                result={'ok':False,'results':[],'sync_summary':'RGB controller unavailable. Review Lighting.'}
            if display and not automatic and (mode or brightness):
                r=self.apply_display(display,mode,brightness)
                display_result={**r,'mode':display_summary(display)['mode'] if mode else None,'target':name,
                                'state':'accepted' if r['ok'] else 'failed','retries':0,'retryable':False}
            with self.lock:
                if automatic or result.get('ok') or lighting_skipped or (display_result and display_result['ok']):
                    self.active=name
                    if self.hold: self.hold['name']=name
                self.conflict_status=None
                self.trigger=trigger
                self.switch_revision+=1
                # Lightweight command-acceptance snapshot, not physical LED readback.
                self.lighting_dashboard=deepcopy(result.get('sync_dashboard')) if not lighting_skipped else None
                self._publish_screen(display_result)
                generation=result.get('lighting_generation')
                self._wake=(sleep_time(),generation) if type(generation) is int else None
                self.lighting_report=deepcopy(result.get('lighting_report'))
                state=(self.lighting_report or {}).get('state') or ('skipped' if lighting_skipped else 'accepted' if result.get('ok') else 'failed')
                self._event(state,name,self.lighting_report)
                self.cooling_status=''
                if cooling and automatic:
                    if not any(cooling[k] for k in ('gpu','radiator','caseFans')): self.cooling_status='No cooling groups selected; fans unchanged.'
                    elif self.controller.demo: self.cooling_status='Demo: '+cooling['preset']+' cooling selected (simulation only; no hardware writes).'
                    else: self.cooling_status='Cooling preset '+cooling['preset']+' loaded; fans unchanged. Automatic cooling requires physical gaming-load validation. Use factory cooling for gaming.'
                self.status=('Lighting unchanged for '+name+'. ' if lighting_skipped else 'Lighting partly applied for '+name+'. ' if state=='partial' else 'Lighting applied for '+name+': ' if result.get('ok') else 'Could not apply '+name+' lighting: ')+result.get('sync_summary','See diagnostics.')
                if display_result is not None and not automatic: self.status+=' '+display_result['message']
                if self.cooling_status: self.status+=' '+self.cooling_status
                if profile.get('thermalLighting'): self.status+=' Saved temperature lighting requires a supervised start in Settings → Lighting.'
            return {'ok':bool(result.get('ok')),'state':self.state(),'results':result.get('results',[]),'lighting':None if lighting_skipped else settings,'lighting_skipped':lighting_skipped,'cooling':None if automatic else cooling,'display_result':display_result}

    def apply_display(self,display,mode=True,brightness=True):
        c=self.controller
        if not getattr(c,'kraken_initialized',False) or getattr(c,'selected',{}).get('nzxt-kraken')!=display['device']:
            return {'ok':False,'message':'Saved Kraken display skipped: matching initialized device unavailable.'}
        record=display['record']; errors=[]; mode_ok=False; brightness_ok=False
        if record and mode:
            from portable import LCD_MODEL
            if display['device']==LCD_MODEL and not getattr(c,'lcd_repair_enabled',False):
                errors.append('display mode unchanged: enable approved LCD repair first')
            else:
                try:
                    r=c.action('lcd',record['settings']); mode_ok=bool(r.get('ok'))
                    if not mode_ok: errors.append('display mode not applied')
                except (OSError,ValueError,RuntimeError) as e: errors.append('display mode not applied: '+str(e))
        if brightness:
            try:
                r=c.action('lcd',{'mode':'brightness','value':display['brightness']}); brightness_ok=bool(r.get('ok'))
                if not brightness_ok: errors.append('brightness not applied')
            except (OSError,ValueError,RuntimeError) as e: errors.append('brightness not applied: '+str(e))
        accepted=' and '.join(name for name,ok in [('display',mode_ok),('brightness',brightness_ok)] if ok)
        if not errors and not accepted: errors.append('no saved mode selected')
        return {'ok':not errors,'mode_applied':mode_ok,'brightness_applied':brightness_ok,'brightness':display['brightness'] if brightness else None,
                'message':('Kraken display: '+ '; '.join(errors)+'.' if errors else 'Kraken '+accepted+' accepted. Verify the physical LCD.')}

    def tick(self,ids,applications=()):
        with self.apply_lock:
            with self.lock:
                if self.startup_pending or not self.data['enabled']: return
                if self.hold:
                    if self.hold['until'] is None or time.time()<self.hold['until']: return
                    self._reset_detector()
                mapped=sorted(set(ids)&self.data['games'].keys())
                apps=sorted(set(applications)&self.data['applications'].keys())
                targets={self.data['games'][k] for k in mapped}|{self.data['applications'][k] for k in apps}
                self.detection_reason=('Foreground' if self.data['foreground_only'] else 'Running')+(
                    ' · '+', '.join(['Steam '+v for v in mapped]+[Path(k.replace(chr(92),'/')).name for k in apps])[:180]
                    if targets else ' · no assigned game or app')
                if len(targets)>1:
                    # Pause retries until a single target has been stable for two full samples.
                    if self.conflict_status is None: self.conflict_status=self.status
                    self.candidate=None; self.samples=0; self.status='Multiple assigned games or applications running; profile unchanged'; return
                scheduled=scheduled_profile(self.data.get('schedule')) if not targets else None
                name=next(iter(targets)) if targets else scheduled or self.data['desktop']
                key='profile:'+name if targets else 'schedule:'+name if scheduled else 'desktop'
                if key!=self.candidate:
                    # Keep the previous job dormant during debounce. A confirmed change replaces it.
                    self.candidate=key; self.samples=1; return
                self.samples+=1
                if self.samples<2: return
                if self.conflict_status is not None:
                    self.status=self.conflict_status; self.conflict_status=None
                same=key==self.last
                self.last=key
                trigger='game' if mapped else 'application' if apps else 'schedule' if scheduled else 'desktop'
            if same:
                self._continue_screen()
                if self._wake and sleep_time()-self._wake[0]>1:
                    _,generation=self._wake
                    self._wake=None
                    try:
                        replay=self.controller.lights.resume(generation)
                        if replay:
                            with self.lock:
                                self.lighting_report=replay['lighting_report']
                                self._event(self.lighting_report['state'],self.active,self.lighting_report)
                    except (ValueError,OSError,RuntimeError):
                        with self.lock: self.status='Lighting did not resume. Verify devices and apply the desired profile.'
                return
            try: self.apply(name,automatic=True,trigger=trigger)
            except (OSError,ValueError,RuntimeError) as e:
                with self.lock: self.status='Profile switch failed: '+str(e)
    def start(self):
        if self.controller.demo: return
        def loop():
            while not self.closed.wait(3):
                if not self.controller.startup_done or not self.controller.external_startup_done: continue
                with self.lock: enabled=self.data['enabled'] and not self.startup_pending; has_games=bool(self.data['games']); has_apps=bool(self.data['applications'])
                if enabled:
                    try:
                        with self.lock: focused=self.data['foreground_only']
                        pid=foreground_pid() if focused else None
                        if focused and pid is None:
                            with self.lock:
                                self.candidate=None; self.samples=0
                                self.detection_reason='Foreground window unavailable. Switching paused. Turn off foreground-only detection to use launch and exit.'
                            continue
                        games=running_games(pid=pid) if has_games else ()
                        apps=running_applications(pid=pid) if has_apps else ()
                        with self.apply_lock:
                            if focused==self.data['foreground_only']: self.tick(games,apps)
                    except OSError:
                        with self.lock: self.status='Game or application process detection unavailable'
        self.thread=threading.Thread(target=loop,daemon=True,name='steam-game-profiles'); self.thread.start()
    def close(self):
        self.closed.set()
        if self.thread: self.thread.join(timeout=5)
