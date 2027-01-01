#!/usr/bin/env python3
"""Local NZXT lighting controller. Python 3 standard library only."""
import argparse
import base64
import binascii
import tempfile
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'nzxt-rgb-controller'
# A partial install must never start live controllers. The isolated startup probe
# runs in demo mode while the marker is present and cannot issue device commands.
if __name__ == '__main__' and '--demo' not in sys.argv:
    _pending = ROOT / '.system-harbour-update-pending'
    if _pending.exists() or _pending.is_symlink():
        _warning = ('System Harbour was interrupted during an update. Check factory cooling and '
                    'reinstall from a trusted SteamOS ZIP or use the maintenance recovery command.')
        if shutil.which('kdialog'):
            subprocess.run(['kdialog','--error',_warning],check=False)
        raise SystemExit(_warning)
TARGETS = ('sync', 'led1', 'led2', 'led3', 'led4')
SPEEDS = ('slowest', 'slower', 'normal', 'faster', 'fastest')
# min and max colour count; whether speed is supported by the supplied syntax.
EFFECTS = {'fixed': (1,1,False), 'off': (0,0,False), 'spectrum-wave': (0,0,True),
           'fading': (3,3,True), 'breathing': (1,1,True), 'super-breathing': (2,2,True),
           'marquee-3': (1,1,True), 'candle': (1,1,True)}


def build_command(settings):
    if not isinstance(settings, dict):
        raise ValueError('Invalid lighting settings.')
    target = settings.get('target'); effect = settings.get('effect')
    colors = settings.get('colors', []); speed = settings.get('speed', 'normal')
    if target not in TARGETS or not isinstance(effect, str) or effect not in EFFECTS:
        raise ValueError('Unsupported hub port or effect.')
    low, high, animated = EFFECTS[effect]
    if not isinstance(colors, list) or not low <= len(colors) <= high:
        raise ValueError('Wrong number of colours for this effect.')
    if any(not isinstance(c, str) or not re.fullmatch(r'[a-fA-F0-9]{6}', c) for c in colors):
        raise ValueError('Colours must be six hexadecimal digits.')
    if speed not in SPEEDS:
        raise ValueError('Invalid effect speed.')
    args = ['set', target, 'color', effect, *[c.lower() for c in colors]]
    if animated: args += ['--speed', speed]
    return args


def find_cli(override=None):
    if override:
        path = shutil.which(override)
        if path: return path
    path = shutil.which('nzxt-rgb')
    if path: return path
    for p in (Path.home()/'.local/bin/nzxt-rgb', Path.home()/'bin/nzxt-rgb', Path('/usr/local/bin/nzxt-rgb')):
        if p.is_file() and os.access(p, os.X_OK): return str(p)
    return None


MATCHES = {'nzxt-rgb': 'RGB Controller', 'nzxt-kraken': 'Kraken'}
DEVICE_MATCHES = {**MATCHES, 'nzxt-fan-hub': 'RGB & Fan Controller'}

def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label} must be an integer from {low} to {high}.')
    return value

def cooling_curve(settings):
    if not isinstance(settings, dict): raise ValueError('Invalid cooling settings.')
    mode = settings.get('mode')
    if mode in ('quiet', 'custom'):
        if settings.get('low_confirmed') is not True:
            raise ValueError('Confirm radiator fan wiring and supervised low-speed testing first.')
        if mode == 'quiet':
            return [(0,30),(28,30),(32,40),(35,55),(40,80),(45,100),(59,100)]
        raw = settings.get('points')
        if not isinstance(raw,list) or len(raw)!=3:
            raise ValueError('Provide exactly three editable curve points.')
        points=[]
        for point,(lo,hi) in zip(raw,[(20,28),(29,33),(34,39)]):
            if not isinstance(point,list) or len(point)!=2:
                raise ValueError('Each curve point must contain temperature and duty.')
            points.append((integer(point[0],lo,hi,'Temperature (°C)'),integer(point[1],15,100,'Fan duty')))
        if any(a[1]>b[1] for a,b in zip(points,points[1:])):
            raise ValueError('Fan duty must not decrease as coolant warms.')
        return [(0,points[0][1]),*points,(40,max(80,points[-1][1])),(45,100),(59,100)]
    duty = integer(settings.get('duty'), 15, 100, 'Running fan duty')
    if mode in ('normal','stop') and duty < 40 and settings.get('low_confirmed') is not True:
        raise ValueError('Authorise supervised low-duty radiator testing in Settings first.')
    if mode == 'stop':
        if settings.get('confirmed') is not True: raise ValueError('Confirm that the radiator fans are connected to the Kraken and fan-stop has been tested under supervision.')
        stop = integer(settings.get('stop'), 25, 30, 'Stop threshold (°C)')
        return [(0, 0), (stop, 0), (stop+1, duty), (40, max(duty, 80)), (45, 100), (59, 100)]
    if mode == 'normal':
        return [(0, duty), (35, duty), (40, max(duty, 80)), (45, 100), (59, 100)]
    if mode == 'full': return [(0, 100), (59, 100)]
    raise ValueError('Unknown cooling mode.')

def model_names(output):
    return re.findall(r'(?im)^\s*Device ID\s+\d+:\s*(.+?)\s*$', output)

def cpu_temperature(hwmon=Path('/sys/class/hwmon'), thermal=Path('/sys/class/thermal')):
    """Read only recognised CPU package/control sensors; never infer from GPU/board sensors."""
    def text(path):
        try: return path.read_text().strip()
        except (OSError, UnicodeError): return ''
    def temp(path):
        try: value = int(text(path)) / 1000
        except (ValueError,OverflowError): return None
        return value if 0 < value <= 125 else None
    candidates = []
    for dev in sorted(Path(hwmon).glob('hwmon*')):
        driver = text(dev/'name')
        if driver not in ('k10temp', 'zenpower', 'coretemp'): continue
        for path in sorted(dev.glob('temp*_input')):
            label = text(path.with_name(path.name.replace('_input','_label')))
            if driver in ('k10temp','zenpower') and label in ('Tctl','Tdie'):
                priority = 0 if label == 'Tctl' else 1
            elif driver == 'coretemp' and label.startswith('Package id '): priority = 0
            else: continue
            value = temp(path)
            if value is not None: candidates.append((priority,value,driver,label))
    if not candidates:
        for zone in sorted(Path(thermal).glob('thermal_zone*')):
            if text(zone/'type') != 'x86_pkg_temp': continue
            value = temp(zone/'temp')
            if value is not None: candidates.append((0,value,'thermal','x86_pkg_temp'))
    if not candidates: return None
    priority,value,driver,label = max(candidates,key=lambda c:(-c[0],c[1]))
    return {'temperature': value, 'driver': driver, 'label': label, 'timestamp': time.time()}


def parse_telemetry(output):
    values = {}
    for key, pattern in {'liquid': r'Liquid temperature\s*:?\s+([0-9]+(?:\.[0-9]+)?)\s*°?C', 'pump': r'Pump speed\s*:?\s+(\d+)\s*rpm', 'fan': r'Fan speed\s*:?\s+(\d+)\s*rpm'}.items():
        m = re.search(pattern, output, re.I)
        if m: values[key] = float(m.group(1)) if key == 'liquid' else int(m.group(1))
    return values


