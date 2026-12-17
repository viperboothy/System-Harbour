"""Read-only local hardware inventory. No RGB detection, I2C transactions or writes."""
import json
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

VENDORS = {'1043':'ASUS','1458':'Gigabyte','1462':'MSI','1849':'ASRock',
           '1da2':'Sapphire','174b':'Sapphire','148c':'PowerColor','1682':'XFX',
           '1002':'AMD','10de':'NVIDIA','3842':'EVGA','19da':'Zotac',
           '1569':'Palit','196e':'PNY'}
BRANDS = {'asus':('asus','asustek'), 'gigabyte':('gigabyte','aorus'), 'msi':('msi','micro-star','micro star'),
          'asrock':('asrock',), 'sapphire':('sapphire',), 'powercolor':('powercolor','tul'),
          'xfx':('xfx','pine'), 'evga':('evga',), 'zotac':('zotac',), 'palit':('palit',),
          'pny':('pny',), 'corsair':('corsair',), 'g.skill':('g.skill','gskill','g skill'),
          'kingston':('kingston','hyperx','fury'), 'teamgroup':('teamgroup','team group','t-force'),
          'adata':('adata','xpg'), 'patriot':('patriot','viper'), 'crucial':('crucial',),
          'geil':('geil',), 'thermaltake':('thermaltake',), 'klevv':('klevv',), 'v-color':('v-color','v color','vcolor')}

def read(path):
    try: return path.read_text(errors='replace').strip()
    except OSError: return ''

def run(args, timeout=8):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=timeout,stdin=subprocess.DEVNULL)
        return p.stdout if p.returncode==0 else ''
    except (OSError,subprocess.TimeoutExpired): return ''

def pci_inventory(root=Path('/sys/bus/pci/devices')):
    # lspci names are optional; sysfs PCI IDs are authoritative.
    names={}
    tool=shutil.which('lspci')
    if tool:
        for block in re.split(r'\n\s*\n',run([tool,'-Dnnvmm'])):
            d=dict(line.split(':\t',1) for line in block.splitlines() if ':\t' in line)
            if 'Slot' in d: names[d['Slot']]=d
    rows=[]
    for dev in sorted(root.glob('*')):
        if not read(dev/'class').lower().startswith('0x03'): continue
        ids={key:read(dev/key).removeprefix('0x').lower() for key in ('vendor','device','subsystem_vendor','subsystem_device')}
        info=names.get(dev.name,{})
        manufacturer=VENDORS.get(ids['subsystem_vendor'],info.get('SVendor','Unknown board manufacturer'))
        row={'address':dev.name,**ids,'manufacturer':manufacturer,'chip':info.get('Device','PCI display controller'), 'board':info.get('SDevice',''), 'vendor_name':info.get('Vendor','')}
        row['integrated']=integrated_gpu(row)
        rows.append(row)
    return rows

def parse_ram(text):
    rows=[]
    for block in re.split(r'(?m)^Handle\s+',text):
        if not re.search(r'(?m)^Memory Device\s*$',block): continue
        fields=dict((k.strip(),v.strip()) for k,v in re.findall(r'(?m)^\s+(Size|Manufacturer|Part Number|Locator|Type):\s*([^\n]+)',block))
        if not fields.get('Size') or fields['Size'].lower() in ('no module installed','0 mb','0 gb','not installed'): continue
        rows.append({k:fields.get(k,'Unknown') for k in ('Locator','Size','Manufacturer','Part Number','Type')})
    return rows

def ram_inventory(allow_cached_sudo=False):
    tool=shutil.which('dmidecode')
    if not tool: return [],'dmidecode not installed; RAM model unavailable.'
    rows=parse_ram(run([tool,'--type','17']))
    if not rows and allow_cached_sudo and shutil.which('sudo'):
        rows=parse_ram(run([shutil.which('sudo'),'-n','--',tool,'--type','17']))
    return (rows,'Read from SMBIOS (not an RGB scan).') if rows else ([], 'RAM model needs administrator access or SMBIOS does not provide it. Use Read RAM model (admin).')

