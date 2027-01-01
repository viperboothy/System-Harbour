"""Multi-vendor GPU telemetry and explicitly authorized AMD firmware fan curves."""
from pathlib import Path
import csv
import io
import math
import os
import re
import shutil
import subprocess
from functools import lru_cache

@lru_cache(maxsize=8)
def integrated_pci_inventory(bucket):
    from hardware_inventory import pci_inventory
    return {(g['address'],g['vendor'],g['device']) for g in pci_inventory() if g.get('integrated')}

VENDORS={'0x1002':'AMD','0x10de':'NVIDIA','0x8086':'Intel'}
HWMON={'AMD':{'amdgpu','radeon'},'NVIDIA':{'nouveau','nvidia'},'Intel':{'i915','xe'}}
PCI=re.compile(r'([0-9a-f]{4,8}):([0-9a-f]{2}):([0-9a-f]{2})\.([0-7])',re.I)

def read(p):
    try: return p.read_text().strip()
    except OSError: return None

def number(p,scale=1):
    try: return round(int(read(p))/scale,1) if scale!=1 else int(read(p))
    except (TypeError,ValueError,OverflowError): return None

def pci_id(value):
    m=PCI.fullmatch(value.strip())
    if not m: return None
    return f'{int(m[1],16):04x}:{m[2].lower()}:{m[3].lower()}.{m[4]}'

def metric(value):
    try:
        v=float(value.strip())
        return v if math.isfinite(v) and v>=0 else None
    except (ValueError,TypeError): return None

def nvidia_sensors():
    """Use installed driver utility, never install a driver or invoke sudo."""
    exe=shutil.which('nvidia-smi')
    if not exe: return {}
    try:
        p=subprocess.run([exe,'--query-gpu=pci.bus_id,name,temperature.gpu,fan.speed,utilization.gpu,power.draw','--format=csv,noheader,nounits'],capture_output=True,text=True,errors='replace',timeout=2,check=False)
    except (OSError,subprocess.TimeoutExpired): return {}
    if p.returncode: return {}
    out={}
    for row in csv.reader(io.StringIO(p.stdout),skipinitialspace=True):
        if len(row)!=6 or not (pci:=pci_id(row[0])): continue
        temp,duty,util,power=map(metric,row[2:])
        out[pci]={'name':row[1].strip(),'temperatures':{'gpu':temp} if temp is not None else {},'duty':duty if duty is not None and duty<=100 else None,'utilization':util if util is not None and util<=100 else None,'power':power}
    return out

