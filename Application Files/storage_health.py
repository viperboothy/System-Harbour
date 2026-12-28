"""Bounded, read-only storage observations. No self-tests or writes. Silent startup snapshot; explicit per-drive OS authorisation for elevated checks."""
import json
import os
import re
import shutil
import stat
import subprocess
import threading
import time
from pathlib import Path

_SCAN_LOCK = threading.Lock()
_DEVICE = re.compile(r'(?:nvme\d+n\d+|sd[a-z]+|hd[a-z]+|mmcblk\d+|vd[a-z]+|xvd[a-z]+)\Z')
MAX_DRIVES = 16


def read(path):
    try:
        return path.read_text(errors='replace').strip()
    except OSError:
        return ''


def number(value, minimum=0, maximum=None):
    return value if type(value) is int and value >= minimum and (maximum is None or value <= maximum) else None


def mapping(value):
    return value if isinstance(value, dict) else {}


def discover(root=Path('/sys/block')):
    rows = []
    for p in sorted(root.glob('*')):
        if not _DEVICE.fullmatch(p.name) or (p/'partition').exists():
            continue
        size = read(p/'size')
        model = read(p/'device/model') or read(p/'device/name')
        nvme = p.name.startswith('nvme')
        kind = 'NVMe' if nvme else 'Memory card' if p.name.startswith('mmc') else 'Virtual disk' if p.name.startswith(('vd','xvd')) else 'SATA/SCSI/USB'
        row = {'device':p.name, 'model':model[:120] or 'Model unavailable', 'kind':kind,
               'bytes':int(size)*512 if size.isdigit() else None, 'state':'unknown',
               'detail':'SMART not checked', 'metrics':{}, 'warnings':[]}
        if nvme:
            # NVMe hwmon composite temperature can be readable without admin.
            for h in sorted((p/'device/hwmon').glob('hwmon*')):
                if read(h/'name') != 'nvme':
                    continue
                label = read(h/'temp1_label').lower()
                raw = read(h/'temp1_input')
                if label in ('','composite') and raw.lstrip('-').isdigit() and -40000 <= int(raw) <= 150000:
                    row['metrics']['temperature_c'] = int(raw)/1000
                    row['temperature_source'] = 'Linux hwmon (composite)'
                    break
        rows.append(row)
    return rows


def decode_smart(data, code):
    """Preserve explicit failure signals even if a command was partially unsuccessful."""
    data = mapping(data)
    metrics, warnings = {}, []
    nv = mapping(data.get('nvme_smart_health_information_log'))
    status = mapping(data.get('smart_status')).get('passed')
    for key, source in [('temperature_c',mapping(data.get('temperature')).get('current')),
                        ('temperature_c',nv.get('temperature')),
                        ('power_on_hours',mapping(data.get('power_on_time')).get('hours')),
                        ('power_on_hours',nv.get('power_on_hours')),
                        ('percentage_used',nv.get('percentage_used')),
                        ('available_spare_percent',nv.get('available_spare')),
                        ('spare_threshold_percent',nv.get('available_spare_threshold')),
                        ('media_errors',nv.get('media_errors')),
                        ('unsafe_shutdowns',nv.get('unsafe_shutdowns')),
                        ('critical_warning',nv.get('critical_warning'))]:
        val = number(source, -40 if key=='temperature_c' else 0,
                     150 if key=='temperature_c' else 255 if key=='critical_warning' else 100 if key in ('available_spare_percent','spare_threshold_percent') else None)
        if val is not None:
            metrics[key] = val
    if status is False or (0 <= code <= 255 and code & 8):
        warnings.append('Drive reported SMART health failure; back up important data and investigate.')
    if metrics.get('critical_warning',0):
        warnings.append('NVMe critical warning flags are set (0x%02x).' % metrics['critical_warning'])
    if metrics.get('percentage_used',0) >= 100:
        warnings.append('NVMe estimated endurance has reached or exceeded 100% used.')
    if ('available_spare_percent' in metrics and 'spare_threshold_percent' in metrics and
            metrics['available_spare_percent'] < metrics['spare_threshold_percent']):
        warnings.append('Available spare is below the drive-reported threshold.')
    if metrics.get('media_errors',0):
        warnings.append('NVMe media/data integrity errors recorded (lifetime count).')
    attrs = mapping(data.get('ata_smart_attributes')).get('table',[])
    for attr in attrs if isinstance(attrs,list) else []:
        attr = mapping(attr)
        # ATA raw values are vendor-specific; recognise only matching conventional names.
        key = { (5,'Reallocated_Sector_Ct'):'reallocated_sectors',
                (197,'Current_Pending_Sector'):'pending_sectors',
                (198,'Offline_Uncorrectable'):'uncorrectable_sectors' }.get((attr.get('id') if type(attr.get('id')) is int else None, str(attr.get('name',''))))
        if key:
            value = number(mapping(attr.get('raw')).get('value'))
            if value is not None:
                metrics[key] = value
                if value:
                    warnings.append(key.replace('_',' ').capitalize()+': '+str(value)+' (drive-reported raw value).')
    if 0 <= code <= 255 and code & 16:
        warnings.append('A SMART attribute is at or below its threshold.')
    if 0 <= code <= 255 and code & 32:
        warnings.append('A SMART attribute has crossed a threshold in the past.')
    incomplete = code < 0 or code > 255 or bool(code & 7)
    if warnings:
        state, detail = 'attention', 'Drive-reported warning(s); review and back up important data.'
    elif status is True and not incomplete:
        state, detail = 'observed', 'SMART overall status passed; not a guarantee against failure.'
    else:
        state, detail = 'unknown', 'SMART health verdict unavailable or incomplete.'
    return {'state':state,'detail':detail,'metrics':metrics,'warnings':warnings}