def admin_ram():
    """One approved read in a terminal; only selected fields are returned to the parent."""
    konsole=shutil.which('konsole'); sudo=shutil.which('sudo'); dmidecode=shutil.which('dmidecode')
    if not all((konsole,sudo,dmidecode)): return [],'Konsole, sudo or dmidecode unavailable.'
    with tempfile.TemporaryDirectory(prefix='nzxt-ram-') as temp:
        result=Path(temp)/'ram.json'
        try:
            p=subprocess.run([konsole,'--nofork','-e',sys.executable,str(Path(__file__).resolve()),'--read-ram',str(result)],timeout=120,stdin=subprocess.DEVNULL,capture_output=True,text=True)
            if result.is_file():
                data=json.loads(result.read_text()); return data['rows'],data['message']
            return [],'RAM read cancelled or terminal exited before completion.'
        except (OSError,ValueError,KeyError,subprocess.TimeoutExpired): return [],'RAM read failed or timed out.'

def udev_inventory(roots=(Path('/etc/udev/rules.d'),Path('/run/udev/rules.d'),Path('/usr/lib/udev/rules.d'))):
    # First matching basename wins according to udev directory precedence.
    found={}
    for root in roots:
        for p in sorted(root.glob('*.rules')):
            if 'openrgb' in p.name.lower(): found.setdefault(p.name,p)
    active=[]; masked=[]
    for p in found.values():
        if p.resolve()==Path('/dev/null'): masked.append(str(p))
        elif p.is_file() and read(p): active.append(str(p))
    return {'files':active,'masked':masked,'message':('OpenRGB-named udev rules found; actual device access is not guaranteed.' if active else 'No active OpenRGB-named udev rules found in standard host directories. Installation may be required.')}

def brands(text):
    text=text.lower()
    return {name for name,aliases in BRANDS.items() if any(re.search(r'(?<![a-z0-9])'+re.escape(a)+r'(?![a-z0-9])',text) for a in aliases)}

# Verified PCI match: OpenRGB MR !2841, corrected subsystem ID 0x3490.
EXACT_GPU_DETECTORS={('1002','7550','1da2','3490'):'Sapphire Radeon RX 9070 XT Pure'}


def integrated_gpu(g):
    # Only exclude positively identified integrated graphics; do not guess from vendor.
    chip=g.get('chip','')+' '+g.get('board','')
    return ((g.get('vendor'),g.get('device'))==('1002','13c0') or
            bool(re.search(r'\b(?:Granite Ridge|Raphael|Phoenix|Rembrandt|Cezanne|Renoir|integrated graphics)\b',chip,re.I)))


def gpu_models(text):
    # Preserve XT/Ti/SUPER suffixes rather than treating different boards as identical.
    return {re.sub(r'\s+',' ',m.group(0).lower()).strip() for m in
            re.finditer(r'\b(?:RX|RTX|GTX)\s*\d{3,4}(?:\s+(?:XT|XTX|GRE|Ti|SUPER)){0,2}\b',text,re.I)}


# Source: upstream AsusAuraUSBControllerDetect.cpp, commit d8f28b54.
# Only named registrations with exact USB IDs; no vendor-only or SMBus guesses.
EXACT_USB_BOARD_DETECTORS={('0b05',pid):('ASUS Aura Motherboard', f'ASUS Aura USB Mainboard Device (0B05 {pid.upper()})') for pid in ('18f3','1939','19af')}

def usb_inventory(root=Path('/sys/bus/usb/devices')):
    rows=[]
    for dev in sorted(root.glob('*')):
        vendor,product=read(dev/'idVendor').lower(),read(dev/'idProduct').lower()
        if re.fullmatch(r'[0-9a-f]{4}',vendor) and re.fullmatch(r'[0-9a-f]{4}',product):
            rows.append({'vendor':vendor,'product':product,'name':read(dev/'product')})
    return rows

