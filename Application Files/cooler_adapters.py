"""Read-only cooler adapters. Never initialize devices, write PWM, or request sudo.
Documented driver families: https://github.com/liquidctl/liquidctl
Linux sensor ABI: https://docs.kernel.org/hwmon/sysfs-interface.html
"""
import re
import platform
import subprocess
from pathlib import Path

VERSION = '2.0.0-beta.1'
# Representative documented driver families, not a System Harbour verification list.
CATALOGUE = (
    ('Corsair','Hydro Pro XT / Platinum; iCUE Elite RGB','1.8.1 / 1.14.0'),
    ('ASUS','Ryujin II 360 / Ryujin III 360 / Ryuo I 240','1.14.0 / 1.16.0'),
    ('EVGA','CLC 120 / 240 / 280 / 360','1.9.1'),
    ('MSI','MPG Coreliquid K360','1.14.0'),
    ('Lian Li','GA II LCD','1.16.0'),
    ('Aqua Computer','D5 Next / OCTO / QUADRO','1.15.0'),
    ('NZXT','Kraken X / Z / 2023 / 2024 families','varies'),
)

# Family matches are discovery hints, NOT a write whitelist or feature guarantee.
FAMILIES = (
    (r'\bcorsair\b.*(?:hydro|h\d{2,3}i|elite|platinum|pro xt|commander core|commander pro)', 'Corsair'),
    (r'\basus\b.*(?:ryujin|ryuo)', 'ASUS'),
    (r'\bevga\b.*\bclc\b', 'EVGA'),
    (r'\bmsi\b.*(?:coreliquid|liquid)', 'MSI'),
    (r'\blian li\b.*(?:galahad|hydroshift|ga ii lcd|uni)', 'Lian Li'),
    (r'\baqua\s*computer\b.*(?:d5 next|octo|quadro|aquastream|farbwerk)', 'Aqua Computer'),
    (r'\basetek\b', 'Asetek'),
    (r'\bnzxt\b.*kraken', 'NZXT'),
)

def safe_label(value):
    # Driver-provided model/reading labels only; strip control characters and bound lengths.
    return re.sub(r'[\x00-\x1f\x7f]', ' ', str(value)).strip()[:120]

def family(name):
    return next((brand for pattern,brand in FAMILIES if re.search(pattern,name,re.I)), None)

def discovery(entries):
    rows=[]
    for _,name in entries[:128]:
        brand=family(name)
        if not brand: continue
        ambiguous=sum(name.casefold() in other.casefold() for _,other in entries)!=1
        rows.append({'model':safe_label(name),'family':brand,'adapter':'liquidctl',
                     'state':'detected','readable':False,'ambiguous':ambiguous,
                     'control':'existing controls only' if brand=='NZXT' else 'disabled',
                     'note':'Ambiguous model; status disabled.' if ambiguous else 'Use existing NZXT controls.' if brand=='NZXT' else 'Physical compatibility unverified; optional read-only status.'})
    return rows

def readings(raw):
    result=[]
    for line in raw.splitlines()[:250]:
        m=re.fullmatch(r'[\s├└─│]*([A-Za-z][A-Za-z0-9 /_().-]{0,63}?)\s*:?\s+(-?\d+(?:\.\d+)?)\s*(rpm|%|°C)\s*',line,re.I)
        if not m: continue
        label,value,unit=m.groups(); value=float(value); unit=unit.lower()
        if not re.search(r'fan|pump|liquid|coolant|temperature',label,re.I):continue
        if (unit=='rpm' and 0<=value<=50000 or unit=='%' and 0<=value<=100 or unit=='°c' and -40<=value<=150):
            result.append({'label':safe_label(label),'value':value,'unit':{'rpm':'RPM','%':'%','°c':'°C'}[unit]})
    return result[:64]

class LiquidctlReader:
    def __init__(self,binary, runner=subprocess.run): self.binary=binary; self.runner=runner
    def _read(self,args):
        if not self.binary: return None
        # Internal call sites only; no user-controlled command or arbitrary CLI options.
        try:
            p=self.runner([self.binary,*args],stdin=subprocess.DEVNULL,capture_output=True,text=True,errors='replace',timeout=5)
            return p.stdout[:65536] if p.returncode==0 else None
        except (OSError,subprocess.TimeoutExpired): return None
    def list(self):
        from portable import names_from_list
        output=self._read(['list'])
        return None if output is None else names_from_list(output)
    def probe(self,model):
        entries=self.list()
        if entries is None: raise ValueError('Read-only detection failed; check driver and permissions.')
        rows=discovery(entries)
        row=next((r for r in rows if r['model']==model and r['family']!='NZXT' and not r['ambiguous']),None)
        # Reject truncated labels and control characters; never select by arbitrary string.
        if not row or not any(name==model for _,name in entries) or model.startswith('-'):
            raise ValueError('Select an unambiguous detected non-NZXT model first.')
        output=self._read(['--match',model,'status'])
        data=readings(output or '')
        firmware=re.search(r'(?im)^[\s├└─│]*Firmware version\s*:?\s+([0-9][0-9A-Za-z.\-]{0,31})\s*$',output or '')
        return {**row,'firmware':firmware.group(1) if firmware else None,'state':'monitoring only' if data else 'unavailable','readable':bool(data),'readings':data,
                'note':'Read-only telemetry received; control remains disabled.' if data else 'No recognised telemetry; driver, permissions or initialization may be required. No initialization attempted.'}

