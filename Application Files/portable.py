"""Portable setup and model-aware selection for the local controller."""
import hashlib
import base64
import binascii
import os
from pathlib import Path
import re
import shutil
import subprocess
import shlex
import json
import time
import threading
from lcd_repair import MODEL as LCD_MODEL
from controller import Controller, TARGETS, EFFECTS, build_command, inspect_aliases, MATCHES, ROOT, parse_telemetry, integer

EXTERNAL_ACTIONS = frozenset(('external_scan','external_apply','external_setup','external_check','external_configure','external_start','external_stop','external_stop_all','external_repair_all','external_diagnostics','external_startup','external_inventory','external_ram_admin','external_ram_access','external_auto_prepare'))

MASTER_EFFECTS = ('fixed','rainbow','breathing','spectrum-cycle')
MASTER_MODE_NAMES = {
    'fixed': ('static','solid','fixed','steady','constant','static color','static colour','direct','custom'),
    'rainbow': ('rainbow wave','rainbow'),
    'breathing': ('breathing','pulse','pulsing'),
    'spectrum-cycle': ('spectrum cycle','spectrum cycles','color cycle','colour cycle'),
}

def master_sdk_mode(device, effect, off):
    modes = device.get('modes', [])
    if off:
        mode = next((m for m in modes if m['name'].strip().casefold()=='off' and not m.get('color')), None)
        if mode: return mode
        effect='fixed'
    for name in MASTER_MODE_NAMES[effect]:
        for mode in modes:
            if mode['name'].strip().casefold()!=name: continue
            if effect=='fixed' and not mode.get('color'): continue
            if effect in ('rainbow','spectrum-cycle') and mode.get('color'): continue
            return mode
    return None

ROLES = ('nzxt-rgb','nzxt-kraken','nzxt-fan-hub')
DASHBOARD_PANELS = ('syncPanel','channelPanel','customPanel','previewPanel','savedPanel','externalPanel','coolingPanel','lcdPanel','hubSpeedPanel','lcdPreviewPanel','readingsPanel','overviewNotificationPanel','profilesPanel','masterCoolingPanel','gpuControlPanel')

def names_from_list(output):
    # Unfiltered list uses Device; --match can label the same device Result.
    return re.findall(r'^[ \t]*(?:Device[ \t]+(?:ID[ \t]+|#)|Result[ \t]+#)(\d+):[ \t]*([^\r\n]+?)[ \t]*\r?$', output, re.M)

def capabilities(name):
    n=name.lower().strip()
    rgb=[]; fan=False; kraken=False
    if n in ('nzxt 2023 rgb controller','nzxt rgb controller'): rgb=['sync','led1','led2','led3']
    elif n in ('nzxt rgb & fan controller','nzxt smart device v2','nzxt smart device (v2)'):
        rgb=['sync','led1','led2']; fan=True
    elif n=='nzxt rgb & fan controller (3+6 channels)': fan=True
    elif n=='nzxt hue 2': rgb=['sync','led1','led2','led3','led4']
    elif n=='nzxt hue 2 ambient': rgb=['sync','led1','led2']
    # Keep the previous LCD/cooling whitelist conservative. Other Krakens are discovered only.
    if n.startswith('nzxt kraken') and ('elite' in n or '2023' in n or '2024 plus' in n or re.search(r'\bz[567]3\b|\bz3\b',n)): kraken=True
    return {'rgb':rgb,'fan':fan,'kraken':kraken}

def rgb_effects(name):
    """Conservative intersection with liquidctl 1.16 model-specific modes."""
    unsupported = {'marquee-3', 'super-breathing'} if (name or '').lower().strip() in ('nzxt 2023 rgb controller','nzxt rgb controller') else set()
    return [mode for mode in EFFECTS if mode not in unsupported]

def find_liquidctl():
    candidates=[Path.home()/'.local/share/nzxt-rgb-controller/venv/bin/liquidctl',Path.home()/'liquidctl-env/bin/liquidctl',Path.home()/'.local/bin/liquidctl']
    from rgb_install import managed_liquidctl, driver_ready
    current=managed_liquidctl(Path.home()/'.local/share/nzxt-rgb-controller')
    if current:
        candidates.insert(0,current)
    found=shutil.which('liquidctl')
    if found: candidates.append(Path(found))
    for p in candidates:
        if not driver_ready(p):continue
        if p.is_file() and os.access(p,os.X_OK):
            try:
                probe=subprocess.run([str(p),'--version'],stdin=subprocess.DEVNULL,capture_output=True,timeout=8)
                if probe.returncode==0: return str(p.absolute())
            except (OSError,subprocess.TimeoutExpired): pass
    return None

OPTIONAL_ERRORS = (OSError, ValueError, RuntimeError, ImportError, AttributeError, TypeError,
                   KeyError, IndexError, subprocess.SubprocessError)


class UnavailableRGB:
    """Keep telemetry usable if the optional RGB integration cannot open."""
    inventory = None
    stopped_by_user = True
    message = 'OpenRGB unavailable. Check optional dependencies before retrying.'

    def __init__(self):
        self.devices = []
        self.manager = self

    def stop(self):
        pass

    def connection_health(self):
        return 'Unavailable'

    def state(self):
        return dict(capability='unavailable',devices=[],pending_lighting=[],message=self.message,
                    installed=False,inventory=None,setup_status='unavailable',automatic_plan=[],
                    backend={},backend_version=None,connection_status=self.connection_health())

    def action(self, action, settings):
        return [dict(ok=False, command='OpenRGB', output=self.message)]

    def diagnostics(self):
        return self.message


def optional_liquidctl():
    try:
        return find_liquidctl()
    except OPTIONAL_ERRORS:
        return None