def recommendations(gpus,ram,catalogue,board=None,usb=()):
    catalogue=sorted(set(catalogue)); exact={}; candidates={}
    ram_brands=set().union(*(brands(r['Manufacturer']) for r in ram))
    for g in gpus:
        if integrated_gpu(g): continue
        key=tuple(g.get(k,'').lower() for k in ('vendor','device','subsystem_vendor','subsystem_device'))
        known=EXACT_GPU_DETECTORS.get(key)
        if known:
            if known in catalogue:
                exact[known]={'name':known,'reason':'Exact PCI subsystem match (1da2:3490); test Linux compatibility before automatic startup.','confidence':'exact','kind':'gpu'}
            # A known board absent from the catalogue must not fall back to a different model.
            continue
        gb=brands(g.get('manufacturer',''))
        models=gpu_models(g.get('chip','')+' '+g.get('board',''))
        for name in catalogue:
            if 'nzxt' in name.lower() or 'kraken' in name.lower(): continue
            if not (brands(name)&gb) or not re.search(r'\b(?:gpu|radeon|geforce|rtx|gtx|rx|graphics|vga|navi)\b',name,re.I): continue
            if models and not models.intersection(gpu_models(name)): continue
            if not models and g.get('chip'): continue
            candidates[name]={'name':name,'reason':'GPU manufacturer/model candidate; verify exact board.','confidence':'candidate','kind':'gpu'}
    for name in catalogue:
        if 'nzxt' in name.lower() or 'kraken' in name.lower(): continue
        if brands(name)&ram_brands and re.search(r'\b(?:d?ram|ddr[345]|memory|dimm)\b',name,re.I):
            candidates[name]={'name':name,'reason':'RAM manufacturer match; confirm exact RGB model.','confidence':'candidate','kind':'ram'}
    # Full model-name matching only; never infer a motherboard controller from a GPU vendor.
    # These remain candidates, not permission to scan the bus.
    board=board or {}
    def normalized(value): return re.sub(r'[^a-z0-9]', '', value.lower())
    if 'asus' in brands(board.get('board_vendor','')):
        for device in usb:
            key=(device.get('vendor'),device.get('product'))
            names=EXACT_USB_BOARD_DETECTORS.get(key,())
            # New OpenRGB builds may explicitly register additional USB IDs. A per-ID
            # mainboard detector name is evidence of registration, unlike a generic name.
            if key[0]=='0b05' and re.fullmatch(r'[0-9a-f]{4}',key[1] or ''):
                explicit=f'ASUS Aura USB Mainboard Device (0B05 {key[1].upper()})'
                if explicit in catalogue and explicit not in names: names=(*names,explicit)
            # Prefer a per-ID registration over the older shared registration.
            match=next((name for name in reversed(names) if name in catalogue),None)
            if match:
                exact[match]={'name':match,'reason':'Exact ASUS motherboard USB controller '+':'.join(key)+'; initial live test still required.','confidence':'exact','kind':'motherboard'}
    model=normalized(board.get('board_name',''))
    vendor=brands(board.get('board_vendor',''))
    if len(model)>=8 and vendor:
        for name in catalogue:
            if 'nzxt' in name.lower() or 'kraken' in name.lower(): continue
            if not brands(name)&vendor or re.search(r'\b(?:Radeon|GeForce|RTX|GTX|Keyboard|Mouse|DRAM|DDR[345]|GPU)\b',name,re.I): continue
            if model in normalized(name):
                candidates[name]={'name':name,'reason':'Motherboard model-name match; verify lighting controller before approval.','confidence':'candidate','kind':'motherboard'}
    for r in ram:
        part=normalized(r.get('Part Number',''))
        if len(part)<8: continue
        for name in catalogue:
            if 'nzxt' in name.lower() or 'kraken' in name.lower(): continue
            if part in normalized(name) and brands(name)&brands(r.get('Manufacturer','')):
                candidates[name]={'name':name,'reason':'RAM part-number match; verify RGB controller before approval.','confidence':'candidate','kind':'ram'}
    detector=matched_ram_detector(ram,catalogue)
    if detector:
        exact[detector]={'name':detector,'reason':'Exact V-Color DDR5 part-number match; ENE DRAM detection reported on SteamOS. One-time approved live scan still required.','confidence':'exact','kind':'ram'}
    return list(exact.values())+[candidates[k] for k in sorted(candidates) if k not in exact]

