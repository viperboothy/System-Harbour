"""Opt-in cooling experiments. No privileged writes, module loading or automatic startup."""
import os
import re
import time
import threading
from pathlib import Path

NCT_DRIVERS = {'nct6106','nct6116','nct6126','nct5525','nct6775','nct6776','nct6779',
               'nct6791','nct6792','nct6793','nct6795','nct6796','nct6797','nct6798','nct6799'}


def read_int(path):
    try: return int(path.read_text().strip())
    except (OSError, ValueError): return None


def motherboard_channels(root=Path('/sys/class/hwmon')):
    """Enumerate only known motherboard controllers; never infer a physical header label."""
    rows=[]
    for dev in sorted(root.glob('hwmon*')):
        try: driver=(dev/'name').read_text().strip()
        except OSError: continue
        if driver not in NCT_DRIVERS and driver not in ('asus_wmi_sensors','asus_ec_sensors','asus_wmi','it87'): continue
        for fan in sorted(dev.glob('fan*_input')):
            m=re.fullmatch(r'fan([1-9][0-9]*)_input',fan.name)
            if not m: continue
            n=m[1]; mode=dev/f'pwm{n}_enable'; rpm=read_int(fan); current=read_int(mode)
            rows.append({'id':f'{dev.name}:{driver}:{n}', 'driver':driver,'channel':int(n),'rpm':rpm,'mode':current,
                         'boost':driver in NCT_DRIVERS and current in (2,3,4,5) and rpm is not None and rpm>0 and os.access(mode,os.W_OK)})
    return rows


def competing_board_control(proc=Path('/proc')):
    for path in proc.glob('[0-9]*/comm'):
        try: name=path.read_text().strip().lower()
        except OSError: continue
        if name in ('fancontrol','coolercontrold','coolercontrol','thinkfan','fancontrold','nbfc_service'):
            return True
    return False


def motherboard_boost(identifier, confirmed, *, root=Path('/sys/class/hwmon'), sleep=time.sleep):
    if confirmed is not True: raise ValueError('Confirm the selected physical header is a case fan, not a pump or CPU/radiator fan.')
    if competing_board_control(): raise ValueError('Competing motherboard fan software detected. No changes made.')
    row=next((r for r in motherboard_channels(root) if r['id']==identifier and r['boost']),None)
    if not row: raise ValueError('No compatible writable automatic-mode header with readable RPM. No changes made.')
    dev=root/identifier.split(':')[0]; identity=dev.resolve(); n=row['channel']; mode=dev/f'pwm{n}_enable'; fan=dev/f'fan{n}_input'; old=row['mode']
    # NCT6775 documentation: mode 0 disables regulation and requests maximum speed.
    # Never select manual/low PWM. Recheck identity before writing or restoring.
    def same():
        try: return dev.resolve()==identity and (dev/'name').read_text().strip()==row['driver']
        except OSError: return False
    before=row['rpm']; after=None; error=None; restored=False
    if not same() or read_int(mode)!=old: raise ValueError('Header changed. Rescan first.')
    try:
        mode.write_text('0\n'); sleep(3)
        if not same() or read_int(mode)!=0: raise ValueError('Full-speed mode not retained.')
        after=read_int(fan)
        if not after or after<before*0.8: raise ValueError('Fan response not verified.')
    except (OSError,ValueError) as e: error=str(e)
    finally:
        try:
            if same() and read_int(mode)==0:
                mode.write_text(str(old)+'\n'); restored=read_int(mode)==old
            elif same() and read_int(mode)==old: restored=True
        except OSError: pass
    return {'ok':error is None and restored,'before_rpm':before,'test_rpm':after,'automatic_restored':restored,
            'message':(error+'; ' if error else 'Full-speed command and RPM observed; ')+('original automatic mode restored.' if restored else 'automatic mode not verified; check firmware fan control immediately.')}


def cpu_floor(temp, mode, base):
    if type(base) is not int or not 40<=base<=100 or mode not in ('cpu','combined'): raise ValueError('Invalid radiator mode or floor.')
    if not isinstance(temp,(int,float)) or not 0<temp<=125: raise ValueError('CPU temperature unavailable.')
    # CPU mode is more responsive, combined mode uses a slower boost; both keep the native coolant ramp.
    start=40 if mode=='cpu' else 50
    boost=40 if temp<=start else 100 if temp>=75 else round(40+60*(temp-start)/(75-start))
    return max(base,boost)


def radiator_curve(floor):
    return [(0,floor),(35,floor),(40,max(80,floor)),(45,100),(59,100)]


def radiator_args(floor):
    return ['set','fan','speed',*[str(v) for point in radiator_curve(floor) for v in point]]


def case_rpm(raw):
    return {int(n):int(v) for n,v in re.findall(r'(?im)^[\s├└─│]*Fan\s*(\d+)\s+speed\s*:?\s*(\d+)\s*rpm\b',raw)}