class PortableController(Controller):
    def __init__(self, *args, sudo_fallback=False, **kwargs):
        super().__init__(*args,**kwargs)
        self.sudo_fallback=sudo_fallback
        from cooling_tools import FanTests, RadiatorBoost
        self.fan_tests=FanTests()
        self.radiator_boost=RadiatorBoost(self)
        self.binary=None if self.demo else optional_liquidctl()
        try:
            from external_rgb import ExternalRGB
            self.external=ExternalRGB(self.demo)
        except OPTIONAL_ERRORS:
            self.external=UnavailableRGB()
        if not self.demo: self.external.ram_cache=self.config/'ram-inventory.json'
        self.lcd_repair_enabled=False
        self.lcd_image_options=(0,False)
        self.lcd_simple_gif=False
        self.lcd_restore_only=False
        self.gif_receipt=self.config/'gif-receipt.json'
        self.lcd_saved_path=self.config/('demo-lcd-display.json' if self.demo else 'lcd-display.json')
        self.lcd_saved_status=''
        # Transient LCD state. Neither a poll nor an automated switch changes the saved manual image.
        self.lcd_edit_id=0
        self._lcd_evidence=None
        self._lcd_test=None
        self._lcd_revision=0
        self._lcd_result={'active':False,'ok':True,'message':'No screen test in progress.'}
        self.lcd_reconnect_id=0
        self._lcd_last_record=None
        self._lcd_online=None
        self.pending_actions=0
        self.pending_lock=threading.Lock()
        self.external_lock=threading.Lock()
        self.sync_lock=threading.RLock()
        from beta_features import DeviceLighting
        self.lights=DeviceLighting(self)
        self.compatibility_entries=None
        self.compatibility_snapshot=None
        self.devices=[]; self.selected={r:None for r in ROLES}; self.scanned=False; self.scan_ok=False
        self.sensor_generation=0
        self.available=bool(self.binary or self.demo or self.override)
        self.profile={}; self.path=self.config/'unselected-profile.json'
        self.startup_blocked=''
        self.startup_done=False
        self.startup_reports=[]
        self.external_startup_done=False
        self.master_path=self.config/('demo-master-lighting.json' if self.demo else 'master-lighting.json')
        self.master_lighting=None
        from reliability import read_json, SETTINGS_FILES
        try:
            saved=read_json(self.master_path,SETTINGS_FILES['master-lighting.json'])
            if isinstance(saved,dict) and isinstance(saved.get('color'),str) and re.fullmatch(r'[0-9a-fA-F]{6}',saved['color']) and type(saved.get('brightness')) is int and 0<=saved['brightness']<=100 and type(saved.get('off')) is bool:
                self.master_lighting=saved
                if saved.get('effect','fixed') not in MASTER_EFFECTS: self.master_lighting.pop('effect',None)
        except (OSError,ValueError,RecursionError): pass
        self.dashboard_path=self.config/('demo-dashboard.json' if self.demo else 'dashboard.json')
        self.dashboard_lock=threading.Lock()
        self.dashboard_visibility={k:True for k in DASHBOARD_PANELS}
        try:
            saved=read_json(self.dashboard_path,SETTINGS_FILES['dashboard.json'])
            if isinstance(saved,dict):
                self.dashboard_visibility.update({k:saved[k] for k in DASHBOARD_PANELS if type(saved.get(k)) is bool})
        except (OSError,ValueError,RecursionError): pass
        self.dashboard_ui_path=self.config/('demo-dashboard-ui.json' if self.demo else 'dashboard-ui.json')
        self.dashboard_ui={'autoHide':True}
        disclosures=(*DASHBOARD_PANELS, 'extraLighting', 'diagnosticOverview',
                     'workloadPanel', 'timelinePanel', 'notificationPanel', 'validationPanel')
        self.dashboard_ui_keys={'autoHide','compactRail',*('open.'+k for k in disclosures)}
        try:
            saved=read_json(self.dashboard_ui_path,SETTINGS_FILES['dashboard-ui.json'])
            if isinstance(saved,dict): self.dashboard_ui.update({k:v for k,v in saved.items() if k in self.dashboard_ui_keys and type(v) is bool})
        except (OSError,ValueError,RecursionError): pass
        self.control_preferences_path=self.config/('demo-controls.json' if self.demo else 'controls.json')
        self.control_preferences={}
        try:
            self.control_preferences=self.validate_control_preferences(read_json(self.control_preferences_path,SETTINGS_FILES['controls.json']))
        except (OSError,ValueError,TypeError,RecursionError): pass
        self.startup_path=self.config/('demo-startup.json' if self.demo else 'startup.json')
        self.setup_pending=False
        self.startup_options={'initialize':True,'openrgb':True,'lcd_repair':False}
        try:
            saved=read_json(self.startup_path,SETTINGS_FILES['startup.json'])
            if isinstance(saved,dict):
                self.startup_options.update({k:saved[k] for k in self.startup_options if type(saved.get(k)) is bool})
        except (OSError,ValueError,RecursionError): pass

    @staticmethod
    def validate_control_preferences(options):
        # UI drafts only: no credentials, permission grants, commands or hardware writes.
        values=set(['gameProfileSelect', 'syncEffect', 'syncColor', 'syncBrightness', 'extDevice', 'extMode', 'extColor', 'effect', 'speed', 'masterCoolingPreset', 'masterStopTemp', 'masterRadiatorFloor', 'masterCaseFloor', 'radiatorCoolingChoice', 'hubCoolingChoice', 'coolMode', 'duty', 'stopTemp', 'ct0', 'cd0', 'ct1', 'cd1', 'ct2', 'cd2', 'hubFanChannel', 'hubDuty', 'lcdMode', 'imageRotation', 'brightness', 'orientation', 'liveInterval', 'gameProfileName', 'gameLibrary', 'gameId', 'gameBinding', 'monitorRange', 'monitorSensor', 'monitorMetric'])
        flags=set(['masterRadiatorStop', 'masterGPU', 'masterRadiator', 'masterCase', 'optimiseGIF', 'simpleGIF', 'orientationOffset', 'gpuAutoSave', 'gpuRememberAdmin', 'rememberLCD', 'rememberAuthorisationSelections', 'extReadRam', 'extAutoConfig', 'setupCompleted', 'desktopHealthAlerts', 'gpuSafetyAdvisories'])
        if not isinstance(options,dict) or any(k not in values|flags|{'gpuDraft','lightingDraft','authorisationDraft'} for k in options):
            raise ValueError('Invalid control preferences.')
        for key,value in options.items():
            if key in values and (not isinstance(value,str) or len(value)>160): raise ValueError('Invalid control value.')
            if key in flags and type(value) is not bool: raise ValueError('Invalid control toggle.')
        if 'authorisationDraft' in options:
            d=options['authorisationDraft']
            allowed={'gpuFanConfirm','gpuStopLact','masterCoolingConfirm','stopConfirm','lowConfirm','hubConfirm','gpuSystemwideConfirm','staticTestConfirm','extAutoClose'}
            if not isinstance(d,dict) or any(k not in allowed or type(v) is not bool for k,v in d.items()): raise ValueError('Invalid saved authorisation selections.')
        if 'lightingDraft' in options:
            d=options['lightingDraft']
            if not isinstance(d,dict) or set(d)!={'target','palette'} or d['target'] not in ('sync','led1','led2','led3','led4') or not isinstance(d['palette'],list) or not 1<=len(d['palette'])<=8 or any(not isinstance(c,str) or not re.fullmatch(r'[0-9a-fA-F]{6}',c) for c in d['palette']): raise ValueError('Invalid lighting draft.')
        if 'gpuDraft' in options:
            d=options['gpuDraft']
            if not isinstance(d,dict) or set(d)!={'pci','name','method','preset','zero','static','minimum','floor','points'} or not isinstance(d['pci'],str) or not re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]',d['pci']) or not isinstance(d['name'],str) or len(d['name'])>160 or d['method'] not in ('factory','auto','custom','static') or d['preset'] not in ('factory','custom','suggested','quiet','cool','full','zero') or type(d['zero']) is not bool: raise ValueError('Invalid GPU draft.')
            if any(type(d[k]) is not int or not 0<=d[k]<=100 for k in ('static','minimum','floor')) or not isinstance(d['points'],list) or len(d['points'])>10 or any(not isinstance(p,list) or len(p)!=2 or any(type(v) is not int for v in p) or not 0<=p[0]<=120 or not 0<=p[1]<=100 for p in d['points']): raise ValueError('Invalid GPU draft values.')
        return options

    def save_control_preferences(self,options):
        from managed_rgb import ManagedRGB
        options=self.validate_control_preferences(options)
        with self.dashboard_lock:
            updated={**self.control_preferences,**options}
            if updated!=self.control_preferences or not self.control_preferences_path.is_file():
                ManagedRGB.atomic_json(self.control_preferences_path,updated)
                self.control_preferences=updated
            if self.setup_pending and options.get('setupCompleted') is True:
                # Only release the detector after Finish is durable. Startup
                # hardware actions remain consumed for this process.
                self.setup_pending=False
            return updated.copy()

    def save_dashboard(self,options):
        if not isinstance(options,dict) or any(k not in DASHBOARD_PANELS or type(v) is not bool for k,v in options.items()):
            raise ValueError('Invalid dashboard preferences.')
        from managed_rgb import ManagedRGB
        with self.dashboard_lock:
            updated={**self.dashboard_visibility,**options}
            ManagedRGB.atomic_json(self.dashboard_path,updated)
            self.dashboard_visibility=updated
            return updated.copy()

    def save_dashboard_ui(self,options):
        if not isinstance(options,dict) or any(k not in self.dashboard_ui_keys or type(v) is not bool for k,v in options.items()):
            raise ValueError('Invalid dashboard layout preferences.')
        from managed_rgb import ManagedRGB
        with self.dashboard_lock:
            updated={**self.dashboard_ui,**options}
            ManagedRGB.atomic_json(self.dashboard_ui_path,updated)
            self.dashboard_ui=updated
            return updated.copy()

    def save_startup(self,options):
        if not isinstance(options,dict) or any(k not in self.startup_options or type(v) is not bool for k,v in options.items()):
            raise ValueError('Invalid startup preferences.')
        updated={**self.startup_options,**options}
        # Same-directory atomic replacement; demo preferences never affect real hardware.
        from managed_rgb import ManagedRGB
        ManagedRGB.atomic_json(self.startup_path,updated)
        self.startup_options=updated

    def startup(self):
        if self.startup_done:
            return self.startup_reports.copy()
        self.startup_done=True
        reports=self.scan()
        self.startup_reports=reports
        if not self.startup_options['initialize']:
            reports.append(dict(ok=True,command='Automatic initialization',output='Disabled in startup preferences.'))
            return reports
        # One initialize per uniquely selected model; a combined hub can serve two roles.
        attempted={}
        for role,flag in (('nzxt-rgb','initialized'),('nzxt-kraken','kraken_initialized'),('nzxt-fan-hub','hub_fan_initialized')):
            name=self.selected.get(role)
            if not name: continue
            if name not in attempted:
                r=self.run(['initialize'],role)
                reports.append(r); attempted[name]=r
            r=attempted[name]; setattr(self,flag,r['ok'])
            if role=='nzxt-kraken' and r['ok']:
                status=self.run(['status'],role); reports.append(status)
                self.telemetry=parse_telemetry(status['output']) if status['ok'] else {}
                if not (0 < self.telemetry.get('liquid',0) < 60 and self.telemetry.get('pump',0)>0):
                    self.kraken_initialized=False
                    reports.append(dict(ok=False,command='Kraken startup safety check',output='Valid coolant and nonzero pump RPM required. Check physical cooling before applying settings.'))
                if self.kraken_initialized and self.startup_options['lcd_repair'] and name==LCD_MODEL:
                    if re.search(r'(?im)^.*Firmware version\s*:?\s*1\.1\.0\s*$',r['output']):
                        reports.extend(self.lcd_repair_action('lcd_repair_enable',{'approved':True}))
                    else:
                        reports.append(dict(ok=False,command='Remembered LCD repair',output='Firmware 1.1.0 not confirmed; original driver retained.'))
        self.restore_saved_lcd(reports)
        if not any(self.selected.values()):
            reports.append(dict(ok=False,command='Automatic initialization',output='No unambiguous supported device selected.'))
        return reports

    def execute(self,args):
        cmd=[self.binary,*args]
        from rgb_install import driver_ready
        if self.binary and not driver_ready(self.binary):
            return dict(ok=False,command='Device access',output='Driver setup unfinished. Complete setup before using this driver.')
        if self.sudo_fallback and self.binary:
            # Never hand a home-directory Python entry point to sudo.
            try:
                trusted=Path(self.binary).resolve(strict=True)
                if trusted!=Path('/usr/bin/liquidctl') or any(
                        n.stat().st_uid or n.stat().st_mode & 0o022 for n in (trusted,*trusted.parents)):
                    raise ValueError()
            except (OSError,ValueError,RuntimeError):
                return dict(ok=False,command='Device access',output='User-installed liquidctl cannot run as root. Use normal device permissions and restart without sudo fallback.')
            cmd=['/usr/bin/sudo','-n',str(trusted),*args]
        label=shlex.join([str(x) for x in cmd]);
        if not self.binary: return dict(ok=False,command='liquidctl '+shlex.join(args),output='Liquidctl not found. Open Setup → Install liquidctl.')
        try:
            p=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,text=True,errors='replace',timeout=3 if getattr(self,'live_poll',False) else (120 if 'screen' in args else 20))
            out='\n'.join(t.strip() for t in (p.stdout,p.stderr) if t.strip())
            return dict(ok=p.returncode==0,command=label,output=out or ('Completed (no output).' if p.returncode==0 else f'Exit {p.returncode}'))
        except (OSError,subprocess.TimeoutExpired) as e: return dict(ok=False,command=label,output=str(e))

    def choices(self,role):
        key={'nzxt-rgb':'rgb','nzxt-kraken':'kraken','nzxt-fan-hub':'fan'}[role]
        return [d for d in self.devices if d['usable'] and d['caps'][key]]

    def choose(self,role,name):
        if role not in ROLES or (name is not None and name not in [d['name'] for d in self.choices(role)]): raise ValueError('Select a detected compatible device.')
        if self.selected[role]==name: return
        if role in ('nzxt-kraken','nzxt-fan-hub'):
            self.sensor_generation+=1
        self.selected[role]=name
        if role=='nzxt-rgb':
            self.initialized=False; self.profile={}
            self.path=self.config/(('demo-' if self.demo else '')+'lighting-'+hashlib.sha256((name or '').encode()).hexdigest()[:16]+'.json')
            try:
                data=json.loads(self.path.read_text())
                if isinstance(data,dict):
                    for t,s in data.items():
                        if t not in self.rgb_targets() or s.get('target')!=t: continue
                        build_command(s)
                        if s.get('effect') in rgb_effects(name): self.profile[t]=s
            except (OSError,ValueError,AttributeError): pass
        elif role=='nzxt-kraken':
            self.kraken_initialized=False; self.cooling=None; self.telemetry={}; self.lcd_repair_enabled=False
            self.lcd_edit_id+=1
            self._lcd_last_record=None
            self._lcd_online=None
        else: self.hub_fan_initialized=False

    def rgb_targets(self):
        return next((d['caps']['rgb'] for d in self.choices('nzxt-rgb') if d['name']==self.selected['nzxt-rgb']),[])

    def scan(self):
        self.lcd_repair_enabled=False
        self.binary=None if self.demo else optional_liquidctl()
        self.available=bool(self.binary or self.demo or self.override)
        if self.demo:
            result=dict(ok=True,command='DEMO liquidctl list',output='Device #0: NZXT 2023 RGB Controller\nDevice #1: NZXT Kraken 2024 Elite RGB\nDevice #2: NZXT RGB & Fan Controller (3+6 channels)')
        else: result=self.execute(['list'])
        entries=names_from_list(result['output']) if result['ok'] else []
        self.compatibility_entries=entries if result['ok'] else None
        self.compatibility_snapshot=None
        self.devices=[]; self.scanned=True; self.scan_ok=bool(result['ok'])
        reports=[result]
        for ident,name in entries:
            if not name.lower().startswith('nzxt'): continue
            duplicate=sum(name.lower() in n.lower() for _,n in entries)!=1
            d=dict(id=ident,name=name,caps=capabilities(name),usable=False,reason='Ambiguous device name; disconnect duplicate devices before controlling.' if duplicate else 'Not yet checked')
            if not duplicate:
                status=dict(ok=True,command='DEMO status',output='Simulated status') if self.demo else self.execute(['--match',name,'status'])
                reports.append(status); d['usable']=status['ok']; d['reason']='Status command passed' if status['ok'] else 'Status failed: '+status['output'][:300]
            if duplicate: reports.append(dict(ok=False,command='NZXT device selection',output=name+': '+d['reason']))
            self.devices.append(d)
        for role in ROLES:
            choices=self.choices(role); names=[d['name'] for d in choices]
            # A rescan invalidates previously initialized cooling and lighting state.
            old=self.selected[role]; self.choose(role,None)
            self.choose(role,old if old in names else names[0] if len(names)==1 else None)
        if not self.demo:
            usb=[]
            for p in Path('/sys/bus/usb/devices').glob('*'):
                try:
                    if (p/'idVendor').read_text().strip().lower()=='1e71':
                        usb.append('1e71:'+ (p/'idProduct').read_text().strip()+' '+((p/'product').read_text().strip() if (p/'product').exists() else 'NZXT USB device'))
                except OSError: pass
            reports.append(dict(ok=bool(usb or self.devices),command='NZXT USB inventory',output='\n'.join(usb) or 'No NZXT USB vendor ID found. Device detection is based on liquidctl.'))
        if not self.devices: reports.append(dict(ok=False,command='NZXT discovery',output='No NZXT device confirmed. Check USB, liquidctl support/version and permissions.'))
        return reports

    def run(self,args,device='nzxt-rgb'):
        if self.override and not self.demo: return super().run(args,device)
        name=self.selected.get(device)
        if not name: return dict(ok=False,command=device,output='Scan hardware and select a compatible device first.')
        if device=='nzxt-rgb' and len(args)>=4 and args[0]=='set' and args[2]=='color' and args[3] not in rgb_effects(name):
            return dict(ok=False,command=device,output=f'Effect {args[3]} is not supported by {name}. Choose a different effect.')
        if self.demo:
            if args==['list']: return dict(ok=True,command='DEMO list',output='Device ID 0: '+name)
            return super().run(args,device)
        check=self.execute(['--match',name,'list'])
        if not check['ok'] or [n for _,n in names_from_list(check['output'])]!=[name]:
            return dict(ok=False,command=check['command'],output='Device selection changed or is ambiguous; rescan. '+check['output'])
        if args==['list']: return dict(ok=True,command=check['command'],output='Device ID 0: '+name)
        if args[:1]==['set'] and device=='nzxt-rgb' and args[1] not in self.rgb_targets():
            return dict(ok=False,command=device,output='Unsupported lighting channel.')
        if device=='nzxt-kraken' and name==LCD_MODEL and self.lcd_repair_enabled and args[:3]==['set','lcd','screen'] and ((len(args)==5 and args[3] in ('static','gif')) or args==['set','lcd','screen','liquid']):
            rotation,optimise=self.lcd_image_options
            extra=(['--image-rotation',str(rotation)] if rotation else [])+(['--simple-gif'] if self.lcd_simple_gif and args[3]=='gif' else ['--optimise-gif'] if optimise and args[3]=='gif' else [])
            if args[3]=='gif': extra=['--gif-receipt',str(self.gif_receipt),*(['--reuse-only'] if self.lcd_restore_only else []),*extra]
            return self.lcd_process([*extra,'--match',name,*args])
        return self.execute(['--match',name,*args])

    @staticmethod
    def validate_saved_lcd(record):
        if not isinstance(record,dict) or set(record)!={'device','mime','settings'} or not isinstance(record['device'],str) or not 0<len(record['device'])<=200 or not isinstance(record['settings'],dict):
            raise ValueError('Invalid saved display.')
        settings=record['settings']; mode=settings.get('mode')
        if mode=='liquid':
            if set(settings)!={'mode'} or record['mime'] is not None: raise ValueError('Invalid saved coolant display.')
            return record
        if mode not in ('static','gif') or set(settings)!={'mode','image','image_rotation','optimise_gif','simple_gif'}: raise ValueError('Invalid saved image settings.')
        image=settings['image']
        if not isinstance(image,str) or len(image)>7*1024*1024: raise ValueError('Invalid saved image.')
        try: data=base64.b64decode(image,validate=True)
        except (ValueError,TypeError,binascii.Error): raise ValueError('Invalid saved image encoding.')
        if not 0<len(data)<=5*1024*1024: raise ValueError('Invalid saved image size.')
        mime=('image/gif' if mode=='gif' and data[:6] in (b'GIF87a',b'GIF89a') else 'image/png' if mode=='static' and data.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg' if mode=='static' and data.startswith(b'\xff\xd8\xff') else None)
        if not mime or record['mime']!=mime: raise ValueError('Invalid saved image format.')
        if type(settings['image_rotation']) is not int or settings['image_rotation'] not in (0,90,180,270) or type(settings['optimise_gif']) is not bool or type(settings['simple_gif']) is not bool or (settings['simple_gif'] and (settings['optimise_gif'] or mode!='gif')): raise ValueError('Invalid saved image preparation.')
        return record

    def read_saved_lcd(self):
        try:
            if self.lcd_saved_path.stat().st_size>8*1024*1024: raise ValueError('Saved display too large.')
            return self.validate_saved_lcd(json.loads(self.lcd_saved_path.read_text()))
        except (OSError,ValueError): return None

    def remember_applied_lcd(self,settings):
        from managed_rgb import ManagedRGB
        mode=settings['mode']; device=self.selected.get('nzxt-kraken')
        if mode=='liquid': record={'device':device,'mime':None,'settings':{'mode':'liquid'}}
        else:
            image=settings['image']; data=base64.b64decode(image,validate=True)
            mime='image/gif' if mode=='gif' else 'image/png' if data.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg'
            record={'device':device,'mime':mime,'settings':{'mode':mode,'image':image,'image_rotation':settings.get('image_rotation',0),'optimise_gif':settings.get('optimise_gif',False),'simple_gif':settings.get('simple_gif',False)}}
        ManagedRGB.atomic_json(self.lcd_saved_path,self.validate_saved_lcd(record))
        self._lcd_last_record=record
        self.lcd_saved_status='Saved display command accepted; verify physical LCD.'

    def restore_saved_lcd(self,reports):
        record=self.read_saved_lcd()
        if not record or not self.kraken_initialized or record['device']!=self.selected.get('nzxt-kraken'): return
        settings=record['settings']
        # Restore only after successful normal initialization and any required repair approval.
        if record['device']==LCD_MODEL and not self.lcd_repair_enabled and settings['mode'] in ('static','gif'):
            self.lcd_saved_status='Saved graphic retained; enable the approved LCD repair before reapplying.'
            reports.append(dict(ok=True,command='Saved LCD display',output=self.lcd_saved_status))
            return
        try:
            start=len(reports)
            self.lcd_restore_only=True
            try: self.kraken_action('lcd',settings,reports)
            finally: self.lcd_restore_only=False
            if any('GIF reuse unavailable; no upload attempted.' in r.get('output','') for r in reports[start:]):
                self.lcd_saved_status='Saved GIF retained; no verified slot to reuse. Apply manually if the LCD needs restoring.'
                return
            self.lcd_saved_status='Saved display restored; verify physical LCD.' if len(reports)>start and all(r['ok'] for r in reports[start:]) else 'Saved display could not be restored; reapply or check Diagnostics.'
        except (ValueError,OSError) as e:
            self.lcd_saved_status='Saved display could not be restored; reapply or check Diagnostics.'
            reports.append(dict(ok=False,command='Restore saved LCD display',output=str(e)))

    def profile_screen(self,display,changes,expected_edit,resumed=False,*,allow_static=False,expected_connection=None):
        """Apply only approved saved screen settings. Never initialise or persist an image. Static uploads require separate opt-in.

        The normal user command path already takes self.lock. Run the same validated LCD
        operation under that lock without re-entering action() or saving a manual graphic.
        """
        def all_results(state,message):
            return {key:(state,message) for key in changes}

        if not self.lock.acquire(timeout=0.75):
            return all_results('busy','Kraken is busy.')
        try:
            if expected_connection is not None and (expected_connection!=self.lcd_reconnect_id
                    or self._lcd_test or changes!={'brightness'}):
                return all_results('skipped','Brightness session changed.')
            if expected_edit!=self.lcd_edit_id:
                return all_results('skipped','Kraken selection or display changed.')
            if self.selected.get('nzxt-kraken')!=display['device']:
                return all_results('skipped','Saved Kraken does not match the selected device.')
            if not self.kraken_initialized or self.radiator_boost.active:
                return all_results('busy','Kraken is not ready or a radiator test is running.')
            if resumed:
                self._lcd_last_record=None
            results={}
            if 'mode' in changes:
                if self._lcd_test and 'brightness' not in changes:
                    self._restore_lcd_test()
                results['mode']=self._profile_mode(display,allow_static)
            if 'brightness' in changes:
                results['brightness']=self._profile_lcd_command({'mode':'brightness','value':display['brightness']})
            return results
        finally:
            self.lock.release()

    def _profile_mode(self,display,allow_static=False):
        record=display['record']
        if not record or record['device']!=display['device']:
            return 'skipped','No display mode saved for this Kraken.'
        settings=record['settings']
        mode=settings['mode']
        if mode!='gif' and self._lcd_last_record==record:
            return 'accepted','Last accepted screen mode already matches.'
        if mode=='static' and allow_static is not True:
            return 'skipped','Apply the saved picture manually. Automatic uploads are disabled.'
        if display['device']==LCD_MODEL and not self.lcd_repair_enabled:
            return 'skipped','Review LCD repair approval before switching display modes.'
        if mode=='gif' and (display['device']!=LCD_MODEL or self.override or self.sudo_fallback):
            return 'skipped','Verified GIF reuse unavailable. Apply the animation manually.'
        if mode=='static':
            if self.override or self.sudo_fallback:
                return 'skipped','Picture recall requires a standard unprivileged installation.'
            if not self.demo:
                self.gif_receipt.unlink(missing_ok=True)
            result=self._profile_lcd_command(settings)
            self._lcd_last_record=record if result[0]=='accepted' else None
            if result[0]!='accepted':
                return 'skipped','Picture upload unconfirmed. Check the display and retry manually.'
            return result
        if mode not in ('gif','liquid'):
            return 'skipped','Saved display mode cannot be recalled.'
        self.lcd_restore_only=True
        try:
            outcome=self._profile_lcd_command(settings)
            self._lcd_last_record=record if outcome[0]=='accepted' else None
            return outcome
        finally:
            self.lcd_restore_only=False

    def _profile_lcd_command(self,settings):
        results=[]
        try:
            self._kraken_action_impl('lcd',settings,results)
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
            return 'failed','Kraken screen command failed.'
        if not results or not all(r.get('ok') for r in results):
            return 'failed','Kraken screen command failed.'
        if settings['mode']=='gif' and 'GIF reused existing slot ' not in results[-1].get('output',''):
            return 'skipped','GIF slot could not be verified. Apply the animation manually.'
        return 'accepted',''

    def kraken_action(self,action,settings,results):
        start=len(results)
        # Restore under the existing device lock before a picture or
        # orientation edit changes the screen identity. A newer brightness
        # request still takes precedence over the timer.
        if self._lcd_test and (action=='kraken_init' or
                (action=='lcd' and isinstance(settings,dict) and settings.get('mode')!='brightness')):
            self._restore_lcd_test()
        if action=='kraken_init':
            self._lcd_last_record=None
        if action=='lcd':
            self.lcd_edit_id+=1
            if isinstance(settings,dict) and settings.get('mode') in ('liquid','static','gif'):
                self._lcd_last_record=None
        if action=='lcd' and isinstance(settings,dict) and settings.get('mode')=='static' and not self.demo:
            self.gif_receipt.unlink(missing_ok=True)
        self._kraken_action_impl(action,settings,results)
        if action=='lcd' and isinstance(settings,dict) and settings.get('mode') in ('liquid','static','gif') and len(results)>start and all(r['ok'] for r in results[start:]):
            if any('GIF reuse unavailable; no upload attempted.' in r.get('output','') for r in results[start:]):
                return
            try: self.remember_applied_lcd(settings)
            except (OSError,ValueError) as e: results.append(dict(ok=False,command='Save LCD display',output='Display command accepted but settings could not be saved: '+str(e)))

    def _lcd_identity(self):
        return (self.selected.get('nzxt-kraken'),self.lcd_edit_id,self.lcd_reconnect_id)

    def _kraken_action_impl(self,action,settings,results):
        record=action=='lcd' and isinstance(settings,dict) and settings.get('mode')=='brightness'
        if record or action=='kraken_init':
            self._lcd_evidence=None
            self._lcd_revision+=1
        count=len(results)
        outcome=self._run_kraken(action,settings,results)
        if record and len(results)>count and all(r.get('ok') for r in results[count:]):
            self._lcd_evidence=(self._lcd_identity(),settings['value'])
        return outcome

    def lcd_test_status(self):
        with self.lock:
            level=None
            if (self._lcd_evidence and self._lcd_evidence[0]==self._lcd_identity()
                    and self.kraken_initialized and self._lcd_online is not False and not self._lcd_test):
                level=self._lcd_evidence[1]
            return dict(self._lcd_result,level=level,revision=self._lcd_revision)

    def start_lcd_test(self,data):
        if (not isinstance(data,dict) or set(data)!={'confirmed','level','device','revision'}
                or data['confirmed'] is not True or type(data['level']) is not int):
            raise ValueError('Review the screen test first.')
        with self.lock:
            if (type(data['revision']) is not int or self._lcd_revision!=data['revision']
                    or self._lcd_test or not self._lcd_evidence or not self.kraken_initialized
                    or self.radiator_boost.active or self._lcd_online is False
                    or not data['device'] or self.selected.get('nzxt-kraken')!=data['device']
                    or self._lcd_evidence!=(self._lcd_identity(),data['level'])):
                raise ValueError('Screen state changed. Apply the desired brightness and review again.')
            old=data['level']
            target=25 if old>=50 else 60
            token=object()
            timer=threading.Timer(3,self.finish_lcd_test,args=(token,))
            timer.daemon=True
            state,_=self._profile_lcd_command({'mode':'brightness','value':target})
            self._lcd_evidence=None
            self._lcd_test=(token,timer,self._lcd_identity(),old)
            self._lcd_result={'active':True,'ok':True,'message':f'Kraken brightness requested at {target}% for three seconds.'}
            if state=='accepted':
                try:
                    timer.start()
                    return dict(self._lcd_result)
                except RuntimeError:
                    pass
            self._restore_lcd_test()
            self._lcd_result.update(ok=False,message='Test failed. '+self._lcd_result['message'])
            return dict(self._lcd_result)

    def finish_lcd_test(self,token=None):
        with self.lock:
            if self._lcd_test and (token is None or self._lcd_test[0] is token):
                self._restore_lcd_test()
            return dict(self._lcd_result)

    def _restore_lcd_test(self):
        _,timer,identity,old=self._lcd_test
        self._lcd_test=None
        timer.cancel()
        ok=False
        if (self._lcd_identity()!=identity or self._lcd_evidence is not None
                or not self.kraken_initialized or self._lcd_online is False):
            message='Screen or connection changed. Restore skipped to preserve the newer choice. Check the display.'
        else:
            state,_=self._profile_lcd_command({'mode':'brightness','value':old})
            ok=state=='accepted'
            message=(f'Restore to {old}% accepted. Check the display.' if ok else
                     f'Restore failed. Check the connection and reapply {old}% manually.')
        self._lcd_result={'active':False,'ok':ok,'message':message}

    def _run_kraken(self,action,settings,results):
        if action=='lcd' and isinstance(settings,dict) and settings.get('mode') in ('static','gif'):
            rotation=settings.get('image_rotation',0); optimise=settings.get('optimise_gif',False); simple=settings.get('simple_gif',False)
            if type(rotation) is not int or rotation not in (0,90,180,270) or type(optimise) is not bool or type(simple) is not bool or (simple and (optimise or settings['mode']!='gif')):
                raise ValueError('Invalid image preparation settings.')
            if (rotation or optimise or simple) and not (self.lcd_repair_enabled and self.selected.get('nzxt-kraken')==LCD_MODEL):
                raise ValueError('Enable experimental LCD repair to use image rotation or GIF optimisation on the 2023 Elite.')
            self.lcd_image_options=(rotation,optimise and settings['mode']=='gif')
            self.lcd_simple_gif=simple
            try: return super().kraken_action(action,settings,results)
            finally: self.lcd_image_options=(0,False); self.lcd_simple_gif=False
        return super().kraken_action(action,settings,results)

    def lcd_process(self,args):
        label='Experimental LCD repair'
        if self.demo or self.override or self.sudo_fallback or not self.binary:
            return dict(ok=False,command=label,output='Requires a normal unprivileged liquidctl installation; no sudo or custom CLI.')
        python=Path(self.binary).parent/'python'
        if not python.is_file():
            return dict(ok=False,command=label,output='Cannot locate the liquidctl environment Python executable.')
        cmd=[str(python),str(ROOT/'lcd_repair.py'),*args]
        try:
            p=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,text=True,errors='replace',timeout=120 if args!=['--check'] else 15)
            out='\n'.join(t.strip() for t in (p.stdout,p.stderr) if t.strip())
            return dict(ok=p.returncode==0 and not re.search(r'(?im)^\s*(?:ERROR|CRITICAL)\b',out),command=shlex.join(cmd),output=out or ('Completed (no output). Verify the physical display.' if p.returncode==0 else f'Exit {p.returncode}'))
        except (OSError,subprocess.TimeoutExpired) as e:
            return dict(ok=False,command=label,output=str(e))

    def lcd_repair_action(self,action,settings):
        if action=='lcd_repair_disable':
            self.lcd_repair_enabled=False
            return [dict(ok=True,command='LCD repair',output='Disabled; original driver remains untouched.')]
        if settings.get('approved') is not True or self.selected.get('nzxt-kraken')!=LCD_MODEL or not self.kraken_initialized:
            return [dict(ok=False,command='LCD repair',output='Select and initialize the 2023 Elite, then explicitly approve the experimental repair.')]
        results=[]
        if not self.checked_device('nzxt-kraken',results): return results
        r=self.lcd_process(['--check']); results.append(r)
        self.lcd_repair_enabled=r['ok']
        return results

    def checked_device(self,device,results):
        r=self.run(['list'],device); results.append(r); return r['ok'] and bool(self.selected.get(device))

    def diagnostics(self):
        reports=self.scan()
        if not self.demo:
            self.binary=find_liquidctl()
            reports.append(dict(ok=bool(self.binary),command='Liquidctl location',output=self.binary or 'Missing or broken; use Install liquidctl.'))
            if self.binary:
                reports.append(self.execute(['--version']))
                from rgb_install import check_smbus
                reports.append(check_smbus(self.binary))
            try:
                p=subprocess.run(['bash','-ic','builtin alias nzxt-rgb; builtin alias nzxt-kraken'],stdin=subprocess.DEVNULL,capture_output=True,text=True,errors='replace',timeout=8)
                found={}
                for line in p.stdout.splitlines():
                    try:
                        outer=shlex.split(line)
                        if len(outer)==2 and outer[0]=='alias':
                            name,body=outer[1].split('=',1); found[name]=shlex.split(body)
                    except ValueError: pass
                for name,match in MATCHES.items():
                    args=found.get(name,[]); args=args[1:] if args and args[0]=='sudo' else args
                    valid=bool(self.binary and len(args)==3 and args[0]==self.binary and args[1]=='--match' and args[2] in (match,self.selected.get(name)))
                    reports.append(dict(ok=valid,command='alias '+name,output='Definition matches liquidctl; hardware status checked below.' if valid else 'Missing or different; aliases are optional. Use Repair aliases if desired.'))
            except (OSError,subprocess.TimeoutExpired) as e:
                reports.append(dict(ok=False,command='Bash inspection',output=str(e)))
        return reports

    def repair(self,kind):
        if kind not in ('install','update','aliases','permissions'): raise ValueError('Unknown setup option.')
        if self.demo: return [dict(ok=True,command='DEMO setup',output='No changes made in demo mode.')]
        if self.fan_tests.active or self.radiator_boost.active or self.radiator_boost.recovery_ok is False:
            raise ValueError('Finish the fan test and verify cooling before opening setup.')
        if kind=='aliases' and not self.binary: raise ValueError('Install liquidctl first.')
        terminal=shutil.which('konsole')
        if not terminal: return [dict(ok=False,command='Open setup terminal',output='Konsole not found. Run: '+shlex.join(['bash',str(ROOT/'setup.sh'),kind,self.binary or '',self.selected['nzxt-rgb'] or 'RGB Controller',self.selected['nzxt-kraken'] or 'Kraken']))]
        subprocess.Popen([terminal,'--hold','-e','bash',str(ROOT/'setup.sh'),kind,self.binary or '',self.selected['nzxt-rgb'] or 'RGB Controller',self.selected['nzxt-kraken'] or 'Kraken'],stdin=subprocess.DEVNULL,start_new_session=True)
        return [dict(ok=True,command='Open setup terminal',output='Setup opened in Konsole. Review and confirm there; then return and click Scan hardware. No repair success is assumed.')]

    def live_readings(self):
        """Read only; never initialize, set speeds or write profiles. Skip busy devices."""
        with self.pending_lock:
            pending=self.pending_actions
        if pending or not self.lock.acquire(blocking=False):
            return {'busy': True}
        try:
            self.live_poll = True
            readings = {}
            for role in ('nzxt-kraken', 'nzxt-fan-hub'):
                name = self.selected.get(role)
                if not name:
                    readings[role] = {'device': None, 'ok': False, 'values': {}, 'error': 'No compatible device selected.'}
                    continue
                sampled_at=time.time()
                if self.demo and role == 'nzxt-fan-hub':
                    r = {'ok': True, 'output': 'Fan 1 speed 650 rpm\nFan 2 speed 720 rpm\nFan 3 speed 0 rpm'}
                else:
                    r = self.run(['status'], role)
                raw = r['output']
                values = parse_telemetry(raw) if r['ok'] and role == 'nzxt-kraken' else {}
                if role=='nzxt-kraken':
                    # Record a recovery edge for the profile worker. Polling itself never writes hardware.
                    if self._lcd_online is False and r['ok'] and values:
                        self.lcd_reconnect_id+=1
                        self._lcd_last_record=None
                    self._lcd_online=bool(r['ok'] and values)
                if values and role == 'nzxt-kraken':
                    for key, duty in re.findall(r'(?i)\b(Pump|Fan)\s+duty\s*:?\s*(\d+)\s*%', raw):
                        if 0 <= int(duty) <= 100: values[key.lower()+'_duty'] = int(duty)
                if r['ok']:
                    for channel, rpm in re.findall(r'(?im)^[\s├└─│]*Fan\s*(\d+)\s+speed\s*:?\s*(\d+)\s*rpm\b', raw):
                        values['fan'+channel] = int(rpm)
                readings[role] = {'device': name, 'ok': bool(r['ok'] and values), 'values': values,
                    'error': '' if r['ok'] and values else ('No supported sensor readings in status output.' if r['ok'] else raw[:500]),
                    'timestamp': sampled_at}
            return {'busy': False, 'readings': readings,'sensor_generation':self.sensor_generation}
        finally:
            self.live_poll = False
            self.lock.release()

    def details(self):
        from hardware_capabilities import nzxt_features, device_catalogue
        from cooler_adapters import discovery
        try:
            external=self.external.state()
        except OPTIONAL_ERRORS:
            external=UnavailableRGB().state()
        features=nzxt_features(self.devices,self.scan_ok)
        features['external_rgb']=external['capability']
        return dict(sensor_generation=self.sensor_generation,setup_pending=self.setup_pending,
                    device_catalogue=device_catalogue(self.devices,external),compatible_coolers=discovery(self.compatibility_entries or []),cooler_scan_complete=self.compatibility_entries is not None,capabilities=features,devices=self.devices,selected=self.selected.copy(),scanned=self.scanned,scan_ok=self.scan_ok,rgb_targets=self.rgb_targets(),rgb_effects=rgb_effects(self.selected.get('nzxt-rgb')),binary=self.binary,portable=True,startup_blocked=self.startup_blocked,external=external,lcd_repair_enabled=self.lcd_repair_enabled,startup_options=self.startup_options.copy(),startup_done=self.startup_done,external_startup_done=self.external_startup_done,master_lighting=self.master_lighting,dashboard_visibility=self.dashboard_visibility.copy(),dashboard_ui=self.dashboard_ui.copy(),control_preferences=self.control_preferences.copy())

    def state(self):
        state=super().state(); state.update(self.details())
        return state

    def compatibility_action(self, options):
        from cooler_adapters import LiquidctlReader, simulation, snapshot, report_view
        import tempfile
        if not isinstance(options,dict): raise ValueError('Expected compatibility options.')
        operation=options.get('operation'); scenario=options.get('scenario')
        if operation not in ('refresh','probe','simulate','export'): raise ValueError('Unknown compatibility operation.')
        if operation=='simulate' or scenario is not None or self.demo:
            if operation=='probe': raise ValueError('Simulation never probes physical hardware.')
            data=simulation(scenario or 'kraken')
            if operation=='export': return self.export_compatibility(report_view(data), tempfile)
            return {'ok':True,'report':report_view(data)}
        if operation=='export':
            if self.compatibility_snapshot is None: raise ValueError('Refresh compatibility first.')
            return self.export_compatibility(report_view(self.compatibility_snapshot), tempfile)
        if self.radiator_boost.active or not self.lock.acquire(blocking=False):
            raise ValueError('A hardware operation is active. Try again when idle.')
        try:
            reader=LiquidctlReader(self.binary)
            if operation=='refresh':
                data=snapshot(reader.list())
            else:
                if self.compatibility_snapshot is None: raise ValueError('Refresh compatibility first.')
                model=options.get('model')
                if not isinstance(model,str) or not any(r['model']==model and r['family']!='NZXT' and not r['ambiguous'] for r in self.compatibility_snapshot['devices']):
                    raise ValueError('Choose a detected, unambiguous cooler.')
                row=reader.probe(model)
                data={**self.compatibility_snapshot,'devices':[row if r['model']==model else r for r in self.compatibility_snapshot['devices']]}
            self.compatibility_snapshot=data
            return {'ok':True,'report':report_view(data)}
        finally: self.lock.release()

    def export_compatibility(self, data, tempfile):
        self.config.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.config,prefix='compatibility-',suffix='.json',delete=False) as f:
            json.dump(data,f,indent=2,ensure_ascii=False)
        return {'ok':True,'path':f.name}

    def action(self,action,settings=None):
        if action=='cancel_fan_test':
            return {'ok':True,'stopping':self.fan_tests.stop()}
        if action in ('fan_calibrate','static_nzxt_test','motherboard_boost','radiator_boost_start','hub_fan_speed','cooling'):
            return self.fan_tests.run(lambda: self._dispatch(action,settings))
        return self._dispatch(action,settings)

    def _dispatch(self,action,settings):
        if action=='external_apply' and isinstance(settings,dict) and 'led_colors' in settings:
            raise ValueError('Review individual LEDs in RGB Studio.')
        if self.startup_blocked and action in ('startup','external_startup'):
            if action=='startup': self.startup_done=True
            else: self.external_startup_done=True
            return dict(self.state(),ok=False,results=[dict(ok=False,command='Startup',output=self.startup_blocked)])
        if self.startup_blocked and action in ('control_preferences','dashboard_ui_preferences','dashboard_preferences','startup_preferences'):
            raise ValueError(self.startup_blocked)
        if action=='compatibility': return self.compatibility_action(settings)
        if action in ('fan_calibrate','motherboard_boost','radiator_boost_start','radiator_boost_stop'):
            from cooling_tools import calibrate,motherboard_boost
            options=settings or {}
            if action=='radiator_boost_start': return {'ok':True,**self.radiator_boost.start(options,cancel=self.fan_tests.cancel)}
            if action=='radiator_boost_stop':
                state=self.radiator_boost.stop(); return {'ok':not state['active'] and state['recovery_ok'] is not False,**state}
            with self.lock:
                if self.radiator_boost.active: raise ValueError('Stop CPU radiator test first.')
                if action=='fan_calibrate': return calibrate(self,options,cancel=self.fan_tests.cancel)
                if self.demo: raise ValueError('Motherboard testing requires real hardware.')
                return motherboard_boost(options.get('id'),options.get('confirmed'),cancel=self.fan_tests.cancel)
        if getattr(self,'radiator_boost',None) and self.radiator_boost.active and action=='cooling' and isinstance(settings,dict) and settings.get('mode')=='full':
            self.radiator_boost.stop()
        if getattr(self,'radiator_boost',None) and self.radiator_boost.active and action in ('cooling','kraken_init','static_nzxt_test','startup','scan','select_device','repair','diagnostics'):
            raise ValueError('Stop CPU radiator test in Settings → Cooling before changing hardware.')
        if action=='lcd_saved':
            with self.lock:
                record=self.read_saved_lcd()
                return {'ok':True,'display':record if record and record['device']==self.selected.get('nzxt-kraken') else None,'status':self.lcd_saved_status}
        if action=='control_preferences':
            return {'ok':True,'control_preferences':self.save_control_preferences(settings)}
        if action=='dashboard_ui_preferences':
            return {'ok':True,'dashboard_ui':self.save_dashboard_ui(settings)}
        if action=='dashboard_preferences':
            return {'ok':True,'dashboard_visibility':self.save_dashboard(settings)}
        if action=='sync_rgb':
            return self.sync_rgb(settings or {})
        if action=='lighting_identify_targets':
            return {'targets':self.lights.identify_targets()}
        if action=='lighting_identify':
            return self.lights.identify(settings or {})
        if action=='lighting_identify_cancel':
            return self.lights.finish_identify()
        if action=='lighting_identify_status':
            with self.sync_lock: return dict(self.lights.identify_result)
        if action=='lighting_apply':
            with self.sync_lock: return self.lights.apply(settings or {},selected=True)
        if action in ('lighting_restore','lighting_off','lighting_undo','lighting_retry'):
            with self.sync_lock: return self.lights.replay(action)
        if action in ('external_scan','external_start','external_configure','external_repair_all'):
            with self.sync_lock:
                self.lights.invalidate()
                return self._action(action,settings)
        if action in ('apply','restore','external_apply','scan','select_device','initialize','static_nzxt_test','repair','external_stop','external_stop_all'):
            with self.sync_lock:
                if not self.lights.applying: self.lights.reset()
                if action in EXTERNAL_ACTIONS: return self._action(action,settings)
                with self.pending_lock: self.pending_actions+=1
                try: return self._action(action,settings)
                finally:
                    with self.pending_lock: self.pending_actions-=1
        # OpenRGB uses a separate, NZXT-excluded backend. Do not starve Kraken status
        # while downloading, waiting for the GUI, or starting the SDK.
        if action in EXTERNAL_ACTIONS:
            if isinstance(self.external,UnavailableRGB):
                if action=='external_startup': self.external_startup_done=True
                return dict(self.state(),ok=False,results=self.external.action(action,settings))
            try:
                return self._action(action,settings)
            except OPTIONAL_ERRORS:
                if action!='external_startup': raise
                self.external_startup_done=True
                return dict(self.state(),ok=False,results=UnavailableRGB().action(action,settings))
        with self.pending_lock: self.pending_actions+=1
        try: return self._action(action,settings)
        finally:
            with self.pending_lock: self.pending_actions-=1

    def sync_rgb(self,settings):
        with self.sync_lock:
            return self.lights.apply(settings)

    def _action(self,action,settings=None):
        if action in ('startup','startup_preferences'):
            with self.lock:
                if action=='startup':
                    if self.radiator_boost.active: raise ValueError('Stop CPU radiator test first.')
                    try:
                        results=self.startup()
                    except OPTIONAL_ERRORS:
                        self.initialized=self.kraken_initialized=self.hub_fan_initialized=False
                        self.startup_done=True
                        self.startup_reports=results=[dict(ok=False,command='USB startup',
                            output='USB startup failed. Check dependencies and device selection.')]
                else:
                    # LCD approval is persisted only by a successful explicit repair enable.
                    if 'lcd_repair' in (settings or {}): raise ValueError('Use LCD repair controls to approve or disable repair.')
                    self.save_startup(settings or {})
                    results=[dict(ok=True,command='Startup preferences',output='Saved for next launch.')]
            result=self.state(); result.update(ok=all(r['ok'] for r in results),results=results); return result
        if action in ('lcd_repair_enable','lcd_repair_disable'):
            with self.lock:
                if self._lcd_test:
                    self._restore_lcd_test()
                self.lcd_edit_id+=1
                results=self.lcd_repair_action(action,settings or {})
                if all(r['ok'] for r in results):
                    remember=action=='lcd_repair_enable' and (settings or {}).get('remember') is True
                    self.save_startup({'lcd_repair':remember})
            result=self.state(); result.update(ok=all(r['ok'] for r in results),results=results); return result
        if action in EXTERNAL_ACTIONS:
            with self.external_lock:
                if action=='external_startup':
                    if self.external_startup_done:
                        results=[dict(ok=True,command='OpenRGB startup',output='Already checked this session.')]
                    else:
                        self.external_startup_done=True
                        results=self.external.action(action,{}) if self.startup_options['openrgb'] else [dict(ok=True,command='OpenRGB startup',output='Automatic OpenRGB startup disabled.')]
                        if not self.startup_options['openrgb'] and not self.demo:
                            results=self.external.pending('Automatic OpenRGB startup disabled. Approve selected hardware in Settings to run a manual scan.')+self.external.check_inventory()
                        if self.startup_options['openrgb'] and not all(r['ok'] for r in results) and not self.demo:
                            # Read-only diagnostics, preserving the actual startup failure message.
                            try:
                                diagnostic=self.external.diagnostics()
                                results.append(dict(ok=True,command='Automatic OpenRGB diagnostics',output=diagnostic))
                            except (OSError,ValueError,subprocess.TimeoutExpired) as e:
                                results.append(dict(ok=False,command='Automatic OpenRGB diagnostics',output=str(e)))
                else:
                    options=settings or {}
                    if action=='external_repair_all' and options.get('approved') is True and options.get('unified') is True:
                        # Persist opt-out before starting a new detector test. A freeze must not trigger another scan on reboot.
                        previously_enabled=self.startup_options['openrgb']
                        self.save_startup({'openrgb':False})
                        results=self.external.action(action,options)
                        if previously_enabled and not self.demo and not self.external.scan_attempted and not all(r['ok'] for r in results):
                            # A rejected preflight did not attempt a hardware scan.
                            self.save_startup({'openrgb':True})
                        if options.get('start_on_launch') is True and all(r['ok'] for r in results) and any(d['usable'] for d in self.external.devices) and (self.demo or self.external.manager.verified_detectors()):
                            self.save_startup({'openrgb':True})
                    else: results=self.external.action(action,options)
            result=self.state(); result.update(ok=all(r['ok'] for r in results),results=results); return result
        if action in ('scan','select_device','repair'):
            with self.lock:
                if self.radiator_boost.active: raise ValueError('Stop CPU radiator test first.')
                if action=='scan': results=self.scan()
                elif action=='repair': results=self.repair((settings or {}).get('kind'))
                else:
                    self.choose((settings or {}).get('role'),(settings or {}).get('name') or None)
                    results=[dict(ok=True,command='Select device',output='Selection updated; initialize before changing settings.')]
            result=self.state(); result.update(ok=all(r['ok'] for r in results),results=results); return result
        if action=='apply' and not self.override:
            if not isinstance(settings,dict) or settings.get('target') not in self.rgb_targets(): raise ValueError('Select a compatible lighting channel first.')
            if settings.get('effect') not in rgb_effects(self.selected.get('nzxt-rgb')): raise ValueError('Effect not supported by the selected NZXT controller.')
        if action=='restore' and not self.override and any(s.get('effect') not in rgb_effects(self.selected.get('nzxt-rgb')) for s in self.profile.values()):
            raise ValueError('Saved effect not supported by the selected NZXT controller.')
        result=super().action(action,settings); result.update(self.details()); return result
