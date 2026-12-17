"""Bounded local snapshots; never schedules SMART or changes drive settings."""
import json
import os
import re
import threading
from pathlib import Path
from managed_rgb import ManagedRGB

_LOCK = threading.Lock()
MAX_SNAPSHOTS = 60


def local_capacity(mountinfo=Path('/proc/self/mountinfo'), statvfs=os.statvfs):
    """Mounted local block filesystems only; not physical drive utilisation."""
    rows = []
    seen = set()
    try:
        lines = mountinfo.read_text().splitlines()
    except OSError:
        return rows
    for line in lines:
        try:
            left, right = line.split(' - ', 1)
            fields, tail = left.split(), right.split()
            if tail[0] not in ('ext4','ext3','ext2','btrfs','xfs','f2fs','ntfs','ntfs3','vfat','exfat') or not tail[1].startswith('/dev/'):
                continue
            path = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1],8)), fields[4])
            identity = (fields[2], tail[0])
            if identity in seen or not path.startswith('/'):
                continue
            v = statvfs(path)
            total = v.f_blocks * v.f_frsize
            used = (v.f_blocks-v.f_bfree)*v.f_frsize
            available = v.f_bavail*v.f_frsize
            if total <= 0 or min(used,available)<0 or used>total:
                continue
            seen.add(identity)
            rows.append({'mount':path,'filesystem':tail[0],'total':total,'used':used,'available':available})
            if len(rows)>=32: break
        except (ValueError, IndexError, OSError):
            continue
    return rows


def _path(config, demo):
    return Path(config)/('demo-storage-history.json' if demo else 'storage-history.json')


def _read(path):
    try:
        if path.is_symlink() or path.stat().st_size > 2*1024*1024: return []
        data=json.loads(path.read_text())
        return [s for s in data[-MAX_SNAPSHOTS:] if isinstance(s,dict) and isinstance(s.get('drives'),list)] if isinstance(data,list) else []
    except (OSError,ValueError): return []


def history(config,demo):
    with _LOCK: return _read(_path(config,demo))


def record(config,demo,snapshot):
    if snapshot.get('demo') is not demo: raise ValueError('Wrong storage simulation mode.')
    # No serials, raw SMART logs or administrator data retained.
    row={'checked':snapshot['checked'],'drives':[{k:d[k] for k in ('device','model','kind','bytes','state','metrics','temperature_source','smart_updated','smart_source') if k in d} for d in snapshot['drives'][:16]],'capacity':snapshot.get('capacity',[])[:32]}
    with _LOCK:
        path=_path(config,demo)
        ManagedRGB.atomic_json(path,(_read(path)+[row])[-MAX_SNAPSHOTS:])


def clear(config,demo):
    with _LOCK: ManagedRGB.atomic_json(_path(config,demo),[])
