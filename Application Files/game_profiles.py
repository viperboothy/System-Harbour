"""Local Steam game detection and opt-in master lighting and manually applied cooling profiles. No Steam API or network."""
import json
import hashlib
from datetime import datetime
from copy import deepcopy
import os
from pathlib import Path
import re
import stat
import subprocess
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
_CONTAINERS=(dict,list)

def _snapshot(value):
    """Copy the mutable containers in the validated, JSON-only public state."""
    if type(value) is dict:
        result=value.copy()
        for k,v in value.items():
            if type(v) in _CONTAINERS:result[k]=_snapshot(v)
        return result
    if type(value) is list:return [_snapshot(v) if type(v) in _CONTAINERS else v for v in value]
    return value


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
    if 'presentation' in value:
        out['presentation']=validate_presentation(value['presentation'])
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

def running_games(proc=Path('/proc'),uid=None,pid=None,ignored=()):
    uid=os.getuid() if uid is None else uid
    found=set()
    for p in ([Path(proc)/str(pid)] if pid is not None else Path(proc).iterdir()):
        if not p.name.isdigit(): continue
        try:
            if p.stat().st_uid!=uid: continue
            if ignored and set(running_applications(proc,uid,p.name))&set(ignored):
                continue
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

# Desktop composition is independent of Kraken I/O. Links are for editing only.
LCD_TEMPLATES=('classic','dual','cooling','gaming','usage','clock','image','gif','minimal','custom')
LCD_SOURCES=('cpu','gpuCore','gpuHotspot','gpuMemory','cpuLoad','gpuLoad','memoryPercent',
             'vramPercent','liquid','pump','rad','rpm','power','fps')


def validate_lcd_layout(row):
    fields={'name','template','primary','secondary','font','size','x','y','accent','text','background',
            'gauge','graph','rotation','caption','day','night','start','end'}
    if not isinstance(row,dict) or set(row)!=fields:
        raise ValueError('Invalid layout fields.')
    for field in ('name','caption'):
        text=row[field]
        if (not isinstance(text,str) or len(text)>(48 if field=='name' else 24)
                or text!=text.strip() or not text.isprintable() or (field=='name' and not text)):
            raise ValueError('Use a short single-line name and optional caption.')
    if (row['template'] not in LCD_TEMPLATES or row['primary'] not in LCD_SOURCES
            or row['secondary'] not in LCD_SOURCES or row['font'] not in ('sans-serif','serif','monospace')
            or type(row['gauge']) is not bool or type(row['graph']) is not bool):
        raise ValueError('Choose supported sensors, template and typeface.')
    for field,lo,hi in [('size',48,144),('x',-90,90),('y',-90,90),('day',0,100),('night',0,100)]:
        if type(row[field]) is not int or not lo<=row[field]<=hi:
            raise ValueError(f'{field} must be a whole number from {lo} to {hi}.')
    if type(row['rotation']) is not int or row['rotation'] not in (0,90,180,270):
        raise ValueError('Choose a quarter turn, half turn, or no rotation.')
    for field in ('accent','text','background'):
        if not isinstance(row[field],str) or not re.fullmatch('#[0-9a-fA-F]{6}',row[field]):
            raise ValueError('Choose valid RGB colours.')
    schedule_settings(dict(profile='layout',start=row['start'],end=row['end']),{'layout'})
    return dict(row)


def validate_lcd_workspace(value):
    if (not isinstance(value,dict) or set(value)!={'layouts','links'} or not isinstance(value['layouts'],list)
            or len(value['layouts'])>48 or not isinstance(value['links'],dict) or len(value['links'])>100):
        raise ValueError('Choose up to 48 layouts and 100 profile links.')
    layouts=[validate_lcd_layout(row) for row in value['layouts']]
    names={row['name'] for row in layouts}
    if len({name.casefold() for name in names})!=len(layouts):
        raise ValueError('Choose a distinct layout name.')
    for name,layout in value['links'].items():
        if (not isinstance(name,str) or not 1<=len(name)<=60 or not name.isprintable()
                or name in ('__proto__','prototype','constructor')
                or not isinstance(layout,str) or layout not in names):
            raise ValueError('Link a saved layout to a profile.')
    return dict(layouts=layouts,links=dict(value['links']))


