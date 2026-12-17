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
