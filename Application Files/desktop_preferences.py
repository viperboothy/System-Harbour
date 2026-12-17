"""Per-user XDG desktop autostart and optional Qt tray preferences."""
import fcntl
import json
import os
from pathlib import Path
import tempfile
import time

DEFAULTS = {'login': False, 'tray': False, 'start_hidden': False}
MARKER = 'X-NZXT-Controller-Managed=true'

def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.nzxt-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)

def load(path):
    try:
        data=json.loads(path.read_text())
        return {k:data[k] if type(data.get(k)) is bool else v for k,v in DEFAULTS.items()}
    except (OSError, ValueError, AttributeError, TypeError): return DEFAULTS.copy()

def desktop_exec(path):
    # Desktop Entry value escaping, then Exec argument escaping; % is a field code.
    arg=str(path).replace('%','%%')
    arg='"'+''.join('\\'+c if c in '\\"`$' else c for c in arg)+'"'
    return arg.replace('\\','\\\\')

class DesktopPreferences:
    def __init__(self, config, demo=False, launcher=None, autostart=None):
        self.path=Path(config)/('demo-desktop.json' if demo else 'desktop.json')
        self.demo=demo
        self.launcher=Path(launcher or Path.home()/'.local/bin/nzxt-rgb-controller')
        self.entry=Path(autostart or Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'autostart'/'nzxt-rgb-controller.desktop')
    def state(self):
        data=load(self.path)
        if not self.demo:
            try: data['login']=MARKER in self.entry.read_text().splitlines()
            except OSError: data['login']=False
        return data
    def save(self, data):
        if not isinstance(data,dict) or set(data)!=set(DEFAULTS) or any(type(v) is not bool for v in data.values()): raise ValueError('Invalid desktop preferences.')
        data=dict(data)
        if not data['tray']: data['start_hidden']=False
        if not self.demo:
            if self.entry.is_symlink(): raise ValueError('Existing autostart entry is a symlink; not changing it.')
            if self.entry.exists() and MARKER not in self.entry.read_text().splitlines(): raise ValueError('Existing autostart entry belongs to another configuration; not changing it.')
            if data['login']:
                if not self.launcher.is_file() or not os.access(self.launcher,os.X_OK): raise ValueError('Install the controller before enabling desktop login startup.')
                atomic_text(self.entry,'[Desktop Entry]\nType=Application\nName=System Harbour\nExec='+desktop_exec(self.launcher)+' --login\nTerminal=false\n'+MARKER+'\n')
            else: self.entry.unlink(missing_ok=True)
        atomic_text(self.path,json.dumps(data,indent=2)+'\n')
        return self.state()

def single_instance(config):
    """Hold the lock for the backend lifetime. A second launch asks Qt to show."""
    config=Path(config); config.mkdir(parents=True,exist_ok=True)
    lock=(config/'desktop-instance.lock').open('a+')
    try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close(); atomic_text(config/'desktop-activate',str(time.monotonic_ns())); return None
    return lock