def brightness_at(schedule,now=None):
    return schedule['night'] if scheduled_profile({**schedule,'profile':True},now) else schedule['day']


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


def extended_rules(value, profiles, applications):
    """Explicit, local additions to the 1.9 assignment map. No actions or permissions."""
    if not isinstance(value,dict) or set(value)-{'gamescope','resume','devices','nonsteam','launchers'}:
        raise ValueError('Unsupported automation rule.')
    result={}
    for key in ('gamescope','resume'):
        if key in value:
            if not isinstance(value[key],str) or value[key] not in profiles:
                raise ValueError('Choose a profile for this session rule.')
            result[key]=value[key]
    devices=value.get('devices',{})
    if (not isinstance(devices,dict) or len(devices)>16 or any(
            not isinstance(d,str) or not re.fullmatch('liquidctl-[a-f0-9]{32}',d)
            or not isinstance(n,str) or n not in profiles for d,n in devices.items())):
        raise ValueError('Choose a supported monitored device and a saved profile.')
    if devices:result['devices']=dict(devices)
    for key in ('nonsteam','launchers'):
        choices=value.get(key,[])
        if (not isinstance(choices,list) or len(choices)>100 or any(not application_id(k) for k in choices)
                or len(set(choices))!=len(choices)):
            raise ValueError('Choose distinct, exact application identities.')
        if key=='nonsteam' and any(k not in applications for k in choices):
            raise ValueError('Assign the non-Steam executable to a profile first.')
        if key=='launchers' and any(k in applications for k in choices):
            raise ValueError('Remove a launcher assignment before ignoring the launcher.')
        if choices:result[key]=list(choices)
    return result


def gamescope_session(environ=None):
    """A session hint, not a claim of focus or Steam game activity."""
    env=os.environ if environ is None else environ
    return any('gamescope' in env.get(key,'').casefold().split(':')
               for key in ('XDG_CURRENT_DESKTOP','XDG_SESSION_DESKTOP'))


def connected_profiles(controller,snapshot,required=None):
    """Current selected, unambiguous USB sensors only. A miss is not a rescan."""
    from hardware_capabilities import device_catalogue
    if (not snapshot or snapshot.get('busy') or snapshot.get('stale')
            or ('sensor_generation' in snapshot and snapshot['sensor_generation']!=getattr(controller,'sensor_generation',None))
            or getattr(controller,'override',False)):
        return None
    catalogue=device_catalogue(getattr(controller,'devices',()),{})
    names={d['model']:d['identity'] for d in catalogue if d['available'] and 'monitoring' in d['features']}
    found={}
    uncertain=False
    for role in ('nzxt-kraken','nzxt-fan-hub'):
        reading=snapshot.get('readings',{}).get(role,{})
        device=reading.get('device')
        selected=getattr(controller,'selected',{}).get(role)
        if not selected or selected not in names:continue
        identity=names[selected]
        if required is not None and identity not in required:continue
        if not device and not reading:continue
        stamp=reading.get('timestamp')
        if (device!=selected or reading.get('ok') is not True or not reading.get('values') or type(stamp) not in (float,int)
                or not 0<=time.time()-stamp<=12):
            # An ambiguous *bound* reading pauses switching. Other devices
            # may still be listed for review or used by their own rules.
            if required is not None:return None
            uncertain=True
            continue
        found[identity]=device
    return None if uncertain and not found else found


def validate_presentation(value):
    if (not isinstance(value,dict) or set(value)!={'template','monitoring','brightness'}
            or value['template'] not in (*LCD_TEMPLATES,'off')
            or value['monitoring'] not in ('normal','detailed','reduced')
            or type(value['brightness']) is not int or not 0<=value['brightness']<=100):
        raise ValueError('Choose a supported display and monitoring preference.')
    return dict(value)