def inspect_aliases(home=None):
    """Inspect aliases in a real interactive Bash; never eval alias bodies."""
    home = Path.home() if home is None else Path(home)
    binary = home / 'liquidctl-env/bin/liquidctl'
    aliases = {}
    error = ''
    try:
        p = subprocess.run(['bash', '-ic', 'builtin alias nzxt-rgb; builtin alias nzxt-kraken'],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           errors='replace', timeout=8)
        for line in p.stdout.splitlines():
            for name, match in MATCHES.items():
                if not line.startswith('alias '+name+'='): continue
                try:
                    outer = shlex.split(line)
                    if len(outer) != 2: continue
                    body = outer[1].split('=', 1)[1]
                    aliases[name] = (shlex.split(body) == ['sudo', str(binary), '--match', match])
                except (ValueError, IndexError): aliases[name] = False
    except (OSError, subprocess.TimeoutExpired) as e: error = str(e)
    return {'aliases': aliases, 'binary': str(binary), 'executable': binary.is_file() and os.access(binary, os.X_OK), 'error': error}



class Controller:
    def __init__(self, cli=None, config=CONFIG, demo=False):
        self.cli = find_cli(cli); self.demo = demo; self.config = Path(config)
        self.override = cli
        self.setup = {} if demo else inspect_aliases()
        self.refresh_backend()
        self.lock = threading.Lock(); self.initialized = False
        self.kraken_initialized = False; self.hub_fan_initialized = False
        self.telemetry = {}; self.cooling = None
        self.config.mkdir(parents=True, exist_ok=True)
        self.path = self.config / ('demo-profile.json' if demo else 'profile.json')
        self.profile = {}
        try:
            data = json.loads(self.path.read_text())
            if isinstance(data, dict):
                for target, settings in data.items():
                    if target not in TARGETS or not isinstance(settings, dict) or settings.get('target') != target: continue
                    try: build_command(settings)
                    except ValueError: continue
                    self.profile[target] = settings
        except (OSError, ValueError): pass

    def refresh_backend(self):
        self.sudo = shutil.which('sudo')
        self.alias_backend = not self.override and bool(self.setup.get('executable')) and bool(self.sudo)
        self.available = bool(self.cli) or self.alias_backend or self.demo

    def run(self, args, device='nzxt-rgb'):
        label = shlex.join([device, *args])
        if self.demo:
            return {'ok': True, 'command': label, 'output': ('Device ID 0: NZXT Kraken Elite (2024)' if device=='nzxt-kraken' else 'Device ID 0: NZXT RGB & Fan Controller') if args == ['list'] else ('Liquid temperature 27.4 °C\nPump speed 2100 rpm\nFan speed 800 rpm' if device=='nzxt-kraken' and args==['status'] else 'DEMO: simulated success; no hardware accessed.')}
        if self.alias_backend:
            cmd = [self.sudo, '-n', self.setup['binary'], '--match', DEVICE_MATCHES[device], *args]
        elif self.cli and device == 'nzxt-rgb':
            cmd = [self.cli, *args]
        else:
            return {'ok': False, 'command': label, 'output': 'No compatible command found. Run Check installation and read the setup report.'}
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=120 if args[:3]==['set','lcd','screen'] else 25, stdin=subprocess.DEVNULL)
            output = '\n'.join(s.strip() for s in (p.stdout, p.stderr) if s.strip())
            ok = p.returncode == 0
            if self.alias_backend and not ok and ('password' in output.lower() or 'terminal' in output.lower()):
                output += '\nSudo authentication may be required. Exit the controller, then relaunch it from the application menu or Konsole and authenticate there.'
            if args == ['list'] and self.alias_backend and ok and not model_names(p.stdout):
                ok = False
                output += '\nNo matching device was confirmed by liquidctl list.'
            return {'ok': ok, 'command': label, 'output': output or ('Completed successfully (no output).' if ok else f'Exited with code {p.returncode}.')}
        except subprocess.TimeoutExpired:
            return {'ok': False, 'command': label, 'output': 'Command timed out. Check hub connection and permissions.'}
        except OSError as e:
            return {'ok': False, 'command': label, 'output': str(e)}

    def diagnostics(self):
        if self.demo:
            return [{'ok': True, 'command': 'Installation check', 'output': 'DEMO: no real aliases, sudo or hardware checked.'}]
        self.setup = inspect_aliases()
        self.cli = find_cli(self.override)
        self.refresh_backend()
        checks = []
        def add(ok, label, output): checks.append({'ok': bool(ok), 'command': label, 'output': output})
        add(not self.setup['error'], 'Bash startup', self.setup['error'] or 'Interactive Bash alias query completed.')
        for name in MATCHES:
            value = self.setup['aliases'].get(name)
            add(value is True, 'alias '+name, 'Matches your supplied definition.' if value is True else ('Defined, but does not match the supplied definition.' if value is False else 'Not found in interactive Bash. Check ~/.bashrc.'))
        add(self.setup['executable'], 'liquidctl executable', self.setup['binary'] + (' is executable.' if self.setup['executable'] else ' is missing or not executable.'))
        add(self.available, 'Controller backend', 'Direct liquidctl with sudo -n (no alias expansion needed).' if self.alias_backend else ('Standalone CLI: '+self.cli if self.cli else 'No working command configured.'))
        for name in MATCHES:
            if name == 'nzxt-kraken' and not self.alias_backend: continue
            if not self.available: continue
            result = self.run(['list'], name); checks.append(result)
            if result['ok']: checks.append(self.run(['status'], name))
        return checks

    def checked_device(self, device, results):
        r = self.run(['list'], device); results.append(r)
        if not r['ok']: return False
        names = model_names(r['output'])
        allowed = (len(names)==1 and (('kraken' in names[0].lower() and ('elite' in names[0].lower() or '2023' in names[0].lower() or '2024 plus' in names[0].lower() or re.search(r'\bz[567]3\b|\bz3\b', names[0], re.I))) if device=='nzxt-kraken' else 'rgb & fan controller' in names[0].lower()))
        if not allowed:
            results.append({'ok':False,'command':'Device compatibility','output':'Exactly one supported device must match. Detected: '+repr(names)+'. No settings changed.'})
        return allowed

    def kraken_action(self, action, settings, results):
        if action == 'kraken_status':
            self.telemetry = {}
            if not self.checked_device('nzxt-kraken', results): return
            r = self.run(['status'], 'nzxt-kraken'); results.append(r)
            if r['ok']: self.telemetry = parse_telemetry(r['output'])
            return
        if action == 'cooling':
            points = cooling_curve(settings)
            args = ['set','fan','speed',*[str(v) for point in points for v in point]]
        elif action == 'lcd':
            if not isinstance(settings,dict): raise ValueError('Invalid LCD settings.')
            mode = settings.get('mode'); args = ['set','lcd','screen',mode]
            if mode=='brightness': args.append(str(integer(settings.get('value'),0,100,'Brightness')))
            elif mode=='orientation':
                if type(settings.get('value')) is not int or settings['value'] not in (0,90,180,270): raise ValueError('Invalid orientation.')
                offset = settings.get('offset',False)
                if type(offset) is not bool: raise ValueError('Invalid orientation correction.')
                if offset and getattr(self,'selected',{}).get('nzxt-kraken') != 'NZXT Kraken 2023 Elite (broken)':
                    raise ValueError('Rotation correction is only available for the detected 2023 Elite (broken) model.')
                args.append(str((settings['value']-90)%360 if offset else settings['value']))
            elif mode not in ('liquid','static','gif'): raise ValueError('Unsupported LCD mode.')
            if mode in ('static','gif'):
                try: data = base64.b64decode(settings.get('image',''), validate=True)
                except (ValueError,TypeError,binascii.Error): raise ValueError('Invalid image encoding.')
                if not 0 < len(data) <= 5*1024*1024: raise ValueError('Image must be under 5 MiB.')
                if mode=='gif' and data[:6] in (b'GIF87a',b'GIF89a'): ext='.gif'
                elif mode=='static' and data.startswith(b'\x89PNG\r\n\x1a\n'): ext='.png'
                elif mode=='static' and data.startswith(b'\xff\xd8\xff'): ext='.jpg'
                else: raise ValueError('Use PNG/JPEG for static images and GIF for animations.')
        elif action != 'kraken_init': raise ValueError('Unknown Kraken action.')
        if not self.checked_device('nzxt-kraken', results): return
        if action=='kraken_init':
            r=self.run(['initialize'],'nzxt-kraken'); results.append(r); self.kraken_initialized=r['ok']; self.cooling=None
            return
        # Explicit initialization avoids resetting an existing cooling profile automatically.
        if not self.kraken_initialized:
            results.append({'ok':False,'command':'Kraken initialization','output':'Initialize Kraken first, then verify its temperature and pump speed.'}); return
        low_speed = action=='cooling' and (settings['mode'] in ('stop','quiet','custom') or (settings['mode']=='normal' and settings['duty']<40))
        if low_speed:
            r=self.run(['status'],'nzxt-kraken'); results.append(r); self.telemetry=parse_telemetry(r['output']) if r['ok'] else {}
            if not (0 < self.telemetry.get('liquid',999) < 40 and self.telemetry.get('pump',0)>0 ):
                results.append({'ok':False,'command':'Low-speed safety check','output':'Low-speed or fan-stop mode requires valid coolant temperature below 40°C and nonzero pump RPM. No curve applied.'}); return
        if low_speed and settings['mode']!='stop' and not self.telemetry.get('fan',0):
            results.append(self.run(['set','fan','speed','100'],'nzxt-kraken'))
            results.append({'ok':False,'command':'Low-speed safety check','output':'Radiator fan RPM missing or zero before low-duty test. Full-speed recovery requested; verify physically.'});return
        if action=='lcd' and mode in ('static','gif'):
            with tempfile.NamedTemporaryFile(suffix=ext, dir=self.config) as f:
                f.write(data); f.flush(); r=self.run([*args,f.name],'nzxt-kraken')
        else: r=self.run(args,'nzxt-kraken')
        results.append(r)
        if action=='cooling' and r['ok']:
            self.cooling={'mode':settings['mode'],'points':points}
            if low_speed and min(d for _,d in points)<40 and not self.demo: time.sleep(3)
            r=self.run(['status'],'nzxt-kraken'); results.append(r); self.telemetry=parse_telemetry(r['output']) if r['ok'] else {}
            allowed_stop = settings['mode']=='stop' and self.telemetry.get('fan')==0 and 0 < self.telemetry.get('liquid',999) <= settings['stop']
            if not r['ok'] or not self.telemetry.get('pump',0) or not 0 < self.telemetry.get('liquid',999)<45 or (low_speed and not self.telemetry.get('fan',0) and not allowed_stop):
                if settings['mode']!='full':
                    fallback=self.run(['set','fan','speed','100'],'nzxt-kraken'); results.append(fallback)
                    self.cooling={'mode':'full','points':[(0,100),(59,100)]} if fallback['ok'] else None
                    results.append({'ok':False,'command':'Cooling safety check','output':'Readback missing, pump speed zero, low-speed fan RPM zero/unavailable or coolant ≥45°C. Attempted full-speed fallback; verify actual fan RPM immediately.'})

    def hub_fan_action(self, action, settings, results):
        device='nzxt-fan-hub'
        if action=='hub_fan_speed':
            if not isinstance(settings,dict) or settings.get('channel') not in ('fan1','fan2','fan3','sync'): raise ValueError('Invalid fan channel.')
            duty=integer(settings.get('duty'),15,100,'Hub fan duty')
            if settings.get('confirmed') is not True: raise ValueError('Confirm these are case fans, not radiator fans or a pump.')
        if not self.checked_device(device,results): return
        if action=='hub_fan_init':
            r=self.run(['initialize'],device); results.append(r); self.hub_fan_initialized=r['ok']
        elif action=='hub_fan_speed':
            if not self.hub_fan_initialized:
                results.append({'ok':False,'command':'Hub initialization','output':'Initialize the fan hub first.'}); return
            channel=settings['channel']
            if duty<40:
                def readings(r):
                    return {int(n):int(v) for n,v in re.findall(r'(?im)^[\s├└─│]*Fan\s*(\d+)\s+speed\s*:?\s*(\d+)\s*rpm\b',r['output'])} if r['ok'] else {}
                pre=self.run(['status'],device);results.append(pre);before=readings(pre)
                # Require readable spinning fans on each selected output; empty headers
                # are not distinguishable from stopped fans in a sync request.
                required={1,2,3} if channel=='sync' else {int(channel[-1])}
                if not all(before.get(n,0)>0 for n in required):
                    results.append({'ok':False,'command':'Low-duty case fan check','output':'Selected fan outputs must all report nonzero RPM before requesting below 40%. Use individual populated channels if needed.'});return
            r=self.run(['set',channel,'speed',str(duty)],device);results.append(r)
            if duty<40:
                # A controller may clamp or stall a fan. Check after a short settling period.
                if r['ok'] and not self.demo: time.sleep(3)
                post=self.run(['status'],device);results.append(post);after=readings(post)
                if not r['ok'] or not all(after.get(n,0)>0 for n in required):
                    results.append(self.run(['set',channel,'speed','100'],device))
                    results.append({'ok':False,'command':'Low-duty case fan check','output':'Fan response not verified; full-speed recovery requested. Verify actual fan rotation.'})
        else: results.append(self.run(['status'],device))

    def static_nzxt_test(self, settings, results):
        """Short idle-only test; never leave a fixed low radiator duty behind."""
        if not isinstance(settings,dict) or settings.get('confirmed') is not True:
            raise ValueError('Authorise supervised static fan testing in Settings first.')
        group=settings.get('group'); duty=integer(settings.get('duty'),40,100,'Test duty')
        if group not in ('radiator','case'): raise ValueError('Invalid test group.')
        radiator=group=='radiator'; device='nzxt-kraken' if radiator else 'nzxt-fan-hub'
        if not radiator and settings.get('case_confirmed') is not True:
            raise ValueError('Confirm selected outputs power case fans only.')
        channel=settings.get('channel')
        if not radiator and channel not in ('fan1','fan2','fan3','sync'):
            raise ValueError('Invalid fan channel.')
        def record(ok, output): results.append(dict(ok=ok,command='Static '+group+' test',output=output))
        if not self.checked_device(device,results):
            record(False,'No compatible selected device.'); return
        if not (self.kraken_initialized if radiator else self.hub_fan_initialized):
            record(False,'Initialize selected device first.'); return
        from cooling_tools import fan_pause, safety_clock
        def status():
            started=safety_clock()
            r=self.run(['status'],device); results.append(r)
            if not r['ok']: raise ValueError('Status read failed.')
            if not 0<=safety_clock()-started<12: raise ValueError('Fan monitoring interrupted.')
            return r['output']
        def case_rpm(raw):
            return {int(n):int(v) for n,v in re.findall(r'(?im)^[\s├└─│]*Fan\s*(\d+)\s+speed\s*:?\s*(\d+)\s*rpm\b',raw)}
        try:
            raw=status()
            if radiator:
                t=parse_telemetry(raw)
                if not (0<t.get('liquid',999)<35 and t.get('pump',0)>0 and t.get('fan',0)>0): raise ValueError('Coolant must be below 35°C with a running pump and radiator fans.')
            else:
                readings=case_rpm(raw)
                channels=sorted(n for n,v in readings.items() if n in (1,2,3) and v>0) if channel=='sync' else [int(channel[-1])]
                if not channels or any(readings.get(n,0)<=0 for n in channels): raise ValueError('No spinning fan with readable RPM on selected output(s).')
            if self.demo: raise ValueError('Live fan response cannot be verified in demo mode.')
        except ValueError as e:
            record(False,str(e)); return
        # Radiator test retains a device-side temperature ramp even if the app dies.
        # Case test never requests below 40%, and only touches populated outputs.
        cancel=getattr(getattr(self,'fan_tests',None),'cancel',None)
        touched=[]
        try:
            last=safety_clock()
            if cancel is not None and cancel.is_set(): raise ValueError('Test cancelled.')
            if radiator:
                touched.append('fan')
                points=cooling_curve({'mode':'normal','duty':duty})
                r=self.run(['set','fan','speed',*[str(v) for p in points for v in p]],device); results.append(r)
                if not r['ok']: raise ValueError('Test curve rejected.')
            else:
                for n in channels:
                    if cancel is not None and cancel.is_set(): raise ValueError('Test cancelled.')
                    if not 0<=safety_clock()-last<12: raise ValueError('Fan monitoring interrupted.')
                    ch='fan'+str(n); touched.append(ch)
                    r=self.run(['set',ch,'speed',str(duty)],device);results.append(r)
                    if not r['ok']: raise ValueError('Test duty rejected.')
            for _ in range(3):
                fan_pause(3,cancel,time.sleep)
                raw=status()
                now=safety_clock()
                if not 0<=now-last<12: raise ValueError('Fan monitoring interrupted.')
                last=now
                if radiator:
                    t=parse_telemetry(raw)
                    if not (0<t.get('liquid',999)<35 and t.get('pump',0)>0 and t.get('fan',0)>0): raise ValueError('Radiator temperature, pump or fan response unsafe/unavailable.')
                elif any(case_rpm(raw).get(n,0)<=0 for n in channels): raise ValueError('Case fan RPM missing or zero.')
            record(True,'Nonzero RPM observed during test. Exact duty and physical rotation are not independently verified.')
        except (ValueError,OSError) as e:
            record(False,str(e))
        finally:
            # Use a known conservative recovery rather than guessing an old hardware duty.
            # Never write pump or lighting outputs.
            for ch in touched:
                try: r=self.run(['set',ch,'speed','100'],device)
                except (ValueError,OSError) as e:
                    r={'ok':False,'command':'Recovery','output':str(e)}
                results.append(r)
                if not r['ok']: record(False,'Full-speed recovery failed; verify cooling immediately.')
                if radiator: self.cooling={'mode':'full','points':[(0,100),(59,100)]} if r['ok'] else None
            if touched:
                started=safety_clock()
                try: r=self.run(['status'],device)
                except (ValueError,OSError) as e:
                    r={'ok':False,'command':'Recovery status','output':str(e)}
                results.append(r)
                if radiator: self.telemetry=parse_telemetry(r['output']) if r['ok'] else {}
                good=r['ok'] and 0<=safety_clock()-started<12 and (self.telemetry.get('fan',0)>0 and self.telemetry.get('pump',0)>0 if radiator else all(case_rpm(r['output']).get(int(ch[-1]),0)>0 for ch in touched))
                record(bool(good),'Full-speed recovery requested; '+('nonzero RPM reported. Verify physical cooling.' if good else 'recovery RPM not verified. Check fans immediately.'))

    def save(self):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.profile, indent=2) + '\n')
        tmp.replace(self.path)

    def state(self):
        with self.lock:
            return {'available': self.available, 'initialized': self.initialized, 'demo': self.demo, 'profile': dict(self.profile), 'telemetry':dict(self.telemetry), 'cooling':self.cooling, 'kraken_initialized':self.kraken_initialized, 'hub_fan_initialized':self.hub_fan_initialized}

    def action(self, action, settings=None):
        with self.lock:
            if getattr(self,'radiator_boost',None) and self.radiator_boost.active and action in ('cooling','kraken_init','static_nzxt_test'):
                raise ValueError('Stop CPU radiator test in Settings → Cooling before changing cooling.')
            results = []
            if action == 'diagnostics':
                results.extend(self.diagnostics())
            elif action=='static_nzxt_test':
                self.static_nzxt_test(settings,results)
            elif action in ('kraken_init','kraken_status','cooling','lcd'):
                self.kraken_action(action, settings, results)
            elif action in ('hub_fan_init','hub_fan_status','hub_fan_speed'):
                self.hub_fan_action(action, settings, results)
            elif action == 'initialize':
                r = self.run(['initialize']); self.initialized = r['ok']; results.append(r)
            elif action == 'status':
                results.append(self.run(['status']))
            elif action in ('apply', 'restore'):
                if action == 'apply':
                    build_command(settings)
                    work = [settings]
                else:
                    work = [self.profile[t] for t in TARGETS if t in self.profile]
                    if not work: raise ValueError('No saved settings yet. Apply a colour or effect first.')
                if not self.initialized:
                    r = self.run(['initialize']); results.append(r); self.initialized = r['ok']
                if self.initialized:
                    for item in work:
                        r = self.run(build_command(item)); results.append(r)
                        if not r['ok']: break
                        if action == 'apply':
                            if item['target'] == 'sync': self.profile.clear()
                            self.profile[item['target']] = item.copy()
                            try: self.save()
                            except OSError as e:
                                results.append({'ok': False, 'command': 'Save profile', 'output': 'Lighting command succeeded, but profile could not be saved: ' + str(e)})
            else: raise ValueError('Unknown action.')
            return {'ok': all(r['ok'] for r in results), 'results': results, 'available': self.available, 'initialized': self.initialized, 'profile': dict(self.profile), 'telemetry':dict(self.telemetry), 'cooling':self.cooling, 'kraken_initialized':self.kraken_initialized, 'hub_fan_initialized':self.hub_fan_initialized}