def trusted_system_tool(name):
    # Privileged execution never uses a user PATH or a user-writable executable.
    for directory in ('/usr/bin', '/usr/sbin'):
        path = Path(directory)/name
        try:
            resolved = path.resolve(strict=True)
            if resolved.parent not in (Path('/usr/bin'), Path('/usr/sbin')):
                continue
            if all(p.stat().st_uid == 0 and not p.stat().st_mode & 0o022 for p in (resolved, *resolved.parents)) and resolved.is_file() and os.access(resolved, os.X_OK):
                return str(resolved)
        except OSError:
            pass
    return None


def check_drive(row, tool, root=Path('/sys/block'), devroot=Path('/dev'), runner=subprocess.run, elevated=False):
    result = {**row,'metrics':dict(row['metrics'])}
    name = row['device']
    if not _DEVICE.fullmatch(name) or row['kind'] in ('Memory card','Virtual disk'):
        result['detail']='SMART not supported by this integration for this device type.'
        return result
    if not tool:
        result['detail']='smartctl not installed; SMART not verified.'
        return result
    path = devroot/name
    try:
        s=path.stat()
        # Only real block nodes matching kernel inventory; do not follow user-provided paths.
        if not stat.S_ISBLK(s.st_mode) or path.is_symlink() or read(root/name/'dev') != f'{os.major(s.st_rdev)}:{os.minor(s.st_rdev)}':
            raise OSError('Device identity unavailable')
    except OSError:
        result['detail']='Device unavailable or changed since discovery.'
        return result
    if elevated:
        tool=trusted_system_tool('smartctl'); pkexec=trusted_system_tool('pkexec')
        if not tool or not pkexec:
            result['detail']='Trusted system smartctl or polkit unavailable; SMART not verified.'
            result['access_denied']=True
            return result
    args=[tool,'-j','-H','-A']
    if row['kind'] != 'NVMe':
        # Avoid waking a standby ATA/SCSI disk when the driver supports this option.
        args += ['-n','standby,3']
    try:
        p=runner(([pkexec] if elevated else [])+args+[str(path)],capture_output=True,text=True,timeout=90 if elevated else 5,stdin=subprocess.DEVNULL)
        data=json.loads(p.stdout)
    except (OSError,subprocess.TimeoutExpired,ValueError):
        result['detail']='Administrator check cancelled, failed or timed out; SMART not verified.' if elevated else 'SMART read unavailable (access, driver, timeout or invalid response).'
        if elevated: result['access_denied']=True
        return result
    data=mapping(data)
    messages=mapping(data.get('smartctl')).get('messages',[])
    msg=' '.join(str(mapping(x).get('string','')) for x in messages if isinstance(x,dict)) if isinstance(messages,list) else ''
    msg=msg.lower()
    if p.returncode==3 and ('standby' in msg or 'sleep' in msg):
        result['detail']='Drive in standby/sleep; SMART check skipped.'
        return result
    parsed=decode_smart(data,p.returncode)
    result.update({k:v for k,v in parsed.items() if k!='metrics'})
    result['metrics'].update(parsed['metrics'])
    if 'temperature_c' in parsed['metrics']:
        result['temperature_source']='SMART'
    if result['state']=='unknown' and ('permission denied' in msg or 'operation not permitted' in msg):
        result['detail']='SMART access denied; requires OS-granted device access.'
        result['access_denied']=True
    return result