def calibrate(c, settings, sleep=time.sleep):
    """Supervised descending NZXT test. Results advisory; never save/apply a new minimum."""
    from controller import parse_telemetry
    if not isinstance(settings,dict) or settings.get('confirmed') is not True: raise ValueError('Authorise supervised static fan testing first.')
    group=settings.get('group'); channel=settings.get('channel')
    if group not in ('radiator','case'): raise ValueError('Unsupported calibration group.')
    if c.demo: raise ValueError('Calibration requires real hardware.')
    rad=group=='radiator'; device='nzxt-kraken' if rad else 'nzxt-fan-hub'
    if not rad and (settings.get('case_confirmed') is not True or channel not in ('fan1','fan2','fan3')): raise ValueError('Confirm case fan wiring and choose one populated output.')
    if rad and settings.get('radiator_confirmed') is not True: raise ValueError('Authorise low-duty radiator testing first.')
    if not (c.kraken_initialized if rad else c.hub_fan_initialized): raise ValueError('Initialize selected hardware first.')
    logs=[]; samples=[]; touched=False; recovered=False; failure=None
    def run(args):
        r=c.run(args,device); logs.append(r)
        if not r['ok']: raise ValueError('Command failed: '+str(r.get('output',''))[:200])
        return r['output']
    def rpm():
        raw=run(['status'])
        if rad:
            t=parse_telemetry(raw)
            if not (0<t.get('liquid',999)<35 and t.get('pump',0)>0): raise ValueError('Coolant/pump limit reached.')
            return t.get('fan')
        return case_rpm(raw).get(int(channel[-1]))
    def set_duty(duty):
        run(radiator_args(duty) if rad else ['set',channel,'speed',str(duty)])
    try:
        if not (rpm() or 0)>0: raise ValueError('Selected fan must initially report nonzero RPM.')
        touched=True
        for duty in (100,60,50,40,30,25,20,15):
            set_duty(duty); sleep(3); a=rpm(); sleep(2); b=rpm()
            samples.append({'duty':duty,'rpm':[a,b]})
            if not a or not b: break
    except (ValueError,OSError) as e: failure=str(e)
    finally:
        if touched:
            try:
                run(['set','fan' if rad else channel,'speed','100']);sleep(3);recovered=bool(rpm())
                if rad: c.cooling={'mode':'full','points':[(0,100),(59,100)]}
            except (ValueError,OSError): recovered=False
    good=[s['duty'] for s in samples if all(s['rpm'])]
    return {'ok':failure is None and recovered and bool(good),'samples':samples,'minimum_observed':min(good) if good else None,
            'recovery_rpm_observed':recovered,'results':logs,'message':(failure+'; ' if failure else '')+('Full speed recovery reported. ' if recovered else 'Recovery not verified. ')+ 'Lowest requested duty with reported rotation only; actual duty, cold restart and physical rotation are not certified.'}


class RadiatorBoost:
    """Bounded, opt-in CPU boost. Every command retains a device-side coolant curve."""
    def __init__(self,c):
        self.c=c; self.stop_event=threading.Event(); self.thread=None; self.active=False; self.message='Inactive'; self.floor=None; self.recovery_ok=None
    def state(self): return {'active':self.active,'message':self.message,'floor':self.floor,'recovery_ok':self.recovery_ok}
    def _sensor(self):
        from controller import cpu_temperature,parse_telemetry
        cpu=cpu_temperature(); r=self.c.run(['status'],'nzxt-kraken'); t=parse_telemetry(r['output']) if r['ok'] else {}
        if not cpu or not (0<t.get('liquid',999)<40 and t.get('pump',0)>0 and t.get('fan',0)>0): raise ValueError('CPU/coolant/pump/fan telemetry unavailable or outside test limits.')
        if cpu['temperature']>=85: raise ValueError('CPU validation limit reached.')
        return cpu['temperature']
    def _write(self,floor):
        r=self.c.run(radiator_args(floor),'nzxt-kraken')
        if not r['ok']: raise ValueError('Radiator curve rejected.')
        self.floor=floor; self.c.cooling={'mode':'normal','points':radiator_curve(floor)}
    def start(self,s):
        if self.c.demo: raise ValueError('CPU cooling validation requires real hardware.')
        if s.get('confirmed') is not True: raise ValueError('Authorise supervised radiator testing first.')
        mode=s.get('mode'); base=s.get('floor'); cpu_floor(50,mode,base)
        with self.c.lock:
            if self.active: raise ValueError('Stop the current CPU radiator test first.')
            if not self.c.kraken_initialized: raise ValueError('Initialize Kraken first.')
            temp=self._sensor()
            try: self._write(cpu_floor(temp,mode,base))
            except (ValueError,OSError) as e:
                try: good=self.c.run(['set','fan','speed','100'],'nzxt-kraken')['ok']
                except (ValueError,OSError): good=False
                if good: self.c.cooling={'mode':'full','points':[(0,100),(59,100)]}
                raise ValueError(str(e)+(' Full-speed recovery requested; verify RPM.' if good else ' Recovery failed; check fans immediately.')) from e
            self.stop_event.clear(); self.recovery_ok=None; self.active=True; self.message='Supervised CPU boost active (up to 10 minutes).'
            self.thread=threading.Thread(target=self._loop,args=(mode,base),daemon=True); self.thread.start()
        return self.state()
    def _loop(self,mode,base):
        deadline=time.monotonic()+600; reason='Test ended.'
        try:
            while not self.stop_event.wait(4) and time.monotonic()<deadline:
                with self.c.lock:
                    temp=self._sensor(); new=cpu_floor(temp,mode,base)
                    if new>self.floor or self.floor-new>=5: self._write(new)
        except (ValueError,OSError) as e: reason=str(e)
        finally:
            with self.c.lock:
                try:
                    r=self.c.run(['set','fan','speed','100'],'nzxt-kraken'); good=r['ok']
                    if good: self.c.cooling={'mode':'full','points':[(0,100),(59,100)]}
                except (OSError,ValueError): good=False
                self.message=reason+(' Full-speed recovery requested; verify RPM.' if good else ' Recovery failed; check cooling immediately.')
                self.recovery_ok=good; self.active=False; self.floor=None
    def stop(self):
        self.stop_event.set()
        if self.thread and self.thread.is_alive(): self.thread.join(timeout=45)
        return self.state()