def monitoring_clock():
    # CLOCK_BOOTTIME includes suspended time on Linux.
    return time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time, 'CLOCK_BOOTTIME') else time.monotonic()


class LiveMonitor:
    """Single server-side sampler; browser visibility cannot throttle USB telemetry."""
    def __init__(self, controller, interval=1.0):
        self.controller=controller
        self.interval=interval
        self.sample_count=0
        self.enabled=True
        self.result={'busy':True}
        self.sampled_at=None
        self.guard=threading.Lock()
        self.wake=threading.Event()
        self.closed=threading.Event()
        self.generation=0
        self.thread=threading.Thread(target=self.loop, name='nzxt-live-monitor', daemon=True)
        self.thread.start()

    def configure(self, enabled):
        if type(enabled) is not bool: raise ValueError('Invalid monitoring preference.')
        with self.guard:
            self.enabled=enabled
            self.generation+=1
            self.result={'busy':True}
            self.sampled_at=None
        self.wake.set()

    def snapshot(self):
        with self.guard:
            if ('sensor_generation' in self.result and
                    self.result['sensor_generation']!=self.controller.sensor_generation):
                return {'busy':True,'stale':True}
            if self.sampled_at is None or not 0<=monitoring_clock()-self.sampled_at<=max(8,3*self.interval):
                return {'busy':True,'stale':True}
            return self.result

    def loop(self):
        while not self.closed.is_set():
            start=time.monotonic()
            with self.guard: enabled,generation=self.enabled,self.generation
            if enabled and self.controller.startup_done:
                self.sample_count+=1
                # A slow USB read can span suspend. Age starts before the first read.
                sampled_at=monitoring_clock()
                try: result=self.controller.live_readings()
                except (OSError,ValueError,RuntimeError,TypeError,KeyError,AttributeError,ArithmeticError,subprocess.SubprocessError):
                    result={'busy':True,'stale':True}
                with self.guard:
                    if not self.closed.is_set() and self.enabled and generation==self.generation:
                        self.result=result
                        self.sampled_at=sampled_at
            self.wake.wait(max(.05,self.interval-(time.monotonic()-start)))
            self.wake.clear()

    def close(self):
        self.closed.set()
        self.configure(False)
        self.thread.join(timeout=7)


