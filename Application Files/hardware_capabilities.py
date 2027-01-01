"""Read-only capability aggregation. Detection never grants write permission."""

def nzxt_features(devices, scan_ok):
    result={}
    for key in ('rgb','kraken','fan'):
        matching=[d for d in devices if d.get('caps',{}).get(key)]
        result[key]=('available' if any(d.get('usable') for d in matching) else
                     'unavailable' if matching else 'absent' if scan_ok else 'unknown')
    return result


def lighting_feature(devices, setup_status, connection_status, scan_complete=False):
    rows=[d for d in devices if not d.get('nzxt')]
    if any(d.get('usable') for d in rows):
        return 'available' if connection_status in ('Connected','Demo') else 'unavailable'
    if rows: return 'unavailable'
    return 'absent' if (scan_complete or setup_status=='no_devices') and connection_status=='Connected' else 'unknown'


def gpu_features(rows):
    control=any(g.get('fan_control') or g.get('fan_diagnostics',{}).get('minimum_pwm') or g.get('fan_diagnostics',{}).get('zero_rpm_editable') for g in rows)
    return {'gpu_monitoring':'available' if rows else 'absent',
            'gpu_cooling':'available' if control else 'unavailable' if rows else 'absent'}


def local_identity(backend, *parts):
    """Opaque UI key. This is never a selector or a grant to issue commands."""
    import hashlib
    import json
    if not parts or any(not isinstance(p, str) or not p.strip() for p in parts):
        return None
    return backend + '-' + hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode()).hexdigest()[:32]


def device_catalogue(devices, external, gpus=()):
    """One row per unambiguous identity. Never substitute list positions."""
    from collections import Counter
    import math
    rows = []
    def add(key, model, source, ready, features, reason='', limitations=None):
        rows.append(dict(identity=key,model=model,backend=source,available=bool(ready and key),
                         features=features if ready and key else {},reason=reason,
                         limitations=limitations or {}))
    for device in devices:
        name=device.get('name')
        caps=device.get('caps') or {}
        features={}
        if caps.get('rgb'):
            features['lighting']='supported'
        if caps.get('kraken'):
            features.update(monitoring='monitoring only',display='experimental',cooling='experimental')
        if caps.get('fan'):
            features.update(monitoring='monitoring only',cooling='experimental')
        reason='No compatible controls' if not features else '' if device.get('usable') else 'Check selection and access'
        add(local_identity('liquidctl',name.casefold() if isinstance(name,str) else None),name or 'Unknown USB device',
            'liquidctl',device.get('usable') and bool(features),features,reason,
            {'control':'unsupported'} if not features else {})
    devices=external.get('devices',())
    conflict=any(d.get('nzxt') for d in devices)
    for device in devices:
        if device.get('nzxt'):
            continue
        connected=external.get('connection_status') in ('Connected','Demo')
        modes=device.get('modes') or []
        ready=not conflict and connected and device.get('usable') and modes
        features={'lighting':'experimental'}
        if any(isinstance(m,dict) and m.get('per_led') is True for m in modes):
            features['individual LEDs']='experimental'
        reason=('Overlapping NZXT device' if conflict else 'Backend stopped or disconnected' if not connected else
                'No usable lighting mode' if not ready else '')
        add(local_identity('sdk',device.get('key')),device.get('name') or 'Unknown RGB device',
            'OpenRGB',ready,features,reason,{'lighting':'unsupported'} if connected and not modes else {})
    for gpu in gpus:
        features={'monitoring':'monitoring only'}
        if gpu.get('driver')=='amdgpu' and gpu.get('fan_control'):
            features['cooling']='experimental'
        def measured(value,low,high):
            return type(value) in (int,float) and low<=value<=high and math.isfinite(value)
        temperatures=gpu.get('temperatures') or {}
        observed=any(measured(gpu.get(k),0,limit) for k,limit in (
            ('rpm',50000),('utilization',100),('power',10000),('vram_used',2**50),('duty',100))) or (
            isinstance(temperatures,dict) and any(measured(v,-40,150) for v in temperatures.values()))
        add(local_identity('gpu',gpu.get('pci'),gpu.get('vendor'),gpu.get('device')),
            gpu.get('name') or 'GPU',gpu.get('backend') or 'PCI',observed,features,
            '' if observed else 'No usable sensor sample',
            {'cooling':'unsupported'} if gpu.get('vendor') in ('NVIDIA','Intel') else {})
    counts=Counter(d['identity'] for d in rows)
    for row in rows:
        if not row['identity'] or counts[row['identity']]!=1:
            row.update(identity=None,available=False,features={},reason='Ambiguous or missing identity')
        status=[] if row['features'] else ['detected']
        status.extend(f'{key} · {value}' for key,value in {**row['features'],**row['limitations']}.items())
        if row['reason']:status.append(row['reason'])
        row['status']=', '.join(status)
    return rows