# User-reported standalone OpenRGB detection of ENE DRAM for this exact kit.
# Upstream registers the detector as ENE SMBus DRAM. Not a universal DDR5 match.
RAM_MODELS={'TMXSAL1660830KWK': {'model':'V-Color Manta XSky RGB DDR5', 'controller':'ENE SMBus DRAM'}}

def matched_ram_detector(ram,catalogue):
    # Do not auto-recommend a shared SMBus detector on mixed/unknown memory.
    if not ram or not all(r.get('Part Number','').strip().upper()=='TMXSAL1660830KWK' and
                          'v-color' in brands(r.get('Manufacturer','')) and
                          r.get('Type','').strip().upper()=='DDR5' for r in ram):
        return None
    return 'ENE SMBus DRAM' if 'ENE SMBus DRAM' in catalogue else None
RAM_FIELDS=('Locator','Size','Manufacturer','Part Number','Type')

def motherboard(root=Path('/sys/class/dmi/id')):
    return {k:read(root/k) for k in ('board_vendor','board_name','board_version','bios_version')}

def host_cache_key():
    # Do not store the machine ID or serial number in the cache itself.
    machine=read(Path('/etc/machine-id'))
    if not machine: return None
    board=motherboard()
    return hashlib.sha256((machine+json.dumps(board,sort_keys=True)).encode()).hexdigest()

def load_ram_cache(path):
    try:
        key=host_cache_key(); data=json.loads(path.read_text())
        if not key or data.get('host')!=key or data.get('schema')!=1: return []
        rows=data['ram']
        if not isinstance(rows,list) or not 0<len(rows)<=64: return []
        if any(not isinstance(r,dict) or any(not isinstance(r.get(k),str) for k in RAM_FIELDS) for r in rows): return []
        return [{k:r[k] for k in RAM_FIELDS} for r in rows]
    except (OSError,ValueError,KeyError,AttributeError,TypeError): return []

def save_ram_cache(path,rows):
    key=host_cache_key()
    if not key or not rows: return
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.ram-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as out:
            json.dump({'schema':1,'host':key,'ram':[{k:r[k] for k in RAM_FIELDS} for r in rows]},out)
        os.replace(tmp,path)
    finally: Path(tmp).unlink(missing_ok=True)

def ram_diagnostics(ram,catalogue,root=Path('/sys/class/i2c-adapter')):
    known=[RAM_MODELS[r['Part Number'].upper()]['model'] for r in ram if r['Part Number'].upper() in RAM_MODELS]
    ddr5=any(r.get('Type','').upper()=='DDR5' for r in ram)
    # Generic names are research leads, not matched/approved detectors.
    leads=sorted(n for n in catalogue if 'nzxt' not in n.lower() and re.search(r'\b(?:ENE|Aura)\b',n,re.I) and re.search(r'\b(?:DRAM|DDR5|RAM)\b',n,re.I)) if ddr5 else []
    matched=matched_ram_detector(ram,catalogue)
    leads=[n for n in leads if n!=matched]
    return {'models':sorted(set(known)), 'ddr5':ddr5,'verified_controller':False,'matched_detector':matched,
            'research_leads':leads,'adapters':[{'name':x.name,'description':read(x/'name')} for x in sorted(root.glob('i2c-*'))],
            'message':('Exact kit match: '+matched+' (user-reported ENE DRAM discovery; live test required). No SMBus probes or writes performed.' if matched else 'DDR5: exact lighting controller unverified. Generic names are research leads only; do not enable them just because the memory is DDR5. No SMBus probes or writes performed.' if ddr5 else 'RAM inventory is not an RGB scan. No SMBus probes or writes performed.')}

def alternative_backends(board,usb):
    # Research metadata only: no executable, driver, or device access is implied.
    if 'asus' in brands(board.get('board_vendor','')) and any((d.get('vendor'),d.get('product'))==('0b05','1cd2') for d in usb):
        return [{'kind':'motherboard','backend':'Hypercolor','id':'0b05:1cd2','status':'experimental','note':'Documented for a different ASUS NEO board, logo lighting only. Not verified for this board or ARGB headers.'}]
    return []

