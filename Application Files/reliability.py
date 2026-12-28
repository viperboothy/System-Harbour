"""Local reliability tools and explicitly qualified startup of the existing GPU service."""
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

VERSION='1.9.0-beta.44'
MAX_BACKUP=70*1024*1024


def finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def validation_summary(data):
    """Recompute evidence from samples; never grant cooling approval."""
    if not isinstance(data,dict): raise ValueError('Invalid recording.')
    rows=data.get('samples',[])
    if not isinstance(rows,list) or len(rows)>2400 or any(not isinstance(r,dict) for r in rows):
        raise ValueError('Invalid samples.')
    valid=[r for r in rows if finite(r.get('t'))]
    if any(b['t']<=a['t'] for a,b in zip(valid,valid[1:])): raise ValueError('Sample timestamps out of order.')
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
    if path.is_symlink() or path.stat().st_size>limit: raise ValueError('Invalid or oversized local file.')
    from game_profiles import unique_keys
    return json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique_keys)


def history(config,demo):
    folder=Path(config)/('demo-session-reports' if demo else 'session-reports')
    out=[]
    if not folder.is_dir(): return out
    for path in sorted(folder.glob('system-harbour-session-*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:30]:
        try:
            d=read_json(path,6*1024*1024)
            if d.get('schema')!=1 or d.get('demo') is not demo: continue
            out.append({'file':path.name,'title':str(d.get('title','Recording'))[:100],'started':d.get('started'),'gpu':d.get('gpuPCI'),'identity':d.get('identity'),'summary':validation_summary(d)})
        except (OSError,ValueError,TypeError,AttributeError): continue
    return out


def prefix(demo): return 'demo-' if demo else ''


def clean_preferences(d):
    from portable import PortableController
    d=PortableController.validate_control_preferences(d)
    # Imported drafts cannot confer approvals or enable startup actions.
    return {k:v for k,v in d.items() if k not in ('authorisationDraft','rememberAuthorisationSelections','gpuRememberAdmin','gpuAutoSave','rememberLCD','extAutoConfig','extReadRam','gpuDraft','setupCompleted','masterRadiatorStop','gpuSafetyAdvisories')}


def validate_backup(d,demo):
    from game_profiles import GameProfiles
    if not isinstance(d,dict) or set(d)!={'schema','demo','profiles','controls'} or d['schema']!=1 or d['demo'] is not demo: raise ValueError('Invalid backup or wrong simulation mode.')
    profiles=GameProfiles.validate(d['profiles']); profiles['enabled']=False
    profiles['auto_static']=profiles['auto_display']=profiles['auto_brightness']=False
    return dict(schema=1,demo=demo,profiles=profiles,controls=clean_preferences(d['controls']))


def backup_folder(config,demo):
    p=Path(config)/(prefix(demo)+'backups')
    if p.is_symlink(): raise ValueError('Backup folder is a symlink; use a local directory.')
    p.mkdir(mode=0o700,parents=True,exist_ok=True); return p


def write_backup(config,demo,profiles,controls):
    d=validate_backup(dict(schema=1,demo=demo,profiles=profiles,controls=controls),demo)
    payload=json.dumps(d,allow_nan=False,indent=2)
    if len(payload.encode())>MAX_BACKUP: raise ValueError('Backup too large.')
    fd,name=tempfile.mkstemp(prefix='system-harbour-backup-',suffix='.json',dir=backup_folder(config,demo))
    try:
        with os.fdopen(fd,'w') as f: f.write(payload); f.flush(); os.fsync(f.fileno())
    except BaseException:
        Path(name).unlink(missing_ok=True); raise
    return Path(name)


def stage_backup(config,demo,d):
    data=validate_backup(d,demo)
    p=Path(config)/(prefix(demo)+'pending-restore.json')
    ManagedRGB.atomic_json(p,data)
    return p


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


def apply_pending(config,demo):
    """Before loading controllers: validate all, back up previous files, roll back on error."""
    config=Path(config); p=config/(prefix(demo)+'pending-restore.json')
    if not p.exists(): return ''
    d=validate_backup(read_json(p),demo)
    from game_profiles import default_profile, GameProfiles, store_identity
    paths={k:config/(prefix(demo)+name) for k,name in [('profiles','game-profiles.json'),('controls','controls.json')]}
    old={'controls':read_json(paths['controls']) if paths['controls'].exists() else None,'profiles':None}
    damaged=None
    if store_identity(paths['profiles']) is not None:
        try:
            current=read_json(paths['profiles'])
            GameProfiles.validate(current)
            old['profiles']=current
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            damaged=archive_original(paths['profiles'],demo)
    previous=write_backup(config,demo,old['profiles'] or {'profiles':{'Default':default_profile()},'games':{},'applications':{},'desktop':'Default','enabled':False},old['controls'] or {})
    # Disable a previously configured local startup profile on restore, too.
    startup=config/(prefix(demo)+'startup-profile.json')
    old_start=read_json(startup) if startup.exists() else None
    gpu_start=config/(prefix(demo)+'startup-gpu.json')
    old_gpu_start=read_json(gpu_start,16384) if gpu_start.exists() else None
    try:
        for k,path in paths.items(): ManagedRGB.atomic_json(path,d[k])
        ManagedRGB.atomic_json(startup,{'enabled':False,'name':'Default'})
        gpu_start.unlink(missing_ok=True)
        p.unlink()
    except OSError:
        for path,value in [(paths[k],v) for k,v in old.items()]+[(startup,old_start),(gpu_start,old_gpu_start)]:
            if damaged and path==paths['profiles']:
                os.replace(damaged,path)
            elif value is None: path.unlink(missing_ok=True)
            else: ManagedRGB.atomic_json(path,value)
        raise
    return 'Backup restored. Previous configuration saved to '+str(previous)+'. '+('Damaged profiles retained as '+damaged.name+'. ' if damaged else '')+'Automation and approvals require reconfiguration.'


def startup_settings(config,demo):
    try:
        d=read_json(Path(config)/(prefix(demo)+'startup-profile.json'),4096)
        if type(d.get('enabled')) is bool and isinstance(d.get('name'),str) and 0<len(d['name'])<=60:
            return {'enabled':d['enabled'],'name':d['name'],**({'desktop':True} if d.get('desktop') is True else {})}
    except (OSError,ValueError,AttributeError): pass
    return {'enabled':False,'name':'Default'}


def save_startup(config,demo,d,profiles):
    if (not isinstance(d,dict) or set(d) not in ({'enabled','name'},{'enabled','name','desktop'})
            or type(d.get('desktop',False)) is not bool or type(d['enabled']) is not bool
            or not isinstance(d['name'],str) or d['name'] not in profiles):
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
            if p.recovery:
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
    r,m,rpm=(obs.get(k) for k in ('pwm_raw','pwm_max','fan_rpm'))
    return (finite(obs.get('hotspot')) and 0<obs['hotspot']<70 and
            finite(obs.get('memory_temperature')) and 0<obs['memory_temperature']<90 and
            finite(obs.get('utilization')) and 0<=obs['utilization']<=20 and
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
            if (isinstance(d,dict) and set(d)=={'schema','name','signature','identity','spec'} and d['schema']==1
                and isinstance(d['name'],str) and isinstance(d['signature'],str)
                and isinstance(d['identity'],dict) and isinstance(d['identity'].get('pci'),str)
                and isinstance(d['spec'],dict) and set(d['spec'])=={'points','zero'} and d['spec']['zero'] is False):
                return d
        except (OSError,ValueError,TypeError): pass
        return None

    def state(self):
        with self.lock:
            d=self.record()
            return {'enabled':bool(d) and not self.c.demo,'profile':d['name'] if d else '',
                    'pci':d['identity']['pci'] if d else '', 'message':self.message,
                    'attempted':self.attempted,'available':not self.c.demo}

    def profile(self):
        start=startup_settings(self.c.config,self.c.demo); state=self.p.state()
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
            state=gpu.systemwide_status(); detail=state.get('detail',{})
            if not (state.get('state')=='active' and state.get('holding') is True and detail.get('pci')==pci
                    and detail.get('profile')==spec and detail.get('response_state')=='matching'):
                raise ValueError('Start the exact startup profile curve using background GPU cooling. Wait for its verified matching fan response, then enable auto-start.')
            dev=gpu.amd_device(pci)
            obs=gpu.fan_observation(dev)
            if (gpu.detected_conflicts() or not startup_gpu_idle(obs)
                    or (gpu.parse_curve(gpu.read(gpu.curve_path(pci))) or {}).get('points')!=spec['points']
                    or not gpu.supervised_match(obs,gpu.curve_duty(spec['points'],obs['hotspot']),False,False)[1]):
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
                    if not startup_gpu_idle(gpu.fan_observation(gpu.amd_device(identity['pci']))):
                        raise ValueError('GPU is not confirmed idle or required telemetry is unavailable.')
                    # Use only the already installed fixed root helper. It independently
                    # revalidates curve, conflicts, recovery, and the 40-second response.
                    # The "permanent" sentinel refuses to fall back to a password prompt.
                    from cooling_tools import mark_recovery
                    mark_recovery(self.c.config,identity['pci'],'systemwide_start',automatic=True)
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
    mem=next((line.split()[1] for line in read(Path('/proc/meminfo')).splitlines() if line.startswith('MemTotal:')),None)
    storage=[]
    for p in sorted(Path('/sys/block').glob('*')):
        if p.name.startswith(('loop','ram','zram','dm-')): continue
        size=read(p/'size')
        storage.append({'device':p.name,'model':read(p/'device/model') or 'Unavailable','bytes':int(size)*512 if size.isdigit() else None,'health':'Not checked'})
    from gpu_cooling import gpus
    return {'demo':False,'cpu':cpu,'memory_gib':round(int(mem)/1024**2,1) if mem and mem.isdigit() else None,'os':platform.freedesktop_os_release().get('PRETTY_NAME','Linux'),'kernel':platform.release(),'motherboard':motherboard(),'gpu':[{k:g.get(k) for k in ('name','pci','driver','vendor')} for g in gpus()],'storage':storage,'coolers':[{'name':d.get('name'),'caps':d.get('caps'),'usable':d.get('usable')} for d in controller.devices],'ram':[{k:r.get(k) for k in ('Locator','Manufacturer','Part Number','Size','Type')} for r in (controller.external.inventory or {}).get('ram',[])]}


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
    """Deliberately limited inventory, no raw logs, paths, serials, tokens or profile names."""
    inv=inventory(c)
    def model(v):
        if not isinstance(v,str): return None
        # Do not include path-like fields, newlines or possible credentials.
        if any(x in v for x in ('/','\\','\n','\r','@','=')): return 'Omitted'
        return v[:160]
    def fields(row,keys): return {k:model(row.get(k)) for k in keys}
    return {'schema':1,'version':VERSION,'demo':bool(c.demo),'os':model(inv.get('os')),'kernel':model(inv.get('kernel')),
            'cpu':model(inv.get('cpu')),'memory_gib':inv.get('memory_gib'),
            'motherboard':fields(inv.get('motherboard',{}),('board_vendor','board_name','board_version','bios_version')),
            'gpu':[fields(g,('name','driver','vendor')) for g in inv.get('gpu',[])],
            'coolers':[{'name':model(d.get('name')),'usable':d.get('usable') is True} for d in inv.get('coolers',[])],
            'storage':[{'model':model(d.get('model')),'bytes':d.get('bytes')} for d in inv.get('storage',[])],
            'discovery':{'completed':bool(getattr(c,'scanned',False)),'successful':bool(getattr(c,'scan_ok',False))},
            'dependencies':{'python':platform.python_version(),'liquidctl_available':bool(c.binary),'smartctl_available':bool(shutil.which('smartctl'))},
            'note':'Limited local inventory. No raw logs or cooling validation. Review before sharing.'}


def save_diagnostic(config,demo,report):
    if not isinstance(report,dict) or report.get('schema')!=1 or report.get('demo') is not demo or report.get('version')!=VERSION:
        raise ValueError('Generate a diagnostic report first.')
    payload=json.dumps(report,allow_nan=False,indent=2)
    if len(payload.encode())>256*1024: raise ValueError('Diagnostic report too large.')
    folder=Path(config)/(prefix(demo)+'diagnostics')
    if folder.is_symlink(): raise ValueError('Diagnostic folder is a symlink.')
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
            or type(row['day']) is not int or not isinstance(row['source'], str)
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
            or type(d['last']) is not int or not isinstance(d['rows'], list)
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
    if (not isinstance(action,str) or action not in fields
            or set(data) != {'operation','action','source'} | fields[action]
            or data['operation'] != 'health_trends'
            or not isinstance(data['source'], str) or not 1 <= len(data['source']) <= 1024):
        raise ValueError('Invalid trend request.')
    if action in ('save','clear') and data['confirmed'] is not True:
        raise ValueError('Confirm this local trend change first.')
    source = hashlib.sha256(data['source'].encode('utf-8')).hexdigest()[:32]
    with _TREND_LOCK:
        if path.is_symlink():
            raise ValueError('Invalid local trend file.')
        if action=='clear':
            path.unlink(missing_ok=True)
        d = _load_trends(path)
        if action=='save':
            if type(data['days']) is not int or data['days'] not in _TREND_DAYS:
                raise ValueError('Choose a supported retention period.')
            d.update(days=data['days'], revision=str(time.time_ns()))
        previous = len(d['rows'])
        rows = d['rows'] = [r for r in d['rows'] if day-d['days'] < r['day'] <= day]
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
        return {'days':d['days'], 'revision':d['revision'], 'session':session_hint(demo),
                'rows':[{'date':time.strftime('%Y-%m-%d', time.gmtime(r['day']*86400)),
                         'group':r['group'], 'metrics':r['metrics']}
                        for r in rows if r['source']==source]}