EXAMPLES={
    'Desktop':(35,50,'clock','fixed','normal','balanced'),
    'Gaming':(100,100,'dual','rainbow','detailed','performance'),
    'Cinema':(0,10,'image','fixed','reduced','quiet'),
    'Overnight':(0,0,'off','fixed','reduced','quiet'),
}


def example_profile(key):
    if not isinstance(key,str) or key not in EXAMPLES:
        raise ValueError('Choose a profile example.')
    rgb,level,template,effect,monitoring,preset=EXAMPLES[key]
    return {**default_profile(),'brightness':rgb,'off':rgb==0,'effect':effect,
            'cooling':{**default_cooling(),'preset':preset,'gpu':False,'caseFans':False,'radiator':False},
            'presentation':dict(template=template,monitoring=monitoring,brightness=level),
            'brightnessEnabled':False,'displayEnabled':False}


class GameProfiles:
    def __init__(self,controller,snapshot=None):
        self._snapshot=snapshot
        self._last_sleep=sleep_time()
        self._resumed=False
        self.decision=None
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
        self._dimmer=None
        self.dimmer_status='Brightness schedule off.'
        self.events=[]
        self.event_revision=0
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
            self._stop_brightness()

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
            self._stop_brightness()
            self.status='Recovered valid profiles. Automation is off. Original retained in backups as '+saved.name+'.'
            return self.state()
    @staticmethod
    def validate(d):
        if not isinstance(d,dict) or not isinstance(d.get('profiles'),dict) or not isinstance(d.get('games'),dict) or type(d.get('enabled')) is not bool: raise ValueError('Invalid profiles.')
        if 'schema' in d and (type(d['schema']) is not int or d['schema']!=1):
            raise ValueError('Unsupported profile format. Keep the original file.')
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
        if 'automation' in d:
            rules=extended_rules(d['automation'],profiles,applications)
            if rules:out['automation']=rules
        return out
    def state(self,known_library=None):
        with self.lock:
            # Do not send large graphics with profile lists or recurring status polls.
            library_revision=f'{self.revision}.{self.event_revision}'
            library={}
            if known_library!=library_revision:
                profiles={name:{**{k:v for k,v in p.items() if k!='display'},**({'display':display_summary(p['display'])} if 'display' in p else {})} for name,p in self.data['profiles'].items()}
                library={**self.data,'profiles':profiles,'events':self.events}
            screen=self.data['profiles'].get(self.active,{}).get('display')
            matched=(screen['device']==getattr(self.controller,'selected',{}).get('nzxt-kraken')) if screen else None
            return _snapshot({**library,'library_revision':library_revision,'display_matches':matched,'status':self.status,'active':self.active,'cooling_status':self.cooling_status,'switch_revision':self.switch_revision,
                             'lighting_dashboard':self.lighting_dashboard,'trigger':self.trigger,'lighting_report':self.lighting_report,
                             'decision':self.decision,'debounce_samples':min(2,self.samples),
                             'gamescope_session':gamescope_session(),
                             'foreground_supported':foreground_supported(),'detection_reason':self.detection_reason,
                             'brightness_scheduled':bool(self._dimmer),'dimmer_status':self.dimmer_status,
                             'hold':self.hold,'recovery':self.recovery,'profile_revision':self.revision,
                             'display_revision':self.display_revision,'display_status':self.display_status})
    def save(self,d,capture=None,expected_revision=None):
        with self.apply_lock,self.lock:
            if self.recovery: raise ValueError(self.status)
            if expected_revision is not None and (type(expected_revision) is not int or expected_revision!=self.revision):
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
                    for key in ('brightnessEnabled','displayEnabled','individualLighting','presentation'):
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
            # Only edit_rules creates a new binding. Ordinary profile edits
            # preserve rules and drop references to removed targets.
            if isinstance(d,dict) and isinstance(d.get('profiles'),dict) and isinstance(d.get('applications',{}),dict):
                rules=deepcopy(self.data.get('automation',{}))
                for field in ('gamescope','resume'):
                    if field in rules and rules[field] not in d['profiles']:del rules[field]
                if 'devices' in rules:rules['devices']={k:v for k,v in rules['devices'].items() if v in d['profiles']}
                if 'nonsteam' in rules:rules['nonsteam']=[k for k in rules['nonsteam'] if k in d.get('applications',{})]
                if 'launchers' in rules:rules['launchers']=[k for k in rules['launchers'] if k not in d.get('applications',{})]
                d={**d,'automation':rules}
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

    def automation_edit(self,data):
        """Edit profiles under revision control. No hardware commands on this path."""
        with self.apply_lock,self.lock:
            if self.recovery:raise ValueError(self.status)
            if type(data.get('revision')) is not int or data['revision']!=self.revision:
                raise ValueError('Profiles changed. Review your choices again.')
            op=data['operation']
            next_data=deepcopy(self.data)
            profiles=next_data['profiles']
            name=data.get('name')
            if op=='add_example' and set(data)=={'operation','name','example','revision'}:
                if (not isinstance(name,str) or not name.isprintable() or not name.strip() or name!=name.strip()
                        or any(n.casefold()==name.casefold() for n in profiles)):
                    raise ValueError('Enter a distinct profile name. Existing profiles stay unchanged.')
                profiles[name]=example_profile(data['example'])
            elif op=='edit_presentation' and set(data)=={'operation','name','presentation','revision'}:
                if not isinstance(name,str) or name not in profiles:
                    raise ValueError('Choose a profile for the design.')
                if data['presentation'] is None:profiles[name].pop('presentation',None)
                else:profiles[name]['presentation']=validate_presentation(data['presentation'])
            elif op=='edit_rules' and set(data)=={'operation','rules','revision'}:
                rules=extended_rules(data['rules'],profiles,next_data['applications'])
                old=self.data.get('automation',{}).get('devices',{})
                # Missing devices may keep an existing binding, never acquire one.
                for key,profile in rules.get('devices',{}).items():
                    if old.get(key)!=profile and key not in (self.connections() or {}):
                        raise ValueError('The selected device must still have fresh readings.')
                if rules:next_data['automation']=rules
                else:next_data.pop('automation',None)
            else:raise ValueError('Choose one supported profile edit.')
            next_data=self.validate(next_data)
            self._persist(next_data)
            self.data=next_data
            if op=='edit_rules':
                self._resumed=False
                self.decision=None
                self.candidate=None
                self.samples=0
                self._last_sleep=sleep_time()
                self._wake=None
            return self.state()

    def connections(self,required=None):
        if self._snapshot is None:return {}
        try:return connected_profiles(self.controller,self._snapshot(),required)
        except (AttributeError,OSError,KeyError,TypeError,ValueError,RuntimeError):return None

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
                rules=data.get('automation',{})
                for key in ('gamescope','resume'):
                    if rules.get(key)==source:rules[key]=destination
                if 'devices' in rules:rules['devices']={k:destination if v==source else v for k,v in rules['devices'].items()}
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
                if self.decision and self.decision['target']==source:self.decision['target']=destination
                if self.active==source:
                    self.active=destination
                    if self.hold: self.hold['name']=destination
                    if self._screen_job: self._screen_job['target']=destination
                    if self.display_status: self.display_status['target']=destination
                    self.status='Active profile renamed to '+destination+'. Hardware unchanged.'
                for field in ('candidate','last'):
                    key=getattr(self,field)
                    if key in (prefix+':'+source for prefix in ('profile','schedule','gamescope','device','resume')):
                        setattr(self,field,key.split(':',1)[0]+':'+destination)
            return self.state()

    def _reset_detector(self):
        self._last_sleep=sleep_time()
        self._resumed=False
        self.decision=None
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

    def brightness_schedule(self,data):
        """Session-only consent. No I/O while arming and no new polling worker."""
        with self.apply_lock,self.lock:
            if data=={'operation':'stop_brightness_schedule'}:
                self._dimmer=None
                self.dimmer_status='Schedule stopped. Last brightness retained.'
                return self.state()
            if (set(data)!={'operation','confirmed','name','device','day','night','start','end','revision'}
                    or data['operation']!='brightness_schedule' or data['confirmed'] is not True
                    or type(data['revision']) is not int or data['revision']!=self.revision):
                raise ValueError('Review the current profile and confirm this schedule.')
            for key in ('day','night'):
                if type(data[key]) is not int or not 0<=data[key]<=100:
                    raise ValueError('Choose brightness from 0 to 100%.')
            schedule_settings(dict(profile=data['name'],start=data['start'],end=data['end']),self.data['profiles'])
            c=self.controller
            job=self._screen_job
            if (not self._schedule_ready(data) or self.candidate!=self.last or self.samples<2
                    or not job or job['pending'] or job['target']!=self.active
                    or job['edit']!=c.lcd_edit_id or job['connection']!=c.lcd_reconnect_id
                    or not (self.display_status or {}).get('brightness_applied')):
                raise ValueError('Requires a stable active automatic profile with approved, accepted brightness and the same Kraken.')
            self._dimmer={**data,'edit':c.lcd_edit_id,'connection':c.lcd_reconnect_id,
                          'sleep':sleep_time(),'last':self.display_status['brightness']}
            self.dimmer_status='Scheduled for '+self.active+' until this session or device changes.'
            return self.state()

    def _automation_paused(self):
        return (self.closed.is_set() or getattr(self.controller,'setup_pending',False)
                or bool(getattr(self.controller,'startup_blocked','')))

    def _schedule_ready(self,spec):
        c=self.controller
        p=self.data['profiles'].get(self.active,{})
        return (not self.recovery and not self.hold and not self._automation_paused() and not self.startup_pending
                and self.data['enabled'] and self.data['auto_brightness'] and spec['name']==self.active
                and self.revision==spec['revision'] and p.get('brightnessEnabled',True)
                and spec['device'] and spec['device']==p.get('display',{}).get('device')
                and spec['device']==getattr(c,'selected',{}).get('nzxt-kraken')
                and getattr(c,'kraken_initialized',False) and not getattr(c,'_lcd_test',None)
                and not getattr(getattr(c,'radiator_boost',None),'active',False))

    def _run_brightness_schedule(self,now=None):
        # Called under apply_lock only after stable debounce. Never retry a
        # failed command or issue image, fan or lighting operations here.
        with self.lock:
            spec=self._dimmer
            if not spec:return
            c=self.controller
            if (not self._schedule_ready(spec) or spec['edit']!=c.lcd_edit_id
                    or spec['connection']!=c.lcd_reconnect_id or abs(sleep_time()-spec['sleep'])>1):
                self._stop_brightness()
                return
            level=brightness_at(spec,now)
            if spec['last']==level:return
        try:
            result=c.profile_screen({'device':spec['device'],'brightness':level,'record':None},
                                    {'brightness'},spec['edit'],expected_connection=spec['connection'])
            ok=result.get('brightness',('failed',))[0]=='accepted'
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            ok=False
        with self.lock:
            if not ok:
                self._stop_brightness()
                self.dimmer_status='Brightness unconfirmed. Schedule stopped. Verify the LCD.'
                return
            spec['last']=level
            self.dimmer_status=f'Scheduled {level}% accepted. Check the physical display.'
            if self.display_status:
                self._publish_screen({**self.display_status,'brightness':level,'message':self.dimmer_status})
            self._event('unchanged')

    def _stop_brightness(self):
        if self._dimmer:
            self._dimmer=None
            self.dimmer_status='Schedule ended after a profile, session or display change.'

    def _clear_screen(self):
        """Called with the profile and apply locks held. Invalidate even a successful job on edits."""
        self._screen_job=None
        self._stop_brightness()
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
        self.event_revision+=1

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
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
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
        if not job or not job['wanted'] or not job['display'] or self._automation_paused(): return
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
            if (self._automation_paused() or not self.data['enabled'] or name!=self.active or not self._screen_job or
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
                if self.closed.is_set():raise ValueError('Profile switching has stopped.')
                if automatic and self._automation_paused():
                    raise ValueError('Automatic switching paused until setup is complete.')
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
                self._stop_brightness()
                self._screen_job=self._new_screen_job(name,profile) if follow else None
            lighting_skipped=profile.get('lightingEnabled') is False
            display_result=self._screen_attempt(self._screen_job) if follow else None
            # Shutdown or a settings recovery warning can arrive during an LCD transfer.
            if self.closed.is_set() or (automatic and self._automation_paused()):
                with self.lock:self._clear_screen()
                raise ValueError('Profile switching stopped before lighting. Check the display.')
            try:
                result={'ok':True,'results':[],'sync_summary':'Lighting not included in this profile.'} if lighting_skipped else self.controller.action('sync_rgb',settings)
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                result={'ok':False,'results':[],'sync_summary':'RGB controller unavailable. Review Lighting.'}
            if display and not automatic and (mode or brightness) and not self.closed.is_set():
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
                if self._automation_paused():
                    self._clear_screen()
                    self._wake=None
                    self.candidate=None;self.samples=0;self.decision=None
                    return
                if self.startup_pending or not self.data['enabled'] or self.recovery:return
                self.decision=None
                if self.hold:
                    if self.hold['until'] is None or time.time()<self.hold['until']: return
                    self._reset_detector()
                changes=self.data.get('automation',{})
                sampled_sleep=sleep_time()
                if 'resume' in changes and sampled_sleep-self._last_sleep>1:
                    self._resumed=True
                self._last_sleep=sampled_sleep
                mapped=sorted(set(ids)&self.data['games'].keys())
                apps=sorted((set(applications)-set(changes.get('launchers',())))&self.data['applications'].keys())
                targets={self.data['games'][k] for k in mapped}|{self.data['applications'][k] for k in apps}
                nonsteam=bool(set(apps)&set(changes.get('nonsteam',())))
                detected=', '.join(['Steam '+v for v in mapped]+[Path(k.replace(chr(92),'/')).name for k in apps])[:180]
                self.detection_reason=('Foreground' if self.data['foreground_only'] else 'Running')+(
                    ' · '+detected if targets else ' · no assigned game or app')
                if targets:self._resumed=False
                if len(targets)>1:
                    # Pause retries until a single target has been stable for two full samples.
                    if self.conflict_status is None: self.conflict_status=self.status
                    self.candidate=None; self.samples=0; self.status='Multiple assigned games or applications running; profile unchanged'; return
                scheduled=scheduled_profile(self.data.get('schedule')) if not targets else None
                matches=set()
                if not targets and changes.get('devices'):
                    present=self.connections(changes['devices'])
                    if present is None:
                        self.candidate=None;self.samples=0
                        self.detection_reason='Device readings unavailable. Waiting for fresh monitoring before switching.'
                        return
                    matches={v for k,v in changes['devices'].items() if k in present}
                    if matches:self._resumed=False
                    if len(matches)>1:
                        self.candidate=None;self.samples=0
                        self.detection_reason='Connected devices request different profiles. Selection unchanged.'
                        return
                # Higher-priority work consumes a wake event. It must not launch
                # a delayed resume profile after the user has left a game.
                if scheduled:self._resumed=False
                if targets:
                    name=next(iter(targets))
                    trigger='game' if mapped else 'nonsteam' if nonsteam else 'application'
                    key='profile:'+name
                elif matches:
                    name=next(iter(matches));trigger='device';key='device:'+name
                elif scheduled:
                    name=scheduled;trigger='schedule';key='schedule:'+name
                elif self._resumed and changes.get('resume'):
                    name=changes['resume'];trigger='resume';key='resume:'+name
                elif changes.get('gamescope') and gamescope_session():
                    name=changes['gamescope'];trigger='gamescope';key='gamescope:'+name
                else:
                    name=self.data['desktop'];trigger='desktop';key='desktop'
                self.decision={'target':name,'trigger':trigger,'reason':self.detection_reason if targets else
                    {'device':'A selected device has fresh readings.','schedule':'In the local time window.',
                     'resume':'Resume detected. Waiting for higher-priority activity.',
                     'gamescope':'Gamescope session hint present. Gaming Mode is unconfirmed.',
                     'desktop':'No higher priority assignment matched.'}[trigger]}
                # Never attribute a session to an overlapping process, shared
                # profile, executable label or path. The local timeline scopes
                # this pseudonym again for each explicit recording opt-in.
                if len(mapped)+len(apps)==1 and (mapped or nonsteam):
                    ref='steam:'+mapped[0] if mapped else apps[0]
                    self.decision['game_ref']=hashlib.sha256(ref.encode()).hexdigest()[:32]
                if key!=self.candidate:
                    # Keep the previous job dormant during debounce. A confirmed change replaces it.
                    self.candidate=key; self.samples=1; return
                self.samples+=1
                if self.samples<2: return
                if self.conflict_status is not None:
                    self.status=self.conflict_status; self.conflict_status=None
                same=key==self.last
                self.last=key
            if same:
                self._continue_screen()
                self._run_brightness_schedule()
                if self._wake and not self._automation_paused() and sleep_time()-self._wake[0]>1:
                    _,generation=self._wake
                    self._wake=None
                    try:
                        replay=self.controller.lights.resume(generation)
                        if replay:
                            with self.lock:
                                self.lighting_report=replay['lighting_report']
                                self._event(self.lighting_report['state'],self.active,self.lighting_report)
                    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
                        with self.lock: self.status='Lighting did not resume. Verify devices and apply the desired profile.'
                return
            try: self.apply(name,automatic=True,trigger=trigger)
            except (OSError,ValueError,RuntimeError) as e:
                with self.lock: self.status='Profile switch failed: '+str(e)
    def start(self):
        if self.controller.demo or getattr(self.controller,'startup_blocked',''): return
        def loop():
            while not self.closed.wait(3):
                if (not self.controller.startup_done or not self.controller.external_startup_done
                        or self._automation_paused()): continue
                with self.lock: enabled=self.data['enabled'] and not self.startup_pending; has_games=bool(self.data['games']); has_apps=bool(self.data['applications'])
                if enabled:
                    try:
                        with self.lock:
                            focused=self.data['foreground_only']
                            ignored=self.data.get('automation',{}).get('launchers',())
                            revision=self.revision
                        pid=foreground_pid() if focused else None
                        if focused and pid is None:
                            with self.lock:
                                self.candidate=None; self.samples=0;self.decision=None
                                self.detection_reason='Foreground window unavailable. Switching paused. Turn off foreground-only detection to use launch and exit.'
                            continue
                        games=running_games(pid=pid,ignored=ignored) if has_games else ()
                        apps=running_applications(pid=pid) if has_apps else ()
                        with self.apply_lock:
                            if revision==self.revision and focused==self.data['foreground_only']: self.tick(games,apps)
                    except (OSError,ValueError,subprocess.SubprocessError):
                        with self.lock:
                            self.candidate=None;self.samples=0;self.decision=None
                            self.status='Game or application process detection unavailable'
        self.thread=threading.Thread(target=loop,daemon=True,name='steam-game-profiles'); self.thread.start()
    def close(self):
        self.closed.set()
        if self.thread: self.thread.join(timeout=5)