def host_readings(server):
    """Optional host integrations fail independently. No control inputs."""
    from hardware_capabilities import gpu_features, device_catalogue
    from system_monitor import HOST
    from reliability import BACKEND_USAGE
    c=server.controller
    demo=c.demo
    missing=[]
    def optional(label,read,default):
        try:
            return read()
        except (OSError,ValueError,RuntimeError,ImportError,KeyError,TypeError,AttributeError,ArithmeticError,subprocess.SubprocessError):
            missing.append(label)
            return default

    def cards():
        from gpu_cooling import gpus
        from cooling_tools import recovery_status
        rows=gpus()
        if not isinstance(rows,list):raise ValueError('GPU inventory unavailable.')
        for row in rows:
            if row.get('driver')=='amdgpu':
                row['recovery']=recovery_status(c.config,row['pci'])
        return rows,device_catalogue([],{},rows),gpu_features(rows)

    def conflicts():
        from gpu_cooling import detected_conflicts
        names=detected_conflicts()
        if not isinstance(names,list) or not all(isinstance(name,str) for name in names):
            raise ValueError('Cooling conflicts not checked.')
        return names

    def driver_info():
        from driver_setup import driver_status
        status=driver_status()
        if not isinstance(status,dict) or type(status.get('managed')) is not bool:
            raise ValueError('Driver status not available.')
        return status

    unknown={'state':'unknown','managed':False,'overdrive':None,
             'message':'Demo. Driver settings were not checked.' if demo else 'Driver status unavailable.'}
    if demo:
        rows=[dict(name='Demo GPU',pci='demo',vendor='Demo',device='sample',backend='Simulation',
                   temperatures={'edge':48,'junction':57},rpm=1140,utilization=24,power=65,
                   vram_used=3*1024**3,vram_total=16*1024**3,fan_diagnostics={},fan_control=None)]
        cpu={'temperature':46,'driver':'Demo','label':'Simulated CPU','timestamp':time.time()}
        driver=unknown
        catalogue=device_catalogue([],{},rows)
        features=gpu_features(rows)
    else:
        rows,catalogue,features=optional('GPU',cards,([],[],dict(gpu_monitoring='unknown',gpu_cooling='unknown')))
        cpu=optional('CPU',cpu_temperature,None)
        driver=optional('driver',driver_info,unknown)
    return dict(gpus=rows,gpu_devices=catalogue,capabilities=features,
                host=optional('host',lambda:HOST.sample(demo),{}),backend_usage=BACKEND_USAGE.sample(),
                monitor_samples=getattr(getattr(server,'monitor',None),'sample_count',None),
                cooling_conflicts=[] if demo else optional('conflicts',conflicts,None),
                driver_configured=driver['managed'],driver_status=driver,cpu=cpu,unavailable=missing)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def _request_fields(items):
    # Never make an ambiguous choice between two actions, targets or consents.
    fields=dict(items)
    if len(fields)!=len(items):
        raise ValueError('Duplicate request field.')
    return fields