def hwmon_snapshot(root=Path('/sys/class/hwmon')):
    """Read existing fan tachometers. No assumptions about physical header identity."""
    from cooling_tools import NCT_DRIVERS, read_int
    rows=[]
    for dev in sorted(root.glob('hwmon*'))[:128]:
        try: driver=safe_label((dev/'name').read_text().strip())
        except OSError: continue
        for path in sorted(dev.glob('fan*_input'))[:64]:
            match=re.fullmatch(r'fan([1-9]\d*)_input',path.name)
            if not match: continue
            try: rpm=int(path.read_text().strip()); rpm=rpm if 0<=rpm<=50000 else None
            except (OSError,ValueError): rpm=None
            row={'driver':driver,'channel':int(match[1]),'rpm':rpm,'adapter':'hwmon','control':'not assessed',
                 'state':'monitoring only' if rpm is not None else 'unavailable'}
            if driver in NCT_DRIVERS:
                # Report the driver's own channel index and mode. Do not infer
                # a CPU/case header, effective duty or permission to alter it.
                mode=read_int(dev/f'pwm{match[1]}_enable')
                row['family']='NCT motherboard monitor'
                # pwm_mode is the legacy report key for the driver's control
                # policy. The electrical signal is exposed separately.
                row['pwm_mode']=mode if mode in (0,1,2,3,4,5) else None
                row['signal']={0:'DC',1:'PWM'}.get(read_int(dev/f'pwm{match[1]}_mode'),'Unknown signal')
            rows.append(row)
            if len(rows)>=256:return rows
    return rows

SCENARIOS=('kraken','corsair','asus','evga','air','none','permission','duplicate','disconnected','stall','missing_sensor','mixed')
def simulation(scenario):
    if scenario not in SCENARIOS: raise ValueError('Unknown simulation scenario.')
    models={'kraken':'NZXT Kraken 2023 Elite','corsair':'Corsair Hydro H150i Pro XT','asus':'ASUS Ryujin II 360','evga':'EVGA CLC 280','permission':'Corsair Hydro H150i Pro XT','duplicate':'Corsair Hydro H150i Pro XT','disconnected':'ASUS Ryujin II 360','stall':'Corsair Hydro H150i Pro XT','missing_sensor':'ASUS Ryujin II 360','mixed':'NZXT Kraken 2023 Elite'}
    rows=discovery([('0',models[scenario])]+([('1',models[scenario])] if scenario=='duplicate' else [])) if scenario in models else []
    if scenario=='disconnected': rows=[]
    if scenario=='mixed': rows+=discovery([('1','Corsair Hydro H150i Pro XT')])
    if scenario in ('stall','missing_sensor','mixed'):
        for row in rows:
            row.update(state='monitoring only',readable=True,control='disabled',readings=[{'label':'Fan speed','value':0 if scenario=='stall' else 850,'unit':'RPM'}]+([] if scenario=='missing_sensor' else [{'label':'Liquid temperature','value':27,'unit':'°C'}]),note='Simulated telemetry; not physical validation.')
    if scenario in ('kraken','corsair','asus','evga'):
        rows[0].update(state='monitoring only',readable=True,control='disabled',readings=[{'label':'Fan speed','value':850,'unit':'RPM'},{'label':'Liquid temperature','value':27,'unit':'°C'}],note='Simulated telemetry; not physical validation.')
    if scenario=='permission': rows[0].update(state='unavailable',note='Simulated permission failure.')
    fans=[{'driver':'nct6798','channel':1,'rpm':850,'adapter':'hwmon','control':'not assessed'}] if scenario=='air' else []
    return {'simulation':True,'scenario':scenario,'scan':'unknown' if scenario=='permission' else 'complete','devices':rows,'fans':fans,'version':VERSION}

def snapshot(entries, root=Path('/sys/class/hwmon')):
    try: distro=safe_label(platform.freedesktop_os_release().get('PRETTY_NAME','Linux'))
    except (OSError,AttributeError): distro='Linux (unknown distribution)'
    return {'simulation':False,'scan':'complete' if entries is not None else 'unknown','devices':discovery(entries or []),'fans':hwmon_snapshot(root),'version':VERSION,'kernel':safe_label(platform.release()),'distribution':distro}

def feature_status(row):
    data=row.get('readings',[])
    def observed(pattern,units):
        return any(r['unit'] in units and re.search(pattern,r['label'],re.I) for r in data)
    def rotation(part):
        values=[r['value'] for r in data if r['unit']=='RPM' and re.search(part,r['label'],re.I)]
        if not values: return 'unverified'
        return '0 RPM reported' if not any(values) else 'mixed zero and non-zero RPM' if 0 in values else 'non-zero RPM reported'
    # A duty reading alone cannot establish fan or pump rotation. A zero RPM
    # sample is retained as evidence without diagnosing a stall or fan failure.
    return {'fan telemetry':'observed' if observed('fan',('RPM','%')) else 'unverified',
            'fan speed':rotation('fan'),
            'pump telemetry':'observed' if observed('pump',('RPM','%')) else 'unverified',
            'pump speed':rotation('pump'),
            'coolant telemetry':'observed' if observed('liquid|coolant',('°C',)) else 'unverified',
            'fan control':row['control'],'pump control':'not offered',
            'RGB / LCD / zero RPM':'not assessed by this adapter'}

def report_view(data):
    # Inputs originate only from adapter snapshots, not the browser or raw diagnostics.
    rows=[{**r,'features':feature_status(r)} for r in data['devices']]
    return {**data,'devices':rows,'catalogue':[{'manufacturer':b,'examples':m,'recommended_liquidctl':v,'verification':'not established by this catalogue'} for b,m,v in CATALOGUE],'notice':'No serial numbers, USB paths, usernames, raw logs or profile data included. Review before sharing. Monitoring is not physical validation.'}