def gpus(root=Path('/sys/class/drm'),pci_root=None,nvidia_reader=None):
    root=Path(root)
    if pci_root is None and root==Path('/sys/class/drm'): pci_root=Path('/sys/bus/pci/devices')
    devices=[p/'device' for p in sorted(root.glob('card*')) if re.fullmatch(r'card\d+',p.name)]
    if pci_root is not None:
        devices.extend(p for p in sorted(Path(pci_root).glob('*')) if (read(p/'class') or '').startswith('0x03'))
    out=[]; seen=set(); nv=None
    # PCI names are cached for a minute; exact IDs work without lspci. Do not hide unknown or discrete cards.
    integrated=integrated_pci_inventory(int(time.monotonic()//60)) if root==Path('/sys/class/drm') else set()
    for dev in devices:
        vendor=VENDORS.get(read(dev/'vendor'))
        if not vendor: continue
        try: pci=pci_id(dev.resolve().name)
        except (OSError,RuntimeError): continue
        if not pci or pci in seen: continue
        seen.add(pci)
        vendor_id=read(dev/'vendor') or ''; device_id=read(dev/'device') or ''
        if (vendor_id,device_id)==('0x1002','0x13c0') or (pci,vendor_id.removeprefix('0x'),device_id.removeprefix('0x')) in integrated: continue
        driver=(dev/'driver').resolve().name if (dev/'driver').is_symlink() else None
        hw=next((p for p in sorted((dev/'hwmon').glob('hwmon*')) if read(p/'name') in HWMON[vendor]),None)
        if hw and not driver: driver=read(hw/'name')
        curve=dev/'gpu_od/fan_ctrl/fan_curve'; text=read(curve) if vendor=='AMD' else None
        temps={}; thermal_limits={}; pwm=maxp=rpm=power=None
        if hw:
            for i in range(1,9):
                val=number(hw/f'temp{i}_input',1000)
                if val is not None:
                    label=read(hw/f'temp{i}_label') or f'temp{i}'
                    temps[label]=val
                    limits={kind:limit for kind in ('max','crit','emergency') if (limit:=number(hw/f'temp{i}_{kind}',1000)) is not None and 0<limit<=150}
                    if limits: thermal_limits[label]=limits
            pwm=number(hw/'pwm1'); maxp=number(hw/'pwm1_max'); rpm=number(hw/'fan1_input')
            power=number(hw/'power1_average',1000000)
            if power is None: power=number(hw/'power1_input',1000000)
        duty=round(pwm*100/maxp) if pwm is not None and maxp and 0<=pwm<=maxp else None
        util=number(dev/'gpu_busy_percent') if vendor=='AMD' else None
        device=read(dev/'device'); name=f'{vendor} GPU'+(f' ({device})' if device else '')
        # The PCI chip ID alone is shared by several Radeon models.
        if vendor=='AMD' and device=='0x7550':
            name=('Sapphire Radeon RX 9070 XT Pure' if (read(dev/'subsystem_vendor'),read(dev/'subsystem_device'))==('0x1da2','0x3490') else 'AMD Radeon RX 9070 series (Navi 48)')
        elif vendor=='AMD' and device=='0x13c0': name='AMD Radeon Graphics (Granite Ridge)'
        backend=driver or 'PCI inventory'
        if vendor=='NVIDIA' and driver in ('nvidia',None):
            # A transient optional utility failure must not remove another
            # card's working hwmon data or substitute its sensor values.
            if nv is None:
                try:nv=(nvidia_reader or nvidia_sensors)()
                except (OSError,ValueError,TypeError,ArithmeticError,csv.Error,subprocess.SubprocessError):nv={}
                if not isinstance(nv,dict):nv={}
            data=nv.get(pci,{})
            if isinstance(data,dict) and data and isinstance(data.get('temperatures',{}),dict):
                name=data.get('name') or name; temps.update(data.get('temperatures',{})); backend='nvidia-smi'
                if data.get('duty') is not None: duty=data['duty']
                if data.get('utilization') is not None: util=data['utilization']
                if data.get('power') is not None: power=data['power']
        fan_control=curve_info(dev,driver,text)
        diagnostics=fan_diagnostics(dev,driver)
        vram_total=number(dev/'mem_info_vram_total')
        vram_used=number(dev/'mem_info_vram_used')
        if vram_total is None or vram_total<=0 or vram_used is None or not 0<=vram_used<=vram_total:
            vram_used=vram_total=None
        out.append(dict(pci=pci,device=device,vram_total=vram_total,vram_used=vram_used,vendor=vendor,name=name,driver=driver,backend=backend,temperatures=temps,thermal_limits=thermal_limits,rpm=rpm,duty=duty,utilization=util,power=power,curve_present=text is not None,curve_writable=text is not None and os.access(curve,os.W_OK),curve=text,zero_rpm=vendor=='AMD' and read(dev/'gpu_od/fan_ctrl/fan_zero_rpm_enable') is not None,pwm_present=bool(hw and (hw/'pwm1').exists()),control_enabled=fan_control is not None, fan_control=fan_control,fan_diagnostics=diagnostics))
    return out

# Firmware-managed curves only. No manual PWM, clocks, power or module changes.
import json
import stat
import sys
import threading
import select
import atexit
import socket
import struct
import hashlib
import time

CURVE_LOCK=threading.Lock()
_CHECK_LOCK=threading.Lock()
_ACTIVE_CHECKS={}
_BOUNDED_CHECKS=frozenset(('apply','minimum_pwm','static_test','static_hold','curve_hold'))

def parse_curve(text):
    if not isinstance(text,str): return None
    points=[list(map(int,m)) for m in re.findall(r'^\s*(\d+):\s*(\d+)C\s+(\d+)%\s*$',text,re.M)]
    tr=re.search(r'^\s*FAN_CURVE\(hotspot temp\):\s*(\d+)C\s+(\d+)C\s*$',text,re.M)
    pr=re.search(r'^\s*FAN_CURVE\(fan speed\):\s*(\d+)%\s+(\d+)%\s*$',text,re.M)
    if not (tr and pr and 2<=len(points)<=10 and [p[0] for p in points]==list(range(len(points)))): return None
    tlo,thi=map(int,tr.groups()); plo,phi=map(int,pr.groups())
    if not (0<=tlo<thi<=120 and 0<=plo<phi==100 and tlo+len(points)-1<=min(85,thi)): return None
    current=[p[1:] for p in points]
    # Firmware may report all-zero placeholders even with usable edit ranges.
    # Factory values need not satisfy our stricter custom-curve safety policy.
    current_valid=(all(tlo<=t<=thi and plo<=d<=phi for t,d in current)
                   and all(a[0]<b[0] for a,b in zip(current,current[1:])))
    return dict(points=current,current_valid=current_valid,temp_min=tlo,temp_max=min(85,thi),duty_min=max(15,plo),duty_max=phi)

def curve_info(dev,driver,text):
    if driver!='amdgpu': return None
    info=parse_curve(text)
    try:
        if not info or not (dev/'gpu_od/fan_ctrl/fan_curve').stat().st_mode & stat.S_IWUSR: return None
    except OSError: return None
    info['suggested']=recommended_curve(info)
    return info

def zero_state(raw):
    if not raw: return None
    m=re.search(r'^\s*(?:FAN_ZERO_RPM_ENABLE:\s*)?([01])\s*$',raw,re.M)
    return bool(int(m.group(1))) if m else None

def zero_path(dev):
    path=dev/'gpu_od/fan_ctrl/fan_zero_rpm_enable'
    try:
        if path.stat().st_mode & stat.S_IWUSR and zero_state(read(path)) is not None: return path
    except OSError: pass
    return None

def zero_control_absent(dev):
    """Only an explicitly missing interface permits curve-only fallback, not a read error."""
    try:
        (dev/'gpu_od/fan_ctrl/fan_zero_rpm_enable').stat()
    except FileNotFoundError: return True
    except OSError: pass
    return False

def minimum_info(dev):
    path=dev/'gpu_od/fan_ctrl/fan_minimum_pwm'
    raw=read(path) or ''
    m=re.fullmatch(r'FAN_MINIMUM_PWM:\s*(\d+)\s+OD_RANGE:\s*MINIMUM_PWM:\s*(\d+)\s+(\d+)\s*',raw)
    if not m: return None
    current,lo,hi=map(int,m.groups())
    try:
        if not path.stat().st_mode & stat.S_IWUSR or not 0<=lo<=current<=hi<=100: return None
    except OSError: return None
    return dict(current=current,min=lo,max=hi)

def factory_paths(dev):
    # Only fan attributes managed by this app, never the global OD table.
    base=dev/'gpu_od/fan_ctrl'
    paths=[]
    for name in ('fan_minimum_pwm','fan_zero_rpm_enable','fan_curve'):
        path=base/name
        try:
            if path.is_file() and path.stat().st_mode & stat.S_IWUSR and read(path) is not None:
                paths.append(path)
        except OSError: pass
    return paths

def restore_factory(dev,writer=None):
    writer=writer or curve_write
    paths=factory_paths(dev)
    if not paths: raise ValueError('No writable AMD cooling reset interface is available.')
    done=[]; errors=[]
    for path in paths:
        try:
            writer(path,'r'); done.append(path.name)
        except (OSError,ValueError) as e: errors.append(path.name+': '+str(e))
    return {'ok':not errors,'reset_attributes':done,'errors':errors,
            'message':('Factory cooling reset commands accepted for '+', '.join(done)+'. Physical cooling is not verified.' if not errors else 'Cooling reset incomplete: '+ '; '.join(errors)+'. Reboot and verify factory cooling before GPU load.'),
            'observation':fan_observation(dev)}

def operation_path(pci,operation,root=Path('/sys/bus/pci/devices')):
    if operation=='factory_reset':
        paths=factory_paths(amd_device(pci,root))
        if not paths: raise ValueError('No writable AMD cooling reset interface is available.')
        return paths[0]
    if operation in ('minimum_pwm','minimum_reset'):
        dev=amd_device(pci,root)
        if not minimum_info(dev): raise ValueError('Adjustable automatic fan minimum is unavailable.')
        return dev/'gpu_od/fan_ctrl/fan_minimum_pwm'
    return zero_path(amd_device(pci,root)) if operation=='zero_rpm' else curve_path(pci,root)

def validate_minimum(dev,value):
    info=minimum_info(dev)
    if not info or type(value) is not int or not max(info['current'],info['min'])<=value<=info['max']:
        raise ValueError('Choose a supported fan minimum at or above the current value; use Restore automatic minimum to lower it.')
    return info

def fan_observation(dev):
    """Read-only observations, not proof of a physical fan response."""
    base=dev/'gpu_od/fan_ctrl'
    hw=next((p for p in sorted((dev/'hwmon').glob('hwmon*')) if read(p/'name')=='amdgpu'),None)
    return {'zero_rpm_raw':read(base/'fan_zero_rpm_enable'),
            'zero_rpm_enabled':zero_state(read(base/'fan_zero_rpm_enable')),
            'zero_rpm_editable':zero_path(dev) is not None,
            'zero_control_absent':zero_control_absent(dev),
            'zero_rpm_stop_temperature_raw':read(base/'fan_zero_rpm_stop_temperature'),
            'fan_rpm':number(hw/'fan1_input') if hw else None,
            'pwm_raw':number(hw/'pwm1') if hw else None,
            'pwm_max':number(hw/'pwm1_max') if hw else None,
            'hotspot':next((number(hw/f'temp{i}_input',1000) for i in range(1,9) if (read(hw/f'temp{i}_label') or '').lower() in ('junction','hotspot','hot spot')),None) if hw else None,
            'memory_temperature':next((number(hw/f'temp{i}_input',1000) for i in range(1,9) if (read(hw/f'temp{i}_label') or '').lower() in ('mem','memory','vram')),None) if hw else None,
            'utilization':number(dev/'gpu_busy_percent'),
            'kernel':os.uname().release,
            'pwm_enable':number(hw/'pwm1_enable') if hw else None,
            'acoustic_limit_raw':read(base/'acoustic_limit_rpm_threshold'),
            'minimum_pwm_raw':read(base/'fan_minimum_pwm'),
            'minimum_pwm':minimum_info(dev),
            'performance_level':read(dev/'power_dpm_force_performance_level')}

def fan_diagnostics(dev, driver, mask_path=Path('/sys/module/amdgpu/parameters/ppfeaturemask')):
    """Read-only explanation of fan capability; never change the kernel or sysfs."""
    if driver != 'amdgpu':
        return {'reason':'This driver currently supports monitoring only in this application.'}
    path=dev/'gpu_od/fan_ctrl/fan_curve'
    raw_mask=read(mask_path)
    try: overdrive=bool(int(raw_mask,0)&0x4000)
    except (ValueError,TypeError): overdrive=None
    result={'path':str(path), 'ppfeaturemask':raw_mask, 'overdrive':overdrive,
            'kernel':os.uname().release, 'curve_mode':None, 'read_error':None,
            'raw_curve':None, 'writable':False, **fan_observation(dev)}
    try:
        mode=path.stat().st_mode
        result['curve_mode']=oct(stat.S_IMODE(mode))
        result['writable']=os.access(path,os.W_OK)
        result['raw_curve']=path.read_text().strip()
    except OSError as e:
        result['read_error']=f'{type(e).__name__}: {e.strerror or str(e)}'
    mode = mode if result['curve_mode'] is not None else 0
    raw=result['raw_curve']
    if info:=curve_info(dev,driver,raw):
        reason=('Firmware fan curve available.' if info['current_valid'] else 'Firmware reports invalid or uninitialised current points; edit ranges are valid. Suggested curve available; no changes made.')
    elif overdrive is False and (raw is None or not (mode & stat.S_IWUSR)):
        reason='AMD OverDrive capability bit is disabled. This may prevent firmware fan control; enabling it requires a driver configuration change and reboot.'
    elif result['curve_mode'] is None:
        reason='Driver does not expose the firmware fan curve file.' if isinstance(result['read_error'],str) and result['read_error'].startswith('FileNotFoundError') else 'Could not inspect the firmware fan curve file.'
    elif raw is None:
        reason='Firmware curve exists but could not be read: '+str(result['read_error'])
    elif not mode & stat.S_IWUSR:
        reason='Driver exposes a read-only firmware fan curve, not a user permission problem.'
    else:
        reason='Firmware curve format or driver limits do not meet the current safety requirements.'
    result['reason']=reason
    if overdrive is False:
        # Preserve every existing driver flag; advice only, never modify boot files.
        result['overdrive_boot_parameter']=f'amdgpu.ppfeaturemask=0x{int(raw_mask,0)|0x4000:x}'
    return result

def recommended_curve(info):
    n=len(info['points']); lo=info['temp_min']; hi=info['temp_max']
    start=max(lo,min(40,hi-n+1)); floor=info['duty_min']
    points=[[round(start+(hi-start)*i/(n-1)),max(floor,round(30+70*i/(n-1)))] for i in range(n)]
    try: validate_curve(info,points)
    except ValueError: points=[[t,100] for t,_ in points]
    return points

def validate_curve(info,points):
    if not info or not isinstance(points,list) or len(points)!=len(info['points']): raise ValueError('Driver curve unavailable or wrong number of points.')
    for p in points:
        if not isinstance(p,list) or len(p)!=2 or any(type(v) is not int for v in p): raise ValueError('Enter whole-number temperature and duty points.')
        if not info['temp_min']<=p[0]<=info['temp_max'] or not info['duty_min']<=p[1]<=100: raise ValueError('Point outside the safe driver range.')
    if any(a[0]>=b[0] or a[1]>b[1] for a,b in zip(points,points[1:])): raise ValueError('Temperatures must increase and duty must not decrease.')
    if points[-1][1]!=100: raise ValueError('Last point must be 100% at or below 85°C hotspot.')
    # Do not allow an almost-flat low-duty curve until the final anchor.
    def duty_at(t):
        if t<=points[0][0]: return points[0][1]
        for a,b in zip(points,points[1:]):
            if t<=b[0]: return a[1]+(b[1]-a[1])*(t-a[0])/(b[0]-a[0])
        return points[-1][1]
    if duty_at(70)<55 or duty_at(80)<80: raise ValueError('Curve must reach at least 55% at 70°C and 80% at 80°C hotspot.')
    return points

def cooling_conflicts(root=Path('/proc')):
    names={'lact','lactd','lact-daemon','coolercontrol','coolercontrold','corectrl','corectrl_helper','tuxclocker','tuxclockerd','fancontrol','amdgpu-fan','amdgpu-fancontrol','cagt','greenwithenvy'}
    return sorted({name for p in root.glob('[0-9]*/comm') if (name:=read(p)) and name.lower() in names})

def validate_pci(pci):
    if not isinstance(pci,str) or not re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]',pci): raise ValueError('Invalid GPU PCI address.')

def amd_device(pci,root=Path('/sys/bus/pci/devices')):
    validate_pci(pci)
    dev=root/pci
    if read(dev/'vendor')!='0x1002' or not (read(dev/'class') or '').startswith('0x03') or not (dev/'driver').is_symlink() or (dev/'driver').resolve().name!='amdgpu': raise ValueError('Selected device is not a supported AMD GPU.')
    return dev

def curve_path(pci,root=Path('/sys/bus/pci/devices')):
    path=amd_device(pci,root)/'gpu_od/fan_ctrl/fan_curve'
    if not path.is_file() or not path.stat().st_mode & stat.S_IWUSR: raise ValueError('Driver does not expose an editable firmware fan curve.')
    return path

def curve_write(path,value):
    with path.open('w') as f: f.write(value+'\n')

def static_points(raw, duty):
    """Firmware flat curve, for a bounded idle test only (LACT 0.10.1 reference)."""
    info=parse_curve(raw)
    limits=re.search(r'^\s*FAN_CURVE\(hotspot temp\):\s*(\d+)C\s+(\d+)C\s*$',raw or '',re.M)
    if not info or not limits or type(duty) is not int or not max(40,info['duty_min'])<=duty<=100:
        raise ValueError('Static test requires editable firmware ranges and a whole-number speed of 40–100%.')
    lo,hi=map(int,limits.groups())
    return [[lo,duty]]+[[hi,duty] for _ in info['points'][1:]]

def curve_duty(points,temp):
    if temp<=points[0][0]: return points[0][1]
    for (a,x),(b,y) in zip(points,points[1:]):
        if temp<=b: return x+(y-x)*(temp-a)/(b-a)
    return points[-1][1]

def validate_supervised_curve(raw, spec):
    if not isinstance(spec,dict) or type(spec.get('zero')) is not bool:
        raise ValueError('Choose a curve and a Zero RPM preference.')
    return validate_curve(parse_curve(raw),spec.get('points'))

def supervised_match(obs, expected, zero=False, flat=True):
    raw,maximum,rpm=(obs.get(k) for k in ('pwm_raw','pwm_max','fan_rpm'))
    actual=round(raw*100/maximum,1) if type(raw) is int and type(maximum) is int and maximum>0 and 0<=raw<=maximum else None
    # Never treat stopped fans as a successful verification, even with Zero RPM allowed.
    good=(obs.get('zero_rpm_enabled') is zero and actual is not None and rpm is not None and rpm>0 and
          (abs(actual-expected)<=5 if flat else abs(actual-expected)<=10))
    return actual,good

def zero_rpm_idle_state(obs, previously_stopped=False):
    """Conservative observation of a permitted stop, not proof of restart or firmware hysteresis."""
    if obs.get('zero_rpm_enabled') is not True or obs.get('fan_rpm') != 0 or obs.get('pwm_raw') != 0:
        return False
    match=re.search(r'^FAN_ZERO_RPM_STOP_TEMPERATURE:\s*\n\s*(\d+)\s*$',obs.get('zero_rpm_stop_temperature_raw') or '',re.M)
    temp=obs.get('hotspot')
    if not match or type(temp) not in (int,float): return False
    threshold=int(match.group(1))
    if not 30<=threshold<=80: return False
    # Margin is a local watchdog policy, not a claim about the device's actual hysteresis.
    return temp <= threshold-3 if not previously_stopped else temp < threshold+3

def interrupted_sample(last, now):
    """The watchdog normally samples every two seconds, including after suspend."""
    return now < last or now - last >= 12


MAX_IDLE_UTILIZATION = 20  # Same ceiling as startup qualification.


def invalid_idle_reading(obs, previous=None, limit=70):
    """Reject malformed data or loss of sensors previously present on this card."""
    if not isinstance(obs, dict):
        return True
    load = obs.get('utilization')
    if load is not None or (previous or {}).get('utilization') is not None:
        if type(load) not in (int, float) or not 0 <= load <= MAX_IDLE_UTILIZATION:
            return True
    for field, minimum, cap in (('hotspot', 0.1, limit), ('memory_temperature', 0.1, 90)):
        value = obs.get(field)
        if field != 'hotspot' and value is None and (previous or {}).get(field) is None:
            continue
        if type(value) not in (int, float) or not minimum <= value < cap:
            return True
    rpm, raw, maximum = (obs.get(k) for k in ('fan_rpm', 'pwm_raw', 'pwm_max'))
    return (type(rpm) is not int or rpm < 0 or type(maximum) is not int or maximum <= 0 or
            type(raw) is not int or not 0 <= raw <= maximum)


def static_test(dev,path,duty,writer=curve_write,conflicts=cooling_conflicts,observe=fan_observation,sleep=time.sleep,reset=None,keep=False,curve_spec=None,*,cancelled=None):
    """Single bounded transaction. Always restore factory cooling unless another controller takes over."""
    points=static_points(read(path),duty) if curve_spec is None else validate_supervised_curve(read(path),curve_spec)
    desired_zero=False if curve_spec is None else curve_spec['zero']
    label='static' if curve_spec is None else 'curve'
    zp=zero_path(dev)
    no_zero=zp is None and curve_spec is not None and not desired_zero and zero_control_absent(dev)
    if zp is None and not no_zero: raise ValueError('Supervised cooling requires editable Zero RPM or an absent Zero RPM interface in curve-only mode.')
    required={path.name} | ({zp.name} if zp is not None else set())
    if not required <= {p.name for p in factory_paths(dev)}: raise ValueError('Factory cooling recovery unavailable.')
    expected_zero=None if no_zero else desired_zero
    reset=reset or (lambda d: restore_factory(d,writer))
    started=lease_clock()
    initial=observe(dev)
    if conflicts():
        return {'ok':False,'message':'Competing cooling controller detected. No changes made.',
                'response_check':{'status':'conflict','samples':[],'recovery':None}}
    last_at=lease_clock()
    if interrupted_sample(started,last_at) or invalid_idle_reading(initial):
        raise ValueError('Supervised cooling requires fresh fan telemetry, an idle GPU and a hotspot below 70°C. No change made.')
    if cancelled and cancelled():
        raise ValueError('Supervised cooling cancelled before writing.')
    samples=[]; status='inconclusive'; detail=''; recovery=None; competing=False; idle_stopped=False
    previous=initial
    try:
        # Stage Zero RPM before the curve; commit the curve first, then the staged Zero RPM if needed.
        # Never set minimum PWM, acoustic parameters, direct PWM, or power management here.
        change_zero=zp is not None and zero_state(read(zp)) is not desired_zero
        if change_zero: writer(zp,str(int(desired_zero)))
        for i,(t,d) in enumerate(points): writer(path,f'{i} {t} {d}')
        writer(path,'c')
        if change_zero: writer(zp,'c')
        if (zp is not None and zero_state(read(zp)) is not desired_zero) or (no_zero and not zero_control_absent(dev)): raise OSError('Requested Zero RPM state not retained')
        curve_readback=read(path)
        if curve_spec is not None and (parse_curve(curve_readback) or {}).get('points')!=points:
            raise OSError('Driver curve readback does not match the requested temperature-dependent curve.')
        for i in range(21):
            if cancelled and cancelled():
                status='cancelled'; detail='Supervised cooling cancelled.'; break
            if i: sleep(2)
            if cancelled and cancelled():
                status='cancelled'; detail='Supervised cooling cancelled.'; break
            if conflicts():
                competing=True; status='conflict'; detail='Another cooling controller appeared; no further writes made.'; break
            if curve_spec is not None and (parse_curve(read(path)) or {}).get('points')!=points:
                status='mismatch'; detail='Firmware curve changed during verification.'; break
            obs=observe(dev)
            now = lease_clock()
            if interrupted_sample(last_at, now) or invalid_idle_reading(obs, previous):
                status='safety_stop'; detail='Idle limit, missing telemetry or monitoring interruption.'; break
            rpm,temp,zero=(obs.get(k) for k in ('fan_rpm','hotspot','zero_rpm_enabled'))
            previous=obs; last_at=now
            expected=duty if curve_spec is None else curve_duty(points,temp)
            actual,good=supervised_match(obs,expected,expected_zero,curve_spec is None)
            idle_stopped=bool(desired_zero and actual==0 and zero_rpm_idle_state(obs,idle_stopped))
            samples.append(dict(seconds=i*2,rpm=rpm,duty=actual,hotspot=temp,zero=zero,expected=expected,match=good,zero_idle=idle_stopped))
            if zero is not expected_zero or (no_zero and not zero_control_absent(dev)) or actual is None:
                status='safety_stop'; detail='Temperature or Zero RPM state outside test limits.'; break
            if i>=3 and not any(x['match'] or x['zero_idle'] for x in samples[-3:]):
                status='mismatch'; detail='Requested '+label+' duty was not sustained. '+('Zero RPM may prevent idle verification; retry with it off.' if desired_zero else ''); break
        else:
            status='telemetry_verified' if all(x['match'] for x in samples[-15:]) else 'zero_rpm_idle_unverified' if keep and desired_zero and all(x['match'] or x['zero_idle'] for x in samples[-15:]) else 'inconclusive'
            detail='Reported duty and RPM sustained for the final 28 seconds.' if status=='telemetry_verified' else 'Zero RPM idle permitted; fan restart is not verified. Watchdog remains active.' if status=='zero_rpm_idle_unverified' else 'Reported duty was not consistently maintained.'
    except (OSError,ValueError) as e:
        status='error'; detail=str(e); curve_readback=read(path)
    finally:
        if not competing:
            if conflicts(): competing=True; status='conflict'; detail='Another controller appeared before recovery; no further writes made.'
            else:
                if status in ('telemetry_verified','zero_rpm_idle_unverified'):
                    if cancelled and cancelled():
                        status='cancelled'; detail='Supervised cooling cancelled.'
                    elif interrupted_sample(last_at,lease_clock()):
                        status='safety_stop'; detail='Monitoring interrupted before handover.'
                if not (keep and status in ('telemetry_verified','zero_rpm_idle_unverified')): recovery=reset(dev)
    held=keep and status in ('telemetry_verified','zero_rpm_idle_unverified') and not competing
    ok=status=='telemetry_verified' and (held or bool(recovery and recovery.get('ok')))
    if held:
        return {'ok':True,'holding':True,'zero_control_absent':no_zero,'message':detail+' Supervised '+label+' cooling active; factory cooling will be requested on timeout, unsafe telemetry or session exit. Idle testing only.', 'requested_points':points,'after_curve':locals().get('curve_readback'),'observation':previous,'response_check':{'status':status,'samples':samples,'recovery':None}}
    return {'ok':ok,'message':detail+' '+(recovery['message'] if recovery else 'Factory recovery not performed; verify cooling before load.')+' Cooling test ended; physical cooling is not verified.', 'requested_points':points,'after_curve':locals().get('curve_readback'),'observation':observe(dev),'response_check':{'status':status,'samples':samples,'recovery':recovery}}

def apply_firmware(pci,operation,points=None,root=Path('/sys/bus/pci/devices'),writer=curve_write,conflicts=cooling_conflicts,allow_hold=False,*,cancelled=None,observed_at=None):
    if operation in ('static_hold','curve_hold') and not allow_hold: raise ValueError('Cooling hold requires the supervised administrator session.')
    if operation not in ('apply','reset','zero_rpm','minimum_pwm','minimum_reset','factory_reset','static_test','static_hold','curve_hold'): raise ValueError('Unknown GPU cooling operation.')
    path=operation_path(pci,operation,root)
    if path is None: raise ValueError('Zero RPM control unavailable.')
    before=read(path); info=parse_curve(before) if operation in ('apply','reset') else None
    if operation in ('apply','reset') and not info: raise ValueError('Firmware curve limits are absent or invalid; no changes made.')
    running=conflicts()
    if running: raise ValueError('Stop competing cooling software first: '+', '.join(running))
    if operation=='factory_reset':
        return restore_factory(root/pci,writer)
    if operation in ('static_test','static_hold','curve_hold'):
        return static_test(root/pci,path,points if operation!='curve_hold' else None,writer,conflicts,keep=operation in ('static_hold','curve_hold'),curve_spec=points if operation=='curve_hold' else None,cancelled=cancelled)
    if operation=='reset':
        writer(path,'r')
        return {'ok':True,'message':'Firmware reset command accepted. Factory settings may change Zero RPM. Verify fan behavior.', 'pci':pci, 'before_curve':before, 'after_curve':read(path), 'observation':fan_observation(root/pci)}
    if operation=='zero_rpm':
        if type(points) is not bool or not zero_path(root/pci): raise ValueError('Zero RPM control unavailable.')
    elif operation=='minimum_pwm': validate_minimum(root/pci,points)
    elif operation=='minimum_reset':
        writer(path,'r'); return {'ok':True,'message':'Automatic minimum reset requested; check live cooling.', 'pci':pci,'observation':fan_observation(root/pci)}
    else: validate_curve(info,points)
    # Require a usable hotspot reading before changing cooling. Never edit when hot.
    dev=root/pci; hotspot=[]
    for hw in (dev/'hwmon').glob('hwmon*'):
        if read(hw/'name')!='amdgpu': continue
        for i in range(1,9):
            if (read(hw/f'temp{i}_label') or '').lower() in ('junction','hotspot','hot spot'):
                v=number(hw/f'temp{i}_input',1000)
                if v is not None and 0<v<150: hotspot.append(v)
    if not hotspot or max(hotspot)>=75: raise ValueError('A valid hotspot reading below 75°C is required. Let the GPU cool at idle first.')
    if cancelled and cancelled(): raise ValueError('GPU check cancelled before writing.')
    if observed_at is not None and interrupted_sample(observed_at,lease_clock()):
        raise ValueError('GPU telemetry expired before the change. No change made.')
    if operation=='zero_rpm':
        zp=zero_path(dev)
        old=zero_state(read(zp))
        try:
            writer(zp,str(int(points)))
            writer(zp,'c')
            if zero_state(read(zp)) is not points: raise OSError('Zero RPM readback mismatch')
        except (OSError,ValueError) as e:
            try:
                writer(zp,str(int(old))); writer(zp,'c')
                if zero_state(read(zp)) is not old: raise OSError('Rollback mismatch')
            except (OSError,ValueError) as rollback: raise ValueError(f'Zero RPM failed ({e}); rollback failed ({rollback}). Verify cooling before GPU load.') from e
            raise ValueError(f'Zero RPM failed ({e}); previous setting restored.') from e
        return {'ok':True,'message':'Zero RPM setting saved and verified by the driver. Live RPM is reported separately; firmware may delay fan response.', 'pci':pci,'observation':fan_observation(dev)}
    if operation=='minimum_pwm':
        old=validate_minimum(dev,points)['current']
        try:
            writer(path,str(points)); writer(path,'c')
            if (minimum_info(dev) or {}).get('current')!=points: raise OSError('Minimum PWM readback mismatch')
        except (OSError,ValueError) as e:
            try:
                writer(path,str(old)); writer(path,'c')
                if (minimum_info(dev) or {}).get('current')!=old: raise OSError('Rollback mismatch')
            except (OSError,ValueError) as rollback: raise ValueError(f'Automatic minimum failed ({e}); rollback failed ({rollback}). Restore factory cooling before load.') from e
            raise ValueError(f'Automatic minimum failed ({e}); previous minimum restored.') from e
        return {'ok':True,'message':'Automatic minimum verified by driver. Check live duty and RPM; Zero RPM may override the floor.', 'pci':pci,'observation':fan_observation(dev)}
    # A curve commit can change shared firmware cooling settings. Preserve Zero RPM.
    zero_before=zero_state(read(dev/'gpu_od/fan_ctrl/fan_zero_rpm_enable'))
    zp=zero_path(dev)
    stage='preparing curve' 
    after=None
    try:
        for i,(t,d) in enumerate(points):
            stage=f'writing point {i+1} ({t}C, {d}%)'
            writer(path,f'{i} {t} {d}')
        stage='committing curve (c)'
        writer(path,'c')
        stage='verifying firmware readback'
        after=read(path)
        result=parse_curve(after)
        if not result or result['points']!=points: raise OSError('Driver curve readback did not match requested points. Returned: '+repr(after)[:800])
    except (OSError,ValueError) as e:
        try: writer(path,'r')
        except OSError as reset_error: raise ValueError(f'Curve failed while {stage} ({e}); factory reset also failed ({reset_error}). Stop GPU load and restore cooling using the driver or reboot.') from e
        raise ValueError(f'Curve failed while {stage} ({e}); firmware reset command sent. Verify cooling before loading the GPU.') from e
    if zero_before is not None:
        try:
            if zero_state(read(dev/'gpu_od/fan_ctrl/fan_zero_rpm_enable')) is not zero_before:
                if zp is None: raise OSError('Zero RPM is not writable')
                writer(zp,str(int(zero_before)))
                writer(zp,'c')
            if zero_state(read(dev/'gpu_od/fan_ctrl/fan_zero_rpm_enable')) is not zero_before: raise OSError('Zero RPM readback mismatch')
            after=read(path)
            verified=parse_curve(after)
            if not verified or verified['points']!=points: raise OSError('Restoring Zero RPM changed the fan curve')
        except (OSError,ValueError) as e:
            raise ValueError(f'Curve committed but both cooling settings could not be verified ({e}). Check live settings or restore factory cooling before GPU load.') from e
    message='Firmware curve committed and readback verified.'
    if zero_before is not None: message+=' Zero RPM preserved ('+('enabled' if zero_before else 'disabled')+').'
    else: message+=' Zero RPM state unavailable.'
    message+=' Physical fan response is not yet verified.'
    return {'ok':True,'message':message, 'pci':pci, 'requested_points':points,'before_curve':before,'after_curve':after,'observation':fan_observation(dev)}

def response_guard(dev,operation,points,result,conflicts,observe=fan_observation,sleep=time.sleep,reset=restore_factory,*,baseline=None,observed_at=None,cancelled=None):
    """Bounded check; stored values alone never establish physical response."""
    if operation not in ('apply','minimum_pwm') or not result.get('ok'): return result
    samples=[]
    previous=baseline; last_at=lease_clock() if observed_at is None else observed_at
    for i in range(21):
        if i and not (cancelled and cancelled()): sleep(2)
        stopping=bool(cancelled and cancelled())
        try: obs=None if stopping else observe(dev)
        except (ValueError,OSError): obs=None
        if running:=conflicts():
            result.update(ok=False,message='Competing cooling software appeared during the check. No additional writes made; restore factory cooling before load.',response_check={'status':'conflict','samples':samples,'conflicts':running}); return result
        if stopping:
            recovery=reset(dev)
            result.update(ok=False,message='GPU check cancelled. '+recovery['message'],
                          response_check={'status':'cancelled','samples':samples,'recovery':recovery})
            return result
        now=lease_clock()
        temp=obs.get('hotspot') if isinstance(obs,dict) else None
        hot=type(temp) in (int,float) and temp>=75
        if (not isinstance(obs,dict) or interrupted_sample(last_at,now)
                or (previous is not None and invalid_idle_reading(obs,previous,75) and not hot)):
            recovery=reset(dev)
            result.update(ok=False,message='Idle telemetry or monitoring continuity was lost. '+recovery['message'],
                          response_check={'status':'interrupted','samples':samples,'recovery':recovery})
            return result
        if not invalid_idle_reading(obs,limit=75): previous=obs
        last_at=now
        rpm,raw,maximum,zero=(obs.get(k) for k in ('fan_rpm','pwm_raw','pwm_max','zero_rpm_enabled'))
        duty=round(raw*100/maximum,1) if type(raw) is int and type(maximum) is int and maximum>0 and 0<=raw<=maximum else None
        expected=points if operation=='minimum_pwm' else None
        if operation=='apply' and type(temp) in (int,float):
            expected=curve_duty(points,temp)
        # Deliberately conservative: only flag a large sustained deficit, with Zero RPM disabled.
        bad=zero is False and expected is not None and expected>=25 and (rpm==0 or (duty is not None and duty<expected-10))
        samples.append({'seconds':i*2,'rpm':rpm,'duty':duty,'hotspot':temp,'zero':zero,'expected':expected,'mismatch':bad})
        if hot:
            recovery=reset(dev); result.update(ok=False,message='Cooling check reached the idle safety limit. '+recovery['message'],response_check={'status':'thermal_limit','samples':samples,'recovery':recovery}); return result
        # Allow initial spin-up, then catch late sustained deficits while recovery is authorized.
        if i>=3 and all(x['mismatch'] for x in samples[-3:]):
            recovery=reset(dev)
            result.update(ok=False,message='Stored fan setting did not produce a sustained reported response. '+recovery['message'],response_check={'status':'mismatch','samples':samples,'recovery':recovery})
            return result
    result['response_check']={'status':'inconclusive','samples':samples}
    result['message']+=' 40-second telemetry check completed without a sustained recovery trigger; physical fan response still requires confirmation.'
    return result

def apply_checked(pci,operation,points=None,conflicts=cooling_conflicts,allow_hold=False,*,cancelled=None):
    # The first post-commit poll must be compared to real pre-write evidence.
    # Recovery operations must remain available even if sensors are lost.
    if operation in _BOUNDED_CHECKS and cancelled and cancelled():
        raise ValueError('GPU check cancelled before writing.')
    baseline=None; observed_at=None
    if operation in ('apply','minimum_pwm','zero_rpm'):
        observed_at=lease_clock()
        baseline=fan_observation(amd_device(pci))
        if invalid_idle_reading(baseline,limit=75) or interrupted_sample(observed_at,lease_clock()):
            raise ValueError('Live fan speed, duty and fresh idle readings are required. No change made.')
    result=apply_firmware(pci,operation,points,conflicts=conflicts,allow_hold=allow_hold,cancelled=cancelled,observed_at=observed_at)
    return response_guard(Path('/sys/bus/pci/devices')/pci,operation,points,result,conflicts,baseline=baseline,observed_at=observed_at,cancelled=cancelled)

def lact_active(runner=subprocess.run):
    try:
        p=runner(['/usr/bin/systemctl','is-active','lactd.service'],capture_output=True,text=True,timeout=5)
        state=p.stdout.strip()
        if state in ('active','activating','reloading','deactivating','refreshing'):return True
        if state in ('inactive','failed') and p.returncode in (0,3):return False
    except (OSError,subprocess.SubprocessError):pass
    return None

def detected_conflicts(*,require_status=True):
    running=set(cooling_conflicts())
    service=lact_active()
    if service is True:running.add('lactd.service')
    if require_status and service is None and Path('/run/systemd/system').is_dir():
        raise ValueError('Cannot verify the LACT service state. Check competing cooling software before starting control.')
    return sorted(running)

def _observed_conflicts():
    # Keep testing for active processes and services during an existing
    # lease and recovery. A service query timeout alone must not veto reset.
    return detected_conflicts(require_status=False)

_RESTORE_OPERATIONS=frozenset(('reset','minimum_reset','factory_reset'))

def managed_apply(pci,operation,points=None,stop_lact=False,runner=subprocess.run,detect=None,apply=apply_checked,*,cancelled=None):
    # Never stop unrelated services or change boot enablement. Validate before takeover.
    path=operation_path(pci,operation)
    if path is None: raise ValueError('Zero RPM control unavailable.')
    info=parse_curve(read(path)) if operation in ('apply','reset') else None
    if operation in ('apply','reset') and not info: raise ValueError('No valid firmware curve range.')
    if operation=='apply': validate_curve(info,points)
    elif operation=='zero_rpm':
        if type(points) is not bool or not zero_path(path.parent.parent.parent): raise ValueError('Zero RPM control unavailable.')
    elif operation=='minimum_pwm': validate_minimum(path.parent.parent.parent,points)
    elif operation=='curve_hold': validate_supervised_curve(read(path),points)
    elif operation in ('static_test','static_hold'): static_points(read(path),points)
    elif operation not in ('reset','minimum_reset','factory_reset','static_test','static_hold','curve_hold'): raise ValueError('Unknown GPU cooling operation.')
    ongoing=_observed_conflicts if detect is None else detect
    if detect is None:
        detect=ongoing if operation in _RESTORE_OPERATIONS else detected_conflicts
    running=detect(); stopped=False
    if operation in _BOUNDED_CHECKS and cancelled and cancelled():
        raise ValueError('GPU check cancelled before taking control.')
    if running:
        if not stop_lact or operation not in ('apply','zero_rpm','minimum_pwm','minimum_reset','static_test','static_hold','curve_hold') or not set(running)<= {'lact','lactd','lact-daemon','lactd.service'} or 'lactd.service' not in running:
            raise ValueError('Stop competing cooling software first: '+', '.join(running))
        result=runner(['/usr/bin/systemctl','stop','lactd.service'],capture_output=True,text=True,timeout=25)
        if result.returncode: raise ValueError('Could not stop LACT: '+result.stderr.strip())
        stopped=True
    try:
        if remaining:=detect(): raise ValueError('Cooling software still running: '+', '.join(remaining))
        result=apply(pci,operation,points,conflicts=ongoing)
    except Exception as e:
        if stopped:
            try:
                restart=runner(['/usr/bin/systemctl','start','lactd.service'],capture_output=True,text=True,timeout=25)
                status='LACT restarted.' if restart.returncode==0 else 'LACT restart failed; restart manually.'
            except (OSError,subprocess.SubprocessError): status='LACT restart failed; restart manually.'
            raise ValueError(str(e)+' '+status) from e
        raise
    if stopped:
        result['message']+=' LACT stopped for this boot; startup setting unchanged. Restore factory cooling and verify fans before manually restarting LACT.'
        result['stopped_service']='lactd.service'
    return result

# Optional socket-activated, root-owned GPU-only service. No password storage.
PERMANENT_SOCKET=Path('/run/system-harbour-gpu.sock')
PERMANENT_HELPER=Path('/var/lib/system-harbour-gpu/gpu_cooling.py')
PERMANENT_UNIT=Path('/etc/systemd/system/system-harbour-gpu.socket')
PERMANENT_SERVICE_UNIT=Path('/etc/systemd/system/system-harbour-gpu@.service')
PERMANENT_SETUP_OPERATIONS={'permanent_install':'install','permanent_repair':'install','permanent_revoke':'revoke'}
PERMANENT_SETUP_BUSY=threading.Event()
PERMANENT_OPERATIONS=frozenset(('unlock_admin','static_status','static_stop','systemwide_start','systemwide_stop','apply','reset','zero_rpm','minimum_pwm','minimum_reset','factory_reset','static_test','static_hold','curve_hold'))

def permanent_state():
    # Never trust a user-writable or substituted privileged executable.
    try:
        if not any(p.exists() or p.is_symlink() for p in (PERMANENT_HELPER,PERMANENT_SOCKET,PERMANENT_UNIT,PERMANENT_SERVICE_UNIT)):
            return 'not_installed'
        for path in (PERMANENT_HELPER.parent, PERMANENT_HELPER):
            st=path.lstat()
            if st.st_uid!=0 or st.st_mode & 0o022 or stat.S_ISLNK(st.st_mode):
                return 'unavailable'
        if not PERMANENT_HELPER.is_file() or not PERMANENT_HELPER.parent.is_dir():
            return 'unavailable'
        if hashlib.sha256(PERMANENT_HELPER.read_bytes()).digest()!=hashlib.sha256(Path(__file__).read_bytes()).digest():
            return 'update_required'
        st=PERMANENT_SOCKET.lstat()
        if stat.S_ISSOCK(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o600:
            return 'ready'
    except OSError:
        pass
    return 'unavailable'

def peer_uid(connection):
    return struct.unpack('3i',connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize('3i')))[1]

class PermanentSession:
    """A process-like local connection compatible with the bounded helper lifecycle."""
    def __init__(self):
        self.socket=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        try:
            self.socket.settimeout(5)
            self.socket.connect(str(PERMANENT_SOCKET))
            if peer_uid(self.socket)!=0:
                raise ValueError('GPU authorisation socket is not owned by the system service.')
            self.socket.settimeout(180)
            self.stdin=self
            self.stdout=self.socket.makefile('rb',buffering=0)
        except BaseException:
            self.socket.close()
            raise
    def write(self,data): self.socket.sendall(data)
    def flush(self): pass
    def poll(self):
        try:
            if select.select([self.socket],[],[],0)[0] and not self.socket.recv(1,socket.MSG_PEEK):
                return 0
            return None
        except OSError: return 1
    def close(self):
        try: self.socket.shutdown(socket.SHUT_WR)
        except OSError: pass
    def wait(self,timeout=8):
        self.socket.settimeout(timeout)
        try:
            while self.socket.recv(4096): pass
        except socket.timeout as e: raise subprocess.TimeoutExpired('GPU authorisation session',timeout) from e
        except OSError: return 1
        finally:
            self.stdout.close(); self.socket.close()
        return 0

def permanent_available():
    state=permanent_state()
    if state=='not_installed': return False
    if state!='ready':
        raise ValueError('Permanent GPU authorisation '+state.replace('_',' ')+'. Review Settings → Authorisation; repair or revoke the system service.')
    return True

# Optional private, bounded administrator session. No sudoers or permission changes.
_SESSION=None
_SESSION_IDLE_SECONDS=0

def close_admin_session():
    global _SESSION, _SESSION_IDLE_SECONDS
    proc,_SESSION=_SESSION,None
    _SESSION_IDLE_SECONDS=0
    if proc is not None:
        try: proc.stdin.close()
        except OSError: pass
        # EOF causes the elevated helper to restore a held profile and exit.
        try: return proc.wait(timeout=8)==0
        except subprocess.TimeoutExpired: return False
    return True

atexit.register(close_admin_session)

def session_request(pkexec,code,payload,*,cancelled=None):
    global _SESSION, _SESSION_IDLE_SECONDS
    if _SESSION is None or _SESSION.poll() is not None:
        close_admin_session()
        if pkexec is None: return {'ok':False,'holding':False,'message':'Administrator session ended. Verify factory cooling.'}
        if permanent_available():
            _SESSION=PermanentSession()
        elif pkexec=='permanent': raise ValueError('Permanent GPU authorisation service disappeared; retry after checking service status.')
        else: _SESSION=subprocess.Popen([pkexec,'/usr/bin/python3','-I','-c',code,'--cooling-session'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    stopping=False
    try:
        if cancelled and cancelled(): raise ValueError('GPU check cancelled before writing.')
        _SESSION.stdin.write((payload+'\n').encode()); _SESSION.stdin.flush()
        deadline=lease_clock()+180
        while True:
            remaining=deadline-lease_clock()
            if remaining<=0: raise ValueError('Administrator session timed out. Verify cooling before retrying.')
            if cancelled and not stopping and cancelled():
                # Half-close only this request's input. The helper can still
                # report its recovery and cannot receive any further commands.
                _SESSION.stdin.close()
                stopping=True
            if select.select([_SESSION.stdout],[],[],min(remaining,.25) if cancelled else remaining)[0]: break
        line=_SESSION.stdout.readline(65536)
        if not line: raise ValueError('Administrator session ended or approval was cancelled. Retry to unlock.')
        reply=json.loads(line)
    except (OSError,ValueError) as e:
        close_admin_session(); raise ValueError(str(e)) from e
    if stopping:
        close_admin_session()
        if reply.get('holding'):
            return {'ok':False,'holding':False,'admin_session':False,
                    'message':'Administrator session stopped during handover. Verify factory cooling before use.'}
        reply.update(ok=False,admin_session=False)
        reply.setdefault('message',reply.get('error','Check cancelled. Verify factory cooling before use.'))
        return reply
    if not reply.get('ok') and 'message' not in reply: raise ValueError(reply.get('error','Cooling request failed.'))
    if reply.get('ok') and reply.get('idle_timeout_seconds') in (900,7200):
        _SESSION_IDLE_SECONDS=reply['idle_timeout_seconds']
    reply['admin_session']=True
    return reply

def lease_clock():
    # Include suspend time on Linux so a sleeping machine cannot retain an expired lease.
    return time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time,'CLOCK_BOOTTIME') else time.monotonic()

class StaticWatch:
    """Own a single GPU lease in the elevated helper, independent of the UI event loop."""
    def __init__(self, observe=fan_observation, detect=_observed_conflicts, reset=restore_factory, clock=lease_clock, resolve=amd_device):
        self.observe=observe; self.detect=detect; self.reset=reset; self.clock=clock; self.resolve=resolve
        self.pci=None; self.last={'holding':False,'ok':True,'message':'No supervised static cooling active.'}
    def start(self,pci,duty,no_zero=False,idle_stopped=False,baseline=None):
        self.pci=pci; self.duty=duty; self.sample_at=self.clock(); self.deadline=self.sample_at+60; self.bad=0
        self.expires=self.sample_at+7200  # Status heartbeats cannot extend the absolute limit.
        self.curve=duty if isinstance(duty,dict) else None
        self.no_zero=bool(no_zero and self.curve and not self.curve['zero'])
        self.zero_stopped=bool(idle_stopped and self.curve and self.curve['zero'])
        self.last={'ok':True,'holding':True,'pci':pci,'message':('Supervised curve active (idle only).' if self.curve else f'Supervised static {duty}% active (idle only).')}
        if baseline is not None: self.last['observation']=baseline
    def stop(self,reason):
        if self.pci is None: return self.last
        pci=self.pci; self.pci=None
        try:
            if self.detect():
                self.last={'ok':False,'holding':False,'pci':pci,'message':reason+' Competing controller detected; no reset written. Verify cooling.'}
            else:
                recovery=self.reset(self.resolve(pci))
                self.last={'ok':bool(recovery.get('ok')),'holding':False,'pci':pci,'message':reason+' '+recovery['message'],'recovery':recovery}
        except Exception as e:
            self.last={'ok':False,'holding':False,'pci':pci,'message':reason+' Recovery failed: '+str(e)[:500]+'. Reboot and verify factory cooling.'}
        return self.last
    def tick(self):
        if self.pci is None: return self.last
        try:
            now = self.clock()
            if now>=self.expires: return self.stop('Supervised cooling reached the two-hour limit.')
            if now>=self.deadline: return self.stop('Supervised cooling lease expired.')
            if interrupted_sample(self.sample_at, now): return self.stop('Suspend or monitoring interruption detected.')
            if self.detect(): return self.stop('Competing cooling controller appeared.')
            dev=self.resolve(self.pci)
            if self.curve and (parse_curve(read(dev/'gpu_od/fan_ctrl/fan_curve')) or {}).get('points')!=self.curve['points']:
                return self.stop('Supervised firmware curve changed or disappeared.')
            obs=self.observe(dev)
            raw,maximum,temp,rpm,zero=(obs.get(k) for k in ('pwm_raw','pwm_max','hotspot','fan_rpm','zero_rpm_enabled'))
            previous=self.sample_at
            self.sample_at=self.clock()
            if (self.sample_at >= min(self.deadline,self.expires) or self.sample_at<now
                    or interrupted_sample(previous,self.sample_at) or invalid_idle_reading(obs, self.last.get('observation'))
                    or zero is not (None if self.no_zero else self.curve['zero'] if self.curve else False)
                    or (self.no_zero and not zero_control_absent(dev))):
                return self.stop('Cooling safety limit or missing telemetry.')
            expected=curve_duty(self.curve['points'],temp) if self.curve else self.duty
            duty,good=supervised_match(obs,expected,None if self.no_zero else self.curve['zero'] if self.curve else False,not self.curve)
            self.zero_stopped=bool(self.curve and self.curve['zero'] and zero_rpm_idle_state(obs,self.zero_stopped))
            self.bad=0 if good or self.zero_stopped else self.bad+1
            if self.bad>=3: return self.stop('Supervised fan response lost.')
            self.last.update(observation=obs,actual_duty=duty,expected_duty=round(expected,1),response_state='zero_rpm_idle_unverified' if self.zero_stopped else 'matching' if good else 'checking')
            return self.last
        except Exception as e: return self.stop('Cooling watchdog error: '+str(e)[:300])
    def heartbeat(self):
        result=self.tick()
        if self.pci is not None: self.deadline=min(self.expires,self.sample_at+60)
        return result

# A transient, machine-wide service, not a boot service. No user-writable root script.
SYSTEM_UNIT='nzxt-gpu-cooling-session.service'
SYSTEM_DIR=Path('/run/nzxt-gpu-cooling-session')
SYSTEM_CTL='/usr/bin/systemctl'
SYSTEM_RUN='/usr/bin/systemd-run'

def systemwide_state(runner=subprocess.run):
    if not Path('/run/systemd/system').is_dir(): return 'unsupported'
    try:
        proc=runner([SYSTEM_CTL,'show',SYSTEM_UNIT,'--property=ActiveState','--value'],capture_output=True,text=True,timeout=5)
        state=proc.stdout.strip()
        if state in ('active','activating','deactivating','reloading','refreshing','inactive','failed'): return state
        return 'unknown'
    except (OSError,subprocess.SubprocessError): return 'unknown'

def systemwide_busy():
    return systemwide_state() not in ('unsupported','inactive','failed')

def _systemwide_detail():
    """Only use the regular status file written by the root-owned worker."""
    try:
        directory=SYSTEM_DIR.lstat()
        if not stat.S_ISDIR(directory.st_mode) or directory.st_uid!=0 or directory.st_mode & 0o022:
            return {}
        fd=os.open(SYSTEM_DIR/'status.json',os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_size>=65536 or st.st_mode & 0o022:
                return {}
            info=json.loads(f.read(65536))
        if not isinstance(info,dict): return {}
        validate_pci(info.get('pci'))
        return info
    except (OSError,ValueError,RecursionError):
        return {}

def systemwide_status():
    state=systemwide_state(); info=_systemwide_detail()
    active=state in ('active','activating','deactivating','reloading','refreshing')
    fresh=active and type(info.get('updated')) in (int,float) and 0<=lease_clock()-info['updated']<12
    return {'ok':state not in ('unknown','failed'), 'systemwide':active,'state':state,
            'holding':bool(state=='active' and fresh and info.get('holding') is True and info.get('ok') is True),
            'detail':info if fresh or not active else {},
            'message':('Background GPU cooling: '+str(info.get('message','Starting / checking…')) if fresh else
                'Background GPU service running; awaiting fresh telemetry.' if active else
                'Background GPU cooling unavailable on this system.' if state=='unsupported' else
                'Background GPU service state unknown; verify factory cooling.' if state=='unknown' else
                'Background GPU service not active. Verify factory cooling after a stop or failure.')}

def systemwide_write(info):
    # systemd creates this directory as root, with no user write access.
    target=SYSTEM_DIR/'status.json'; temp=SYSTEM_DIR/'status.tmp'
    temp.write_text(json.dumps(dict(info,updated=lease_clock())))
    os.chmod(temp,0o644); os.replace(temp,target)

def systemwide_command(code,payload):
    import base64,zlib
    packed=base64.b64encode(zlib.compress(code.encode())).decode()
    launch="import base64,zlib;exec(compile(zlib.decompress(base64.b64decode('"+packed+"')),'<nzxt-system-service>','exec'))"
    return [SYSTEM_RUN,'--unit='+SYSTEM_UNIT,'--collect','--property=Type=exec','--property=RuntimeDirectory=nzxt-gpu-cooling-session','--property=RuntimeDirectoryMode=0755','--property=RuntimeDirectoryPreserve=yes','--property=RuntimeMaxSec=2h','--property=TimeoutStopSec=90s','--property=Restart=no','/usr/bin/python3','-I','-c',launch,'--systemwide-worker',json.dumps(payload,separators=(',',':'))]

def systemwide_start(data,runner=subprocess.run):
    if systemwide_state() not in ('inactive','failed'): raise ValueError('Stop the existing background GPU service or resolve its status first.')
    pci=data['pci']; spec=data['points']; path=curve_path(pci)
    if path is None: raise ValueError('No editable firmware fan curve.')
    validate_supervised_curve(read(path),spec)
    if spec['zero'] is not False: raise ValueError('Background GPU testing requires Zero RPM disabled.')
    # The already-authorised helper was launched with an isolated copy of this exact code.
    args=sys.orig_argv
    code=Path(__file__).read_text() if '--permanent-session' in sys.argv else args[args.index('-c')+1]
    payload={'pci':pci,'points':spec,'stop_lact':data.get('stop_lact') is True}
    proc=runner(systemwide_command(code,payload),capture_output=True,text=True,timeout=25)
    if proc.returncode: raise ValueError('System service could not start: '+proc.stderr.strip()[:500])
    return {'ok':True,'holding':False,'systemwide':True,'message':'Background GPU service launched; verifying fan response for 40 seconds. Idle testing only.'}

def systemwide_stop(runner=subprocess.run):
    requested=systemwide_state() not in ('inactive','failed')
    # Never block an emergency stop on missing status. Require the worker
    # to report recovery for the same GPU before crediting the command.
    before=_systemwide_detail().get('pci') if requested else None
    started=lease_clock()
    if requested:
        proc=runner([SYSTEM_CTL,'stop',SYSTEM_UNIT],capture_output=True,text=True,timeout=100)
        if proc.returncode: raise ValueError('Background GPU stop failed: '+proc.stderr.strip()[:500])
    result=systemwide_status()
    detail=result.get('detail')
    # systemd retains the status file. A previous session's reset cannot
    # establish that this stop completed, even if the service is inactive.
    detail=detail if isinstance(detail,dict) else {}
    updated=detail.get('updated')
    recovery=detail.get('recovery')
    if recovery is None:
        report=detail.get('result')
        check=report.get('response_check') if isinstance(report,dict) else None
        recovery=check.get('recovery') if isinstance(check,dict) else None
    accepted=(requested and before is not None and detail.get('pci')==before
              and result.get('state')=='inactive' and result.get('systemwide') is False
              and detail.get('holding') is False and type(updated) in (int,float)
              and started<=updated and 0<=lease_clock()-updated<12
              and isinstance(recovery,dict) and recovery.get('ok') is True)
    result['ok']=accepted
    result['message']+=' '+('Factory reset commands accepted; verify physical cooling.' if accepted else 'Factory recovery not confirmed; restore factory cooling and verify before use.')
    return result

def systemwide_worker(data):
    import signal
    stopping=False
    def terminate(signum,frame):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,terminate); signal.signal(signal.SIGHUP,terminate)
    watch=StaticWatch(); result=None
    try:
        systemwide_write({'holding':False,'message':'Verifying temperature-dependent curve (40 seconds).','pci':data['pci']})
        spec=data['points']; pci=data['pci']
        if stopping: return
        if spec.get('zero') is not False: raise ValueError('Zero RPM must be disabled for background GPU testing.')
        result=managed_apply(pci,'curve_hold',spec,data.get('stop_lact') is True,
            apply=lambda pci,op,points,conflicts:apply_checked(pci,op,points,conflicts,allow_hold=True,cancelled=lambda:stopping),
            cancelled=lambda:stopping)
        if not result.get('ok') or not result.get('holding'):
            systemwide_write({'holding':False,'pci':pci,'message':result.get('message','Curve verification failed.'),'result':result}); return
        watch.start(pci,spec,no_zero=result.get('zero_control_absent',False),baseline=result.get('observation'))
        previous=lease_clock()
        while watch.pci is not None and not stopping:
            now=lease_clock()
            if interrupted_sample(previous,now):
                watch.stop('Suspend or monitoring interruption detected.'); break
            previous=now
            state=watch.heartbeat()
            systemwide_write(dict(state,profile=spec))
            if not state.get('holding'): break
            time.sleep(2)
    except Exception as e:
        systemwide_write({'holding':False,'pci':data.get('pci'),'message':'Background GPU cooling error: '+str(e)[:500]})
    finally:
        if watch.pci is not None:
            watch.stop('Background GPU cooling stopped.')
        if 'pci' in watch.last: systemwide_write(watch.last)

def serve_admin_session(connection=None):
    # Private inherited pipes only. Watchdog runs even if the GUI stops responding.
    import signal
    def terminate(signum,frame): raise SystemExit(0)
    signal.signal(signal.SIGTERM,terminate); signal.signal(signal.SIGHUP,terminate)
    watch=StaticWatch(); last_activity=lease_clock(); idle_timeout=900; pending=b''
    def disconnected():
        # The protocol allows one outstanding request. An input EOF, queued
        # bytes or a lost peer during verification must end the check.
        channel=sys.stdin if connection is None else connection
        try: return bool(pending or select.select([channel],[],[],0)[0])
        except (OSError,ValueError): return True
    try:
        while True:
            if watch.pci is not None: watch.tick()
            if lease_clock()-last_activity>=idle_timeout: return
            if connection is None:
                if not select.select([sys.stdin],[],[],2)[0]: continue
                line=sys.stdin.readline(8192)
                if not line or not line.endswith('\n'): return
            else:
                # Partial/oversize requests cannot block watchdog checks indefinitely.
                if b'\n' not in pending:
                    if not select.select([connection],[],[],2)[0]: continue
                    data_chunk=connection.recv(8192)
                    if not data_chunk: return
                    pending+=data_chunk
                if len(pending)>8192: return
                if b'\n' not in pending: continue
                line,pending=pending.split(b'\n',1)
            last_activity=lease_clock()
            try:
                data=json.loads(line); operation=data['operation']
                if connection is not None:
                    if not isinstance(operation,str) or operation not in PERMANENT_OPERATIONS:
                        raise ValueError('GPU service operation not permitted.')
                    if not set(data)<= {'operation','pci','points','stop_lact'}:
                        raise ValueError('Unexpected GPU service fields.')
                    if operation in ('curve_hold','systemwide_start'):
                        spec=data.get('points')
                        if not isinstance(spec,dict) or set(spec)!={'points','zero'}:
                            raise ValueError('Unexpected GPU curve fields.')
                if operation=='unlock_admin':
                    # Explicit user request only; no hardware writes or watchdog heartbeat.
                    idle_timeout=7200
                    result={'ok':True,'message':'GPU administrator approval unlocked for up to two hours of inactivity or app exit.'}
                elif operation=='systemwide_start':
                    validate_pci(data.get('pci'))
                    if watch.pci is not None:
                        previous=watch.stop('Previous supervised cooling stopped.')
                        if not previous['ok']: raise ValueError(previous['message'])
                    result=systemwide_start(data)
                elif operation=='systemwide_stop': result=systemwide_stop()
                elif operation=='static_status': result=watch.heartbeat()
                elif operation=='static_stop': result=watch.stop('Supervised cooling stopped.')
                else:
                    # A malformed request must not interrupt a legitimate watch.
                    validate_pci(data.get('pci'))
                    if systemwide_busy(): raise ValueError('Stop background GPU cooling before changing GPU settings.')
                    if watch.pci is not None:
                        previous=watch.stop('Previous supervised cooling stopped.')
                        if not previous['ok']: raise ValueError(previous['message'])
                    cancel=disconnected if operation in _BOUNDED_CHECKS else None
                    result=managed_apply(data['pci'],operation,data.get('points'),data.get('stop_lact') is True,
                        apply=lambda pci,op,points,conflicts:apply_checked(pci,op,points,conflicts,allow_hold=True,cancelled=cancel),
                        cancelled=cancel)
                    if operation in ('static_hold','curve_hold') and result.get('holding') and result.get('ok'):
                        watch.start(data['pci'],data['points'],baseline=result.get('observation'),no_zero=result.get('zero_control_absent',False),idle_stopped=bool((result.get('response_check',{}).get('samples') or [{}])[-1].get('zero_idle')))
            except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
                result={'ok':False,'error':str(e)[:1500]}
            result['idle_timeout_seconds']=idle_timeout
            if connection is None: print(json.dumps(result),flush=True)
            else: connection.sendall((json.dumps(result)+'\n').encode())
    finally:
        watch.stop('Administrator session ended.')

def request_permanent_setup(data,demo=False,runner=None):
    """Local app only: one explicitly authenticated install/repair/revoke.
    No command, source path, UID or script is supplied by the HTTP client.
    """
    operation=data.get('operation')
    if demo: raise ValueError('Permanent GPU authorisation cannot be changed in demo mode.')
    if not isinstance(operation,str) or operation not in PERMANENT_SETUP_OPERATIONS:
        raise ValueError('Unknown permanent GPU authorisation operation.')
    if data.get('confirmed') is not True or data.get('factory_verified') is not True:
        raise ValueError('Stop cooling tests and explicitly confirm factory GPU cooling first.')
    if set(data)!={'operation','confirmed','factory_verified'}:
        raise ValueError('Unexpected permanent authorisation request fields.')
    if not Path('/usr/bin/pkexec').is_file() or not Path('/usr/bin/bash').is_file():
        raise ValueError('Graphical administrator approval unavailable. Use the manual recovery instructions.')
    if not CURVE_LOCK.acquire(blocking=False):
        raise ValueError('A GPU operation is still running. Wait for it to finish.')
    PERMANENT_SETUP_BUSY.set()
    try:
        if systemwide_state() not in ('inactive','failed'):
            raise ValueError('Stop background GPU cooling and verify factory cooling first.')
        if _SESSION is not None and _SESSION.poll() is None:
            status=session_request(None,None,json.dumps({'operation':'static_status'}))
            if status.get('holding') or not status.get('ok'):
                raise ValueError('Stop supervised GPU cooling and verify factory cooling first.')
        if not close_admin_session():
            raise ValueError('Administrator session did not close cleanly. Verify cooling and restart the app before retrying.')
        # Snapshot trusted bundled source before the graphical approval. No
        # user-provided command, password, path, environment or root-side home read.
        installer=Path(__file__).with_name('permanent-gpu-auth.sh')
        if installer.is_symlink() or not installer.is_file():
            raise ValueError('Bundled authorisation installer missing. Reinstall System Harbour.')
        script=installer.read_text()
        action=PERMANENT_SETUP_OPERATIONS[operation]
        helper=Path(__file__).read_text() if action=='install' else ''
        launch=['/usr/bin/pkexec','--disable-internal-agent','/usr/bin/bash','-c',script,'system-harbour-gpu-setup',action,'--gui-confirmed']
        try:
            result=(runner or subprocess.run)(launch,input=helper,capture_output=True,text=True,timeout=240,check=False)
        except subprocess.TimeoutExpired as e:
            raise ValueError('Administrator setup timed out. Check the service status before retrying.') from e
        if result.returncode==126:
            raise ValueError('Administrator approval cancelled. Check service status; no automatic retry.')
        if result.returncode==127 and not result.stdout.strip():
            raise ValueError('Graphical approval unavailable or denied. Use manual recovery if needed.')
        if result.returncode:
            detail=(result.stderr.strip() or result.stdout.strip() or 'Unknown installer error.')[-1200:]
            raise ValueError('GPU authorisation setup failed: '+detail+' Check service status before retrying.')
        state=permanent_state()
        expected='not_installed' if action=='revoke' else 'ready'
        if state!=expected:
            raise ValueError('Setup returned without error but service status is '+state.replace('_',' ')+'. Check the service before retrying.')
        return {'ok':True,'permanent_state':state,'message':('Permanent GPU authorisation revoked. Normal prompts restored.' if action=='revoke' else 'Permanent GPU authorisation installed and available for this account.')}
    finally:
        PERMANENT_SETUP_BUSY.clear()
        CURVE_LOCK.release()

def request_fan_control(data,demo=False):
    if demo: raise ValueError('GPU writes are disabled in demo mode.')
    if data.get('confirmed') is not True: raise ValueError('Confirm GPU cooling change first.')
    operation=data.get('operation')
    if operation!='cancel_check' and 'check_id' not in data:
        return _request_fan_control(data,demo)
    pci,request=data.get('pci'),data.get('check_id')
    validate_pci(pci)
    if not isinstance(request,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,64}',request):
        raise ValueError('Invalid GPU check identifier.')
    key=pci,request
    with _CHECK_LOCK:
        if operation=='cancel_check':
            event=_ACTIVE_CHECKS.get(key)
            if event is None: return {'ok':False,'message':'No matching check in progress. Verify cooling.'}
            event.set()
            return {'ok':True,'message':'Stop requested. Await the recovery report and verify cooling.'}
        if not isinstance(operation,str) or operation not in _BOUNDED_CHECKS or _ACTIVE_CHECKS:
            raise ValueError('Cannot start this GPU check.')
        event=_ACTIVE_CHECKS[key]=threading.Event()
    try:
        return _request_fan_control(data,demo,cancelled=event.is_set)
    finally:
        with _CHECK_LOCK: _ACTIVE_CHECKS.pop(key,None)


def _request_fan_control(data,demo,cancelled=None):
    operation=data.get('operation')
    if isinstance(operation,str) and operation in PERMANENT_SETUP_OPERATIONS:
        return request_permanent_setup(data,demo)
    if PERMANENT_SETUP_BUSY.is_set() and operation not in ('admin_status','systemwide_status'):
        raise ValueError('Permanent GPU authorisation setup is in progress.')
    if data.get('operation')=='lock_admin':
        with CURVE_LOCK: close_admin_session()
        return {'ok':True,'message':'Administrator session locked.'}
    if data.get('operation')=='admin_status':
        # Do not send a message to the helper: checking status must not extend its lifetime.
        proc=_SESSION
        active=proc is not None and proc.poll() is None and _SESSION_IDLE_SECONDS>0
        return {'ok':True,'admin_session':active,'idle_timeout_seconds':_SESSION_IDLE_SECONDS if active else 0,'permanent_state':permanent_state(),'permanent_setup_busy':PERMANENT_SETUP_BUSY.is_set(),'graphical_setup_available':Path('/usr/bin/pkexec').is_file() and Path('/usr/bin/bash').is_file()}
    if data.get('operation')=='unlock_admin':
        if data.get('remember_admin') is not True: raise ValueError('Enable remembered administrator approval first.')
        with CURVE_LOCK:
            pkexec='permanent' if permanent_available() else shutil.which('pkexec')
            if not pkexec or not Path('/usr/bin/python3').is_file(): raise ValueError('Administrator authorization unavailable.')
            return session_request(pkexec,Path(__file__).read_text(),json.dumps({'operation':'unlock_admin'}))
    pci=data.get('pci'); operation=data.get('operation'); points=data.get('points')
    if operation=='systemwide_status': return systemwide_status()
    if operation in ('systemwide_start','systemwide_stop'):
        with CURVE_LOCK:
            if operation=='systemwide_start':
                if data.get('remember_admin') is not True: raise ValueError('Enable remembered administrator approval.')
                if systemwide_busy(): raise ValueError('Stop background GPU cooling before starting another profile.')
                validate_supervised_curve(read(curve_path(pci)),points)
                if points['zero'] is not False: raise ValueError('Disable Zero RPM for background GPU testing.')
            pkexec='permanent' if permanent_available() else shutil.which('pkexec')
            if not pkexec: raise ValueError('Administrator approval unavailable.')
            return session_request(pkexec,Path(__file__).read_text(),json.dumps({'pci':pci,'operation':operation,'points':points,'stop_lact':data.get('stop_lact') is True}))
    if operation not in ('static_status','static_stop') and systemwide_busy(): raise ValueError('Stop background GPU cooling before changing GPU settings.')
    if operation in ('static_status','static_stop'):
        with CURVE_LOCK:
            if _SESSION is None or _SESSION.poll() is not None: return {'ok':False,'holding':False,'message':'No active administrator session. Verify factory cooling.'}
            return session_request(None,None,json.dumps({'operation':operation}))
    if operation in ('static_hold','curve_hold') and data.get('remember_admin') is not True: raise ValueError('Enable remembered administrator approval for supervised cooling.')
    if operation not in ('apply','reset','zero_rpm','minimum_pwm','minimum_reset','factory_reset','static_test','static_hold','curve_hold'): raise ValueError('Unknown GPU cooling operation.')
    with CURVE_LOCK:
        path=operation_path(pci,operation)
        if path is None: raise ValueError('Zero RPM control unavailable.')
        info=parse_curve(read(path)) if operation in ('apply','reset') else None
        if operation in ('apply','reset') and not info: raise ValueError('No valid firmware curve range.')
        if operation=='apply': validate_curve(info,points)
        if operation=='curve_hold': validate_supervised_curve(read(path),points)
        if operation in ('static_test','static_hold'): static_points(read(path),points)
        if operation=='zero_rpm':
            zp=zero_path(path.parent.parent.parent)
            if type(points) is not bool or zp is None: raise ValueError('Zero RPM control unavailable.')
        elif operation=='minimum_pwm':
            validate_minimum(path.parent.parent.parent,points); zp=path
        else: zp=path
        stop_lact=data.get('stop_lact') is True
        # Recovery may need access to other fan attributes, so authorize the whole bounded operation.
        recovery_paths=factory_paths(path.parent.parent.parent) if operation in ('apply','minimum_pwm','factory_reset','static_test','static_hold','curve_hold') else [zp]
        if cancelled and cancelled(): raise ValueError('GPU check cancelled before writing.')
        if operation not in ('static_hold','curve_hold') and _SESSION is None and not stop_lact and os.access(zp,os.W_OK) and all(os.access(p,os.W_OK) for p in recovery_paths):
            if operation not in _RESTORE_OPERATIONS and (running:=detected_conflicts()):
                raise ValueError('Stop competing cooling software first: '+', '.join(running))
            return apply_checked(pci,operation,points,conflicts=_observed_conflicts,cancelled=cancelled)
        pkexec='permanent' if permanent_available() else shutil.which('pkexec')
        if not pkexec or not Path('/usr/bin/python3').is_file(): raise ValueError('Administrator authorization unavailable (pkexec required). No permissions changed.')
        # One explicit authentication, isolated Python, no shell or user site imports.
        # The elevated code revalidates the target, limits and conflicts independently.
        code=Path(__file__).read_text()
        payload=json.dumps({'pci':pci,'operation':operation,'points':points,'stop_lact':stop_lact})
        if cancelled:
            temporary=data.get('remember_admin') is not True and (_SESSION is None or _SESSION.poll() is not None or pkexec=='permanent')
            try:
                result=session_request(pkexec,code,payload,cancelled=cancelled)
                if temporary: result['admin_session']=False
                return result
            finally:
                if temporary: close_admin_session()
        if data.get('remember_admin') is True or _SESSION is not None or pkexec=='permanent':
            try: return session_request(pkexec,code,payload)
            finally:
                if pkexec=='permanent' and data.get('remember_admin') is not True: close_admin_session()
        close_admin_session()
        try: p=subprocess.run([pkexec,'/usr/bin/python3','-I','-c',code,payload],capture_output=True,text=True,timeout=180,check=False)
        except subprocess.TimeoutExpired: raise ValueError('Authorization or GPU operation timed out. Verify the GPU curve before applying again.')
        if p.returncode: raise ValueError((p.stdout or p.stderr or 'Administrator authorization cancelled or driver rejected the change.').strip()[:1500])
        try: return json.loads(p.stdout)
        except ValueError: raise ValueError('Unexpected authorization response; verify the GPU curve.')

PROFILE_LOCK=threading.Lock()

def cooling_profile(config,data,demo=False,root=Path('/sys/bus/pci/devices')):
    """Save/load one validated, manual-only preference per detected AMD GPU."""
    import hashlib
    import tempfile
    if demo: raise ValueError('GPU profiles unavailable in demo mode.')
    pci=data.get('pci'); dev=amd_device(pci,root); path=curve_path(pci,root)
    identity=[pci]+[read(dev/name) for name in ('vendor','device','subsystem_vendor','subsystem_device')]
    if any(not part for part in identity): raise ValueError('GPU identity incomplete; cannot safely associate a profile.')
    key=hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    directory=Path(config)/'gpu-profiles'; target=directory/(key+'.json')
    def validate(value):
        if not isinstance(value,dict): raise ValueError('Invalid GPU profile.')
        mode=value.get('mode'); points=value.get('points')
        if mode=='static': static_points(read(path),points)
        elif mode=='custom': validate_curve(parse_curve(read(path)),points)
        else: raise ValueError('Select static or custom cooling to save a profile.')
        profile={'mode':mode,'points':points}
        if mode=='custom' and 'zero' in value:
            if type(value['zero']) is not bool: raise ValueError('Invalid Zero RPM preference.')
            profile['zero']=value['zero']
        return profile
    with PROFILE_LOCK:
        if data.get('operation')=='load':
            if not target.is_file(): return {'ok':False,'message':'No saved cooling profile for this GPU.'}
            saved=json.loads(target.read_text())
            if saved.get('identity')!=identity: raise ValueError('GPU identity changed; profile not loaded.')
            return {'ok':True,'profile':validate(saved.get('profile')),'message':'Profile loaded for editing only. Nothing applied.'}
        if data.get('operation')!='save': raise ValueError('Unknown GPU profile operation.')
        profile=validate(data.get('profile')); directory.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=directory,delete=False) as f:
            temp=Path(f.name); json.dump({'identity':identity,'profile':profile},f)
        try: os.replace(temp,target)
        finally: temp.unlink(missing_ok=True)
        return {'ok':True,'message':'GPU profile saved. It will never apply automatically at startup.'}

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--permanent-session':
        # The fixed UID comes from the root-owned systemd unit, never the client.
        conn=socket.socket(fileno=os.dup(0))
        try:
            if os.geteuid()!=0 or peer_uid(conn)!=int(sys.argv[2]) or int(sys.argv[2])<=0:
                sys.exit(1)
            conn.settimeout(4)
            serve_admin_session(conn)
        finally: conn.close()
        sys.exit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--systemwide-worker':
        systemwide_worker(json.loads(sys.argv[2])); sys.exit(0)
    if sys.argv[1:]==['--cooling-session']:
        serve_admin_session(); sys.exit(0)
    try:
        data=json.loads(sys.argv[1]);
        if systemwide_busy(): raise ValueError('Stop background GPU cooling before changing GPU settings.')
        print(json.dumps(managed_apply(data['pci'],data['operation'],data.get('points'),data.get('stop_lact') is True)))
    except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
        print(str(e)); sys.exit(1)