def _request_number(text):
    number=float(text)
    if not math.isfinite(number):raise ValueError('Non-finite JSON value.')
    return number


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def valid_host(self): return self.headers.get_all('Host') == [f'127.0.0.1:{self.server.server_port}']
    def authenticated(self):
        tokens=self.headers.get_all('X-Controller-Token') or []
        return self.valid_host() and len(tokens)==1 and hmac.compare_digest(tokens[0].encode(), self.server.token.encode())
    def send_data(self, status, data, content_type):
        self.send_response(status); self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data))); self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers(); self.wfile.write(data)
    def reply(self, status, obj): self.send_data(status, json.dumps(obj).encode(), 'application/json; charset=utf-8')
    def do_GET(self):
        if not self.valid_host(): self.reply(403, {'error':'Invalid host'}); return
        if self.path == '/':
            self.send_data(200, (ROOT/'interface.html').read_bytes(), 'text/html; charset=utf-8')
        elif self.path == '/api/state' and self.authenticated(): self.reply(200, self.server.controller.state())
        elif self.path == '/api/workspace' and self.authenticated() and hasattr(self.server,'workspace'):
            self.reply(200,self.server.workspace.state())
        elif self.path == '/api/version-changes' and self.authenticated():
            from cooler_adapters import VERSION
            self.reply(200, {'version':VERSION,'history':(ROOT/'README.md').read_text(encoding='utf-8')})
        elif self.path in ('/api/reliability','/api/validation-history') and self.authenticated():
            from reliability import history, startup_settings, dependency_status
            c=self.server.controller
            self.reply(200,{'history':history(c.config,c.demo) if self.path=='/api/validation-history' else [],'startup':startup_settings(c.config,c.demo),'startup_profile_names':sorted(self.server.profiles.state()['profiles']) if hasattr(self.server,'profiles') else [],'startup_status':getattr(self.server,'startup_profile_result',{}).get('message',''),'startup_gpu':self.server.startup_gpu.state() if hasattr(self.server,'startup_gpu') else {'available':False,'enabled':False,'message':'Automatic GPU startup unavailable.'},'dependencies':dependency_status(c),'restore_status':getattr(self.server,'restore_status','')})
        elif self.path == '/api/desktop' and self.authenticated() and hasattr(self.server,'desktop'):
            self.reply(200, {**self.server.desktop.state(),'update_result':getattr(self.server,'update_result','')})
        elif self.path == '/api/rgb-setup' and self.authenticated():
            self.reply(200, {'message':self.server.controller.external.message,'connection_status':self.server.controller.external.connection_health()})
        elif self.path == '/api/profile-status' and self.authenticated() and hasattr(self.server,'profiles'):
            self.reply(200,self.server.profiles.state())
        elif self.path == '/api/profiles' and self.authenticated() and hasattr(self.server,'profiles'):
            from game_profiles import steam_library, running_applications
            self.reply(200, {'state':self.server.profiles.state(),'library':steam_library() if not self.server.controller.demo else {'1091500':'Cyberpunk 2077','1245620':'ELDEN RING'},'applications':running_applications() if not self.server.controller.demo else {'exe:/usr/bin/example-game':'Example non-Steam game'}})
        elif self.path in ('/api/gpu','/api/telemetry') and self.authenticated():
            reader=getattr(self.server,'host_reader',None)
            overview=self.path=='/api/telemetry'
            data=reader.snapshot(fresh=not overview) if reader else host_readings(self.server)
            if data is None and overview:
                data={'stale':True,'unavailable':['host']}
            if data is None:
                self.reply(503,{'error':'Sensor sample unavailable or expired. Waiting for fresh readings.'})
                return
            if overview:
                c=self.server.controller
                versions=self.headers.get_all('X-Harbour-Library') or []
                if len(versions)==1 and re.fullmatch(r'[0-9]{1,16}\.[0-9]{1,16}',versions[0]):
                    data['profiles']=self.server.profiles.state(known_library=versions[0])
                else:
                    data['profiles']=self.server.profiles.state()
                data['connected_sensors']=self.server.profiles.connections() if hasattr(self.server.profiles,'connections') else {}
                try:
                    data['connection_status']=c.external.connection_health()
                except (OSError,ValueError,RuntimeError,AttributeError):
                    data['connection_status']='Unavailable'
                data['monitor_samples']=self.server.monitor.sample_count
                data['demo']=c.demo
            self.reply(200,data)
        elif self.path in ('/api/cooling-tools','/api/cooling-tools/status') and self.authenticated():
            c=self.server.controller
            result={'radiator':c.radiator_boost.state()}
            if self.path == '/api/cooling-tools':
                from cooling_tools import motherboard_channels, motherboard_temperatures
                result['board_checked']=time.time()
                result['board_temperatures']=[] if c.demo else motherboard_temperatures()
                result['motherboard']=[] if c.demo else motherboard_channels()
            self.reply(200,result)
        elif self.path == '/api/live' and self.authenticated():
            self.reply(200, self.server.monitor.snapshot() if hasattr(self.server,'monitor') else self.server.controller.live_readings())
        else: self.reply(404, {'error':'Not found'})
    def do_POST(self):
        if not self.authenticated() or self.headers.get_all('Origin') != [f'http://127.0.0.1:{self.server.server_port}']:
            self.reply(403, {'error':'Unauthorized request'}); return
        updates=getattr(self.server,'updates',None)
        if updates and not updates.enter():
            self.reply(409, {'error':'System Harbour is restarting.'}); return
        try:
            self.handle_command()
        finally:
            if updates: updates.leave()

    def handle_command(self):
        if self.path not in ('/api/updates','/api/action','/api/monitor','/api/profiles','/api/gpu-control','/api/gpu-profile','/api/desktop','/api/driver-setup','/api/session-report','/api/reliability'): self.reply(404, {'error':'Not found'}); return
        try:
            lengths=self.headers.get_all('Content-Length') or []
            if len(lengths)!=1 or not re.fullmatch(r'[0-9]{1,8}',lengths[0]) or self.headers.get('Transfer-Encoding') is not None: raise ValueError('Invalid request framing.')
            size = int(lengths[0])
            if not 0 < size <= 7*1024*1024: raise ValueError('Invalid request size.')
            types=self.headers.get_all('Content-Type') or []
            if len(types)!=1 or types[0].split(';')[0] != 'application/json': raise ValueError('Expected JSON.')
            previous_timeout=self.connection.gettimeout()
            try:
                self.connection.settimeout(15)
                raw=self.rfile.read(size)
            finally:
                self.connection.settimeout(previous_timeout)
            if len(raw)!=size: raise ValueError('Incomplete request.')
            data = json.loads(raw,parse_constant=_request_number,parse_float=_request_number,object_pairs_hook=_request_fields)
            if not isinstance(data, dict): raise ValueError('Invalid request.')
            if self.path == '/api/updates':
                if not hasattr(self.server,'updates'): raise ValueError('Application updates are unavailable.')
                result=self.server.updates.handle(self.server,data)
                try:
                    self.reply(200,result)
                finally:
                    if result.get('restarting'):
                        threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            if self.path == '/api/reliability':
                from reliability import write_backup, stage_backup, save_startup, startup_lighting, inventory, validation_summary, SETUP_OPERATIONS, setup_request
                c=self.server.controller; p=self.server.profiles; op=data.get('operation')
                if op in SETUP_OPERATIONS and hasattr(self.server,'driver_preparation'):
                    result=setup_request(self.server,data)
                elif op in ('settings_save','settings_defaults','settings_repair') and hasattr(self.server,'workspace'):
                    result=self.server.workspace.change(data)
                elif op=='preset_exchange':
                    from reliability import preset_exchange
                    result=preset_exchange(data)
                elif op=='backup':
                    with p.lock,c.dashboard_lock:
                        result={'path':str(write_backup(c.config,c.demo,p.data,c.control_preferences))}
                elif op in ('restore','restore_file'):
                    if data.get('confirmed') is not True: raise ValueError('Explicit restore confirmation required.')
                    if op=='restore_file':
                        from reliability import stage_backup_text
                        staged=stage_backup_text(c.config,c.demo,data.get('text'))
                    else:staged=stage_backup(c.config,c.demo,data.get('backup'))
                    result={'path':str(staged),'message':'Restore staged. Fully exit and reopen to apply. Restore issues no hardware commands.'}
                elif op=='backup_list':
                    from reliability import local_backups
                    result={'backups':local_backups(c.config,c.demo)}
                elif op=='backup_local_restore':
                    from reliability import stage_local_backup
                    if data.get('confirmed') is not True: raise ValueError('Explicit restore confirmation required.')
                    stage_local_backup(c.config,c.demo,data.get('name'))
                    result={'message':'Restore staged for next full launch. No hardware commands issued.'}
                elif op=='diagnostic_report':
                    from reliability import diagnostic_report
                    result=diagnostic_report(c)
                    self.server.last_diagnostic=result
                elif op=='diagnostic_save':
                    from reliability import save_diagnostic
                    if data.get('confirmed') is not True: raise ValueError('Explicit save confirmation required.')
                    report=getattr(self.server,'last_diagnostic',None)
                    if 'reviewed' in data and data['reviewed']!=report:
                        raise ValueError('The diagnostic report changed. Generate and review it again before saving.')
                    result={'path':str(save_diagnostic(c.config,c.demo,report))}
                elif op=='startup_save': result=save_startup(c.config,c.demo,data.get('settings'),p.state()['profiles'])
                elif op=='startup_apply': result=startup_lighting(self.server)
                elif op in ('startup_gpu_arm','startup_gpu_disable','startup_gpu_start'):
                    if not hasattr(self.server,'startup_gpu'): raise ValueError('Automatic GPU startup unavailable.')
                    service=self.server.startup_gpu
                    if op=='startup_gpu_arm': result=service.arm(data)
                    elif op=='startup_gpu_disable': result=service.disable()
                    else: result=service.start(data.get('visible') is True)
                elif op=='inventory': result=inventory(c)
                elif op=='health_timeline':
                    from reliability import health_timeline
                    result=health_timeline(c.config,c.demo,data)
                elif op=='health_trends':
                    from reliability import health_trends
                    result=health_trends(c.config,c.demo,data)
                elif op=='storage_health':
                    from storage_health import scan
                    device=data.get('authorized_device')
                    if device is not None and data.get('confirmed') is not True: raise ValueError('Explicit administrator check confirmation required.')
                    result=scan(c.demo,device,automatic=data.get('automatic') is True)
                    from storage_history import local_capacity, record
                    result['capacity']=[] if c.demo else local_capacity()
                    try: record(c.config,c.demo,result)
                    except (OSError,ValueError): result['history_warning']='Storage snapshot could not be saved.'
                elif op in ('storage_history','storage_limit'):
                    from storage_history import history, limit, set_limit
                    if op=='storage_limit': set_limit(c.config,c.demo,data.get('limit'),data.get('confirmed'))
                    result={'history':history(c.config,c.demo),'limit':limit(c.config,c.demo)}
                elif op=='storage_history_clear':
                    if data.get('confirmed') is not True: raise ValueError('Explicit history deletion confirmation required.')
                    from storage_history import clear
                    clear(c.config,c.demo); result={'history':[]}
                elif op=='dependency_check':
                    from reliability import dependency_status
                    from rgb_install import check_smbus
                    result={'dependencies':dependency_status(c),'smbus_verified':None}
                    if c.binary and not c.demo:
                        checked=check_smbus(c.binary)
                        result['dependencies']['USB driver environment']=checked['output']
                        result['smbus_verified']=checked['ok']
                elif op=='summary': result=validation_summary(data.get('report',{}))
                elif op=='thermal_lighting': result=self.server.thermal_lighting.request(data.get('settings',{}),p,c)
                else: raise ValueError('Unknown reliability operation.')
                self.reply(200,result); return
            if self.path == '/api/session-report':
                from system_monitor import save_session_report
                self.reply(200,{'path':str(save_session_report(self.server.controller.config,data,self.server.controller.demo))}); return
            if self.path == '/api/desktop':
                if not hasattr(self.server,'desktop'): raise ValueError('Desktop settings unavailable.')
                self.reply(200,self.server.desktop.save(data)); return
            if self.path == '/api/driver-setup':
                from driver_setup import request_setup
                self.reply(200,request_setup(data,self.server.controller.demo)); return
            if self.path == '/api/gpu-profile':
                if data.get('operation') == 'acknowledge_recovery':
                    from cooling_tools import acknowledge_recovery
                    self.reply(200,acknowledge_recovery(self.server.controller.config,data,self.server.controller.demo)); return
                from gpu_cooling import cooling_profile
                self.reply(200,cooling_profile(self.server.controller.config,data,self.server.controller.demo)); return
            if self.path == '/api/gpu-control':
                from cooling_tools import tracked_gpu_control
                try:
                    self.reply(200,tracked_gpu_control(self.server.controller.config,data,self.server.controller.demo))
                finally:
                    if hasattr(self.server,'host_reader') and data.get('operation') not in ('admin_status','systemwide_status','static_status'):
                        self.server.host_reader.invalidate()
                return
            if self.path == '/api/profiles':
                if not hasattr(self.server,'profiles'): raise ValueError('Profiles unavailable.')
                if data.get('operation') in ('add_example','edit_rules','edit_presentation'):
                    self.reply(200,{'state':self.server.profiles.automation_edit(data)});return
                if data.get('operation') in ('brightness_schedule','stop_brightness_schedule'):
                    self.reply(200,{'state':self.server.profiles.brightness_schedule(data)}); return
                if data.get('operation')=='retry_display':
                    if set(data)!={'operation','name'}: raise ValueError('Invalid screen retry.')
                    self.reply(200,{'state':self.server.profiles.retry_display(data['name'])}); return
                if data=={'operation':'cancel_display'}:
                    self.reply(200,{'state':self.server.profiles.cancel_display()}); return
                if data.get('operation')=='dashboard_patch': self.reply(200,{'ok':True,'state':self.server.profiles.patch_dashboard(data.get('name'),data.get('patch'))}); return
                profiles=self.server.profiles
                if data.get('operation') in ('rename','duplicate'):
                    state=profiles.organise(data['operation'],data.get('name'),data.get('destination'),data.get('revision'))
                    self.reply(200,{'state':state}); return
                if data.get('operation')=='recover':
                    self.reply(200,{'state':profiles.recover(data.get('confirmed'))}); return
                if data.get('operation')=='hold':
                    self.reply(200,{'state':profiles.set_hold(data.get('name'),data.get('until'))}); return
                if data=={'operation':'resume'}:
                    self.reply(200,{'state':profiles.resume()}); return
                if data.get('operation')=='save':
                    state=data.get('state')
                    if not isinstance(state,dict): raise ValueError('Invalid profile data.')
                    # Old clients can omit the revision. Null is an invalid
                    # submitted value and must not disable the stale-edit check.
                    if 'profile_revision' in state and state['profile_revision'] is None:
                        raise ValueError('Invalid profile revision. Refresh before saving.')
                    with profiles.apply_lock:
                        result=profiles.save(state,data.get('capture_display'),state.get('profile_revision'))
                        if result['enabled'] and hasattr(self.server,'thermal_lighting'):
                            self.server.thermal_lighting.stop('Automatic switching enabled. Temperature lighting stopped.')
                    self.reply(200,{'ok':True,'state':result}); return
                if data.get('operation')=='apply':
                    if hasattr(self.server,'thermal_lighting'): self.server.thermal_lighting.stop('Applying profile. Temperature lighting stopped.')
                    self.reply(200,profiles.apply(data.get('name'))); return
                raise ValueError('Unknown profile operation.')
            if self.path == '/api/monitor':
                if not hasattr(self.server,'monitor'): raise ValueError('Background monitor unavailable.')
                self.server.monitor.configure(data.get('enabled'))
                self.reply(200, {'ok':True}); return
            if data.get('action') == 'quit':
                self.reply(200, {'ok':True}); threading.Thread(target=self.server.shutdown, daemon=True).start(); return
            if data.get('action') in ('screen_test','screen_test_status','screen_test_stop'):
                c=self.server.controller
                if data['action']=='screen_test':
                    profiles=self.server.profiles
                    with profiles.apply_lock:
                        if profiles.state()['enabled'] or c.lights.identify_job or self.server.thermal_lighting.state()['active']:
                            raise ValueError('Pause switching and finish lighting tests first.')
                        result=c.start_lcd_test(data.get('settings'))
                elif data['action']=='screen_test_stop':
                    result=c.finish_lcd_test()
                else:
                    result=c.lcd_test_status()
                self.reply(200,result)
                return
            if data.get('action')=='lighting_identify':
                # Serialise the final eligibility check with profile switching,
                # screen tests and supervised temperature lighting.
                profiles=self.server.profiles
                with profiles.apply_lock:
                    if profiles.state()['enabled'] or self.server.thermal_lighting.state()['active']:
                        raise ValueError('Pause switching and stop temperature lighting first.')
                    if self.server.controller._lcd_test or self.server.controller.radiator_boost.active:
                        raise ValueError('Finish the active hardware test first.')
                    result=self.server.controller.action('lighting_identify',data.get('settings'))
                self.reply(200,result)
                return
            if data.get('action') in ('sync_rgb','lighting_apply','lighting_off','lighting_restore','lighting_undo','lighting_retry','apply','restore','initialize','external_apply','external_stop','external_stop_all','external_scan','external_start','external_startup','external_repair_all','external_configure','scan','select_device','startup','repair') and hasattr(self.server,'thermal_lighting'): self.server.thermal_lighting.stop('Manual hardware operation; temperature lighting stopped.')
            result=self.server.controller.action(data.get('action'),data.get('settings'))
            # Finish the one-time startup profile decision before the detector
            # can replace it. The UI may also query this idempotent operation.
            profiles=getattr(self.server,'profiles',None)
            if data.get('action') in ('startup','external_startup') and profiles is not None and profiles.startup_pending:
                from reliability import startup_lighting
                startup=startup_lighting(self.server)
                if startup.get('selected'):
                    result={**result,**self.server.controller.state()}
            self.reply(200,result)
        except (ValueError, TypeError, RecursionError) as e: self.reply(400, {'error':str(e)})
        except (OSError,subprocess.SubprocessError) as e: self.reply(500, {'error':str(e)})