def collect(catalogue=(), previous=None, privileged=False, cache_path=None):
    gpus=pci_inventory()
    ram,note=admin_ram() if privileged else ram_inventory()
    if ram and cache_path:
        try: save_ram_cache(cache_path,ram)
        except OSError: note+=' Could not save inventory cache.'
    if not ram and not privileged and previous and previous.get('ram'):
        ram=previous['ram'];note='Previously read SMBIOS models (may be stale; refresh after hardware changes).'
    if not ram and not privileged and cache_path:
        ram=load_ram_cache(cache_path)
        if ram: note='Saved SMBIOS models (may be stale; use Read RAM model (admin) after hardware changes).'
    board=motherboard(); usb=usb_inventory()
    return {'usb':usb,'gpus':gpus,'ram':ram,'ram_message':note,'udev':udev_inventory(), 'suggestions':recommendations(gpus,ram,catalogue,board,usb), 'motherboard':board, 'ram_diagnostics':ram_diagnostics(ram,catalogue), 'alternative_backends':alternative_backends(board,usb)}

def summary(data):
    lines=['Host hardware inventory (read-only; no RGB hardware scan):']
    for g in data['gpus']:
        if integrated_gpu(g): continue
        lines.append(f"GPU {g['address']}: {g['chip']} | {g['manufacturer']} | {g['board']} | PCI {g['vendor']}:{g['device']} subsystem {g['subsystem_vendor']}:{g['subsystem_device']}"+(' (integrated; excluded from GPU suggestions)' if integrated_gpu(g) else ''))
    if not data['gpus']: lines.append('No PCI display devices found.')
    for r in data['ram']: lines.append('RAM: '+' | '.join(r[k] for k in ('Locator','Manufacturer','Part Number','Size','Type')))
    lines.append(data['ram_message']); lines.append(data['udev']['message']); lines.extend(data['udev']['files']); lines.extend('Masked: '+p for p in data['udev']['masked'])
    board=data.get('motherboard',{})
    if board: lines.append('Motherboard: '+' | '.join(v for v in board.values() if v))
    d=data.get('ram_diagnostics',{})
    if d:
        if d['models']: lines.append('Known RAM model: '+', '.join(d['models']))
        lines.append(d['message'])
        if d['research_leads']: lines.append('Unverified generic detector research leads (not approved): '+', '.join(d['research_leads']))
        if d['adapters']: lines.append('I2C adapters (sysfs names only): '+', '.join(x['name']+' '+x['description'] for x in d['adapters']))
    if data.get('usb'): lines.append('USB inventory (sysfs only): '+', '.join(x['vendor']+':'+x['product']+' '+x['name'] for x in data['usb']))
    for lead in data.get('alternative_backends',[]): lines.append('Alternative backend research only: '+lead['backend']+' '+lead['id']+' — '+lead['note'])
    matches=data['suggestions']
    lines.append('Exact detector matches (not enabled): '+(', '.join(r['name'] for r in matches if r.get('confidence')=='exact') or 'none'))
    candidates=[r['name'] for r in matches if r.get('confidence')!='exact']
    lines.append('Candidate detectors (not enabled): '+(', '.join(candidates[:12]) or 'none; verify models manually.')+(f' (+{len(candidates)-12} more in Settings)' if len(candidates)>12 else ''))
    return '\n'.join(lines)

if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--read-ram':
    print('Read installed RAM manufacturer and part number only. Administrator authentication may be required.',flush=True)
    tool=shutil.which('dmidecode');sudo=shutil.which('sudo')
    rows=[]
    if tool and sudo:
        p=subprocess.run([sudo,'--',tool,'--type','17'],stdout=subprocess.PIPE,text=True)
        if p.returncode==0: rows=parse_ram(p.stdout)
    Path(sys.argv[2]).write_text(json.dumps({'rows':rows,'message':'Read from SMBIOS (not an RGB scan).' if rows else 'RAM read not available or permission denied.'}))