_UDISKS = 'org.freedesktop.UDisks2'


def bus_read(tool, args, runner=subprocess.run):
    """Read system D-Bus without permitting interactive authorization."""
    if not tool:
        return None
    try:
        result=runner([tool,'--system','--json=short','--allow-interactive-authorization=no','--timeout=3s','call',_UDISKS,*args],capture_output=True,text=True,timeout=5,stdin=subprocess.DEVNULL)
        if result.returncode or len(result.stdout)>4*1024*1024:
            return None
        data=json.loads(result.stdout).get('data')
        return data[0] if isinstance(data,list) and len(data)==1 and isinstance(data[0],dict) else data if isinstance(data,dict) else None
    except (OSError,ValueError,AttributeError,subprocess.TimeoutExpired):
        return None


def prop(props,key):
    return mapping(props.get(key)).get('data')


def cached_smart(row, objects, now):
    """Match exact kernel block device to its UDisks drive; never infer by model."""
    obj=objects.get('/org/freedesktop/UDisks2/block_devices/'+row['device'],{})
    block=mapping(mapping(obj).get(_UDISKS+'.Block'))
    raw=prop(block,'Device'); drive=prop(block,'Drive')
    if raw != list(('/dev/'+row['device']+'\0').encode()) or not isinstance(drive,str) or not re.fullmatch(r'/org/freedesktop/UDisks2/drives/[A-Za-z0-9_]+',drive):
        return None
    info=mapping(objects.get(drive))
    nvme=row['kind']=='NVMe'
    if row['kind'] not in ('NVMe','SATA/SCSI/USB'):
        return None
    iface=_UDISKS+('.NVMe.Controller' if nvme else '.Drive.Ata')
    props=mapping(info.get(iface))
    updated=prop(props,'SmartUpdated')
    if type(updated) is not int or updated<=0 or updated>now+5:
        return None
    if not nvme and (prop(props,'SmartEnabled') is not True or prop(props,'SmartSupported') is not True):
        return None
    if nvme and prop(props,'State')!='live':
        return None
    result={**row,'metrics':dict(row['metrics']),'warnings':[], 'smart_updated':updated, 'smart_source':'UDisks2 cached SMART'}
    warnings=result['warnings']; age=now-updated
    kelvin=prop(props,'SmartTemperature')
    if 'temperature_c' not in result['metrics'] and type(kelvin) in (int,float) and 233<=kelvin<=423:
        result['metrics']['temperature_c']=round(kelvin-273.15,1);result['temperature_source']='UDisks2 cached SMART'
    hours=prop(props,'SmartPowerOnHours' if nvme else 'SmartPowerOnSeconds')
    if type(hours) is int and hours>0:
        result['metrics']['power_on_hours']=hours if nvme else hours//3600
    if nvme:
        flags=prop(props,'SmartCriticalWarning')
        known=isinstance(flags,list) and all(isinstance(f,str) for f in flags)
        if known and flags: warnings.append('Cached NVMe critical warnings: '+', '.join(f[:60] for f in flags[:16]))
    else:
        failing=prop(props,'SmartFailing');known=type(failing) is bool
        if failing is True: warnings.append('Cached ATA SMART reports failure.')
        for k in ('SmartNumAttributesFailing','SmartNumBadSectors'):
            n=prop(props,k)
            if type(n) is int and n>0: warnings.append(k+': '+str(n))
    fresh=age<=900
    result['state']='attention' if warnings else 'observed' if fresh and known else 'unknown'
    result['detail']=('Cached SMART warning(s)' if warnings else 'Cached SMART status passed' if fresh and known else 'Cached SMART status not verified')+' · UDisks2 · '+('stale; ' if not fresh else '')+'data age '+str(max(0,int(age//60)))+' min. Full SMART check available separately.'
    result['full_check_available']=True
    return result


def with_cached_result(direct, cached):
    """Expose the failed direct check alongside independently sourced, dated evidence."""
    if direct.get('state') != 'unknown' or not cached:
        return direct
    return {**cached, 'access_denied': bool(direct.get('access_denied')),
            'direct_detail': direct.get('detail', 'Direct SMART status unavailable.')}


def startup_snapshot(rows,tool):
    """One launch snapshot, no pkexec, no periodic probes or automatic ATA commands."""
    bus=trusted_system_tool('busctl')
    objects=bus_read(bus,['/org/freedesktop/UDisks2','org.freedesktop.DBus.ObjectManager','GetManagedObjects']) or {}
    out=[]
    for row in rows[:MAX_DRIVES]:
        cached=cached_smart(row,objects,time.time())
        if row['kind']=='NVMe':
            direct=check_drive(row,tool)
            if direct['state']!='unknown':
                out.append(direct);continue
            if cached:
                out.append(with_cached_result(direct,cached));continue
            direct['detail']+=' · Automatic check did not request a password.'
            out.append(direct)
        elif cached:
            out.append(cached)
        else:
            out.append({**row,'detail':'No OS-cached SMART data; manual check available. No automatic disk wake requested.'})
    return out

def scan(demo=False, authorized_device=None, automatic=False):
    if automatic and authorized_device is not None:
        raise ValueError("Automatic check cannot request elevation.")
    if authorized_device is not None and (not isinstance(authorized_device,str) or not _DEVICE.fullmatch(authorized_device)):
        raise ValueError('Choose a detected storage device.')
    if demo:
        return {'demo':True,'checked':time.time(),'automatic':automatic,'available':True,'limited':False,'drives':[
            {'device':'nvme0n1','model':'Demo NVMe SSD','kind':'NVMe','bytes':1000204886016,
             'state':'observed','detail':'Simulated SMART pass (not real hardware).','metrics':{'temperature_c':38,'percentage_used':4,'available_spare_percent':100,'power_on_hours':1500},'warnings':[]},
            {'device':'sda','model':'Demo SATA drive','kind':'SATA/SCSI/USB','bytes':500107862016,
             'state':'observed' if authorized_device=='sda' else 'unknown','detail':'Simulated authorised SMART pass.' if authorized_device=='sda' else 'Simulated SMART access denied.','access_denied':authorized_device!='sda','metrics':{},'warnings':[]}]}
    if not _SCAN_LOCK.acquire(blocking=False):
        raise ValueError('Storage health check already running.')
    try:
        rows=discover(); tool=shutil.which('smartctl')
        if authorized_device is not None and not any(r['device']==authorized_device for r in rows[:MAX_DRIVES]):
            raise ValueError('Selected drive is no longer available; refresh storage health.')
        if automatic:
            return {'demo':False,'checked':time.time(),'available':bool(tool),'limited':len(rows)>MAX_DRIVES,'drives':startup_snapshot(rows,tool),'automatic':True}
        results=[]; objects=None
        for row in rows[:MAX_DRIVES]:
            result=check_drive(row,tool)
            if row['device']==authorized_device and result.get('access_denied'):
                result=check_drive(row,tool,elevated=True)
            if result.get('state')=='unknown' and result.get('access_denied') and row.get('kind') in ('NVMe','SATA/SCSI/USB'):
                if objects is None:
                    objects=bus_read(trusted_system_tool('busctl'),
                                     ['/org/freedesktop/UDisks2','org.freedesktop.DBus.ObjectManager','GetManagedObjects']) or {}
                result=with_cached_result(result,cached_smart(row,objects,time.time()))
            results.append(result)
        return {'demo':False,'checked':time.time(),'available':bool(tool),'limited':len(rows)>MAX_DRIVES,'drives':results}
    finally:
        _SCAN_LOCK.release()
