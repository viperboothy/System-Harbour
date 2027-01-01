"""Per-user XDG desktop autostart and optional Qt tray preferences."""
import fcntl
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import time

DEFAULTS = {'login': False, 'tray': False, 'start_hidden': False}
MARKER = 'X-NZXT-Controller-Managed=true'

def atomic_text(path, text, *, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.nzxt-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(text); f.flush()
            if mode is not None:os.fchmod(f.fileno(),mode)
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)

def _read_local(path,limit):
    """A user preference or login entry must be an ordinary bounded file."""
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size>limit:
            raise ValueError('Invalid desktop preferences or startup entry.')
        body=stream.read(limit+1)
    if len(body)!=info.st_size:raise ValueError('Desktop settings changed. Review before saving.')
    return body.decode('utf-8')


def load(path):
    try:
        data=json.loads(_read_local(path,4096) or '{}')
        return {k:data[k] if type(data.get(k)) is bool else v for k,v in DEFAULTS.items()}
    except (OSError, ValueError, AttributeError, TypeError, RecursionError): return DEFAULTS.copy()

def desktop_exec(path):
    # Desktop Entry value escaping, then Exec argument escaping; % is a field code.
    arg=str(path).replace('%','%%')
    arg='"'+''.join('\\'+c if c in '\\"`$' else c for c in arg)+'"'
    return arg.replace('\\','\\\\')

class DesktopPreferences:
    def __init__(self, config, demo=False, launcher=None, autostart=None):
        self.lock=threading.RLock()
        self.path=Path(config)/('demo-desktop.json' if demo else 'desktop.json')
        self.demo=demo
        self.launcher=Path(launcher or Path.home()/'.local/bin/nzxt-rgb-controller')
        self.entry=Path(autostart or Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'autostart'/'nzxt-rgb-controller.desktop')
    def state(self):
        with self.lock:
            data=load(self.path)
            if not self.demo:
                try: data['login']=self.login_copy() is not None
                except (OSError,ValueError): data['login']=False
            return data

    def login_copy(self):
        """Private recovery data only. Never follow a link or copy someone else's entry."""
        if self.demo or self.entry.is_symlink():return None
        text=_read_local(self.entry,65536)
        return text.encode() if text and MARKER in text.splitlines() else None

    def save(self, data):
        if not isinstance(data,dict) or set(data)!=set(DEFAULTS) or any(type(v) is not bool for v in data.values()): raise ValueError('Invalid desktop preferences.')
        data=dict(data)
        if not data['tray']: data['start_hidden']=False
        with self.lock:
            if self.path.is_symlink(): raise ValueError('Refusing redirected desktop settings.')
            original=_read_local(self.path,4096)
            if self.demo:
                atomic_text(self.path,json.dumps(data,indent=2)+'\n')
                return self.state()
            if self.entry.is_symlink(): raise ValueError('Existing autostart entry is a symlink; not changing it.')
            before=_read_local(self.entry,65536)
            if before is not None and MARKER not in before.splitlines(): raise ValueError('Existing autostart entry belongs to another configuration; not changing it.')
            if data['login'] and (not self.launcher.is_file() or not os.access(self.launcher,os.X_OK)):
                raise ValueError('Install the controller before enabling desktop login startup.')
            saved=json.dumps(data,indent=2)+'\n'
            # OS login is the final change. A failed preferences write must
            # never leave a new login entry behind or remove an existing one.
            atomic_text(self.path,saved)
            try:
                if _read_local(self.entry,65536)!=before:
                    raise ValueError('Login entry changed. Reopen settings and review it.')
                if data['login'] and before is None:
                    atomic_text(self.entry,'[Desktop Entry]\nType=Application\nName=System Harbour\nExec='+desktop_exec(self.launcher)+' --login\nTerminal=false\n'+MARKER+'\n')
                elif not data['login'] and before is not None:
                    self.entry.unlink()
            except (OSError,ValueError) as exc:
                try:
                    if _read_local(self.path,4096)!=saved:
                        raise ValueError('Desktop settings changed.')
                    if original is None:self.path.unlink()
                    else:atomic_text(self.path,original)
                except (OSError,ValueError):
                    raise ValueError('Login change failed. Check desktop and tray settings before the next launch.') from exc
                raise
            return self.state()

def single_instance(config):
    """Hold the lock for the backend lifetime. A second launch asks Qt to show."""
    config=Path(config); config.mkdir(parents=True,exist_ok=True)
    lock=(config/'desktop-instance.lock').open('a+')
    try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close(); atomic_text(config/'desktop-activate',str(time.monotonic_ns())); return None
    return lock