def open_ui(url, shutdown=None, browser=False, login=False, config=CONFIG, demo=False):
    # Native embedded Qt if available; otherwise dedicated Chromium app window.
    # A normal browser tab is only opened on explicit --browser.
    if browser:
        webbrowser.open(url); return
    import tempfile
    from rgb_install import environment_ready
    local=Path.home()/'.local/share/nzxt-rgb-controller/window-venv/bin/python'
    candidates=([str(local)] if environment_ready(local.parent.parent) else [])+[sys.executable]
    for py in dict.fromkeys(candidates):
        if not Path(py).exists(): continue
        try:
            probe=subprocess.run([py,'-c','from PySide6.QtWebEngineWidgets import QWebEngineView'],capture_output=True,timeout=15)
            if probe.returncode: continue
            rc=subprocess.call([py,str(ROOT/'desktop_window.py'),url,str(config),'login' if login else 'normal']+(['--demo'] if demo else []))
            if rc==0:
                if shutdown: shutdown()
                return
        except (OSError,subprocess.TimeoutExpired): pass
    for name in ('chromium','chromium-browser','google-chrome-stable','google-chrome'):
        executable=shutil.which(name)
        if not executable: continue
        try:
            with tempfile.TemporaryDirectory(prefix='nzxt-window-') as profile:
                rc=subprocess.call([executable,'--user-data-dir='+profile,'--no-first-run','--disable-background-networking','--app='+url])
            if rc==0:
                if shutdown: shutdown()
                return
        except OSError: pass
    if shutil.which('flatpak'):
        for app in ('org.chromium.Chromium','com.google.Chrome','com.brave.Browser'):
            try:
                if subprocess.run(['flatpak','info',app],capture_output=True,timeout=5).returncode: continue
                base=Path.home()/'.var/app'/app/'cache'; base.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(prefix='nzxt-window-',dir=base) as profile:
                    rc=subprocess.call(['flatpak','run',app,'--user-data-dir='+profile,'--no-first-run','--disable-background-networking','--app='+url])
                if rc==0:
                    if shutdown: shutdown()
                    return
            except (OSError,subprocess.TimeoutExpired): pass
    print('No standalone window renderer available. Install the optional Qt window or run with --browser. '+url,flush=True)
    if shutil.which('kdialog'):
        subprocess.run(['kdialog','--error','No standalone window renderer available. Install the optional Qt window or run nzxt-rgb-controller --browser.'],check=False)
    if shutdown: shutdown()


def restart_after_update(outcome,args):
    # A separate process lets the old Qt child detect the end of its parent.
    message='System Harbour could not restart. Reopen it from the application menu.'
    if outcome!='repair':
        cmd=[sys.executable,str(ROOT/'controller.py'),'--update-result',outcome]
        if args.cli: cmd.extend(['--cli',args.cli])
        if args.browser: cmd.append('--browser')
        if args.no_browser: cmd.append('--no-browser')
        try:
            subprocess.Popen(cmd,start_new_session=True)
            return
        except OSError:
            pass
    else:
        message='Update recovery failed. Reinstall System Harbour from a known-good SteamOS ZIP.'
    print(message,flush=True)
    if shutil.which('kdialog'):
        subprocess.run(['kdialog','--error',message],check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', help='Absolute path to nzxt-rgb executable')
    parser.add_argument('--no-auth', action='store_true', help='Skip initial terminal sudo authentication')
    parser.add_argument('--demo', action='store_true', help='Simulate commands without accessing hardware')
    parser.add_argument('--browser', action='store_true', help='Explicitly open a normal browser tab instead of the standalone window')
    parser.add_argument('--login', action='store_true', help='Launch at desktop login using saved window preferences')
    parser.add_argument('--no-browser', action='store_true', help='Print URL without opening browser')
    parser.add_argument('--sudo-fallback', action='store_true', help='Use existing terminal sudo authentication; prefer device permissions setup')
    from app_updates import Updates, RESULTS
    parser.add_argument('--update-result', choices=RESULTS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    from desktop_preferences import DesktopPreferences, single_instance
    instance=None
    if not args.demo:
        instance=single_instance(CONFIG)
        if instance is None:
            print('Controller already running. Use its window or tray icon.',flush=True); return
    sys.modules.setdefault('controller', sys.modules[__name__])
    from portable import PortableController
    from reliability import apply_pending, WorkspaceSettings
    restore_status=''
    blocked=''
    if instance is not None or args.demo:
        try: restore_status=apply_pending(CONFIG,args.demo)
        except (OSError,ValueError,TypeError,AttributeError,RecursionError,KeyError):
            blocked=restore_status='Backup restore failed. Check the pending file. Automatic startup paused.'
    workspace=WorkspaceSettings(CONFIG,args.demo)
    if workspace.warning:
        blocked=workspace.warning
        restore_status=(restore_status+' '+blocked).strip()
    controller = PortableController(args.cli, demo=args.demo, sudo_fallback=args.sudo_fallback)
    workspace.prepare_first_run(controller)
    controller.startup_blocked=workspace.warning or blocked
    blocked=controller.startup_blocked
    if (not blocked and args.sudo_fallback and not args.demo and controller.sudo and not args.no_auth
            and controller.binary=='/usr/bin/liquidctl' and sys.stdin.isatty()):
        print('System Harbour: authenticate sudo in this terminal if prompted.', flush=True)
        if subprocess.run([controller.sudo, '-v']).returncode != 0:
            print('Authentication failed; diagnostics remain available.', flush=True)
    server = Server(('127.0.0.1', 0), Handler); server.controller = controller; server.token = secrets.token_urlsafe(32); server.restore_status=restore_status
    from rgb_install import DriverPreparation
    server.driver_preparation=DriverPreparation()
    server.workspace=workspace
    server.updates=Updates()
    server.update_result=RESULTS.get(args.update_result,'')
    server.desktop=DesktopPreferences(controller.config, controller.demo)
    server.monitor = LiveMonitor(controller)
    from system_monitor import SnapshotReader
    server.host_reader=SnapshotReader(lambda:host_readings(server),monitoring_clock)
    from game_profiles import GameProfiles
    server.profiles=GameProfiles(controller,server.monitor.snapshot); server.profiles.startup_pending=not controller.setup_pending; server.profiles.start()
    from reliability import StartupGPU
    server.startup_gpu=StartupGPU(server,manual_launch=not (args.login or args.no_browser or args.update_result))
    from beta_features import ThermalLighting
    server.thermal_lighting=ThermalLighting()
    url = f'http://127.0.0.1:{server.server_port}/#{server.token}'
    print('System Harbour: '+url, flush=True)
    if not args.no_browser: window_thread=threading.Timer(.2, open_ui, args=(url,server.shutdown,args.browser,args.login,controller.config,args.demo)); window_thread.daemon=True; window_thread.start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        server.driver_preparation.cancel()
        controller.fan_tests.close()
        server.thermal_lighting.stop('Controller exiting; temperature lighting stopped.')
        server.profiles.close()
        controller.finish_lcd_test()
        controller.lights.finish_identify()
        server.host_reader.close()
        server.monitor.close()
        controller.radiator_boost.stop()
        controller.external.manager.stop()
        server.server_close()
        # Switch files only after shutdown, before releasing the per-user instance lock.
        outcome=server.updates.finish(server,verify_launch=True) if instance is not None and server.updates.pending else None
        if instance is not None: instance.close()
    if outcome:
        restart_after_update(outcome,args)

if __name__ == '__main__': main()
