"""Small read-only Linux host sampler; no external processes or hardware writes."""
import threading
import time
from pathlib import Path

class HostSampler:
    def __init__(self, proc=Path('/proc')):
        self.proc=Path(proc); self.previous=None; self.lock=threading.Lock()

    def sample(self, demo=False):
        out={'timestamp':time.time(),'cpu_percent':None,'memory_used':None,'memory_total':None}
        if demo:
            return dict(out,cpu_percent=12.0,memory_used=8*1024**3,memory_total=32*1024**3)
        with self.lock:
            try:
                with (self.proc/'stat').open() as stream:
                    fields=stream.readline().split()
                if fields[0]!='cpu' or len(fields)<5: raise ValueError('CPU counters missing')
                values=[int(v) for v in fields[1:9]] # exclude guest counters already in user/nice
                total=sum(values); idle=sum(values[3:5]); prev=self.previous
                self.previous=(total,idle)
                if prev and total>prev[0] and 0<=idle-prev[1]<=total-prev[0]:
                    out['cpu_percent']=round(100*(1-(idle-prev[1])/(total-prev[0])),1)
            except (OSError,ValueError,IndexError): self.previous=None
            try:
                values={}
                for line in (self.proc/'meminfo').read_text().splitlines():
                    key,_,rest=line.partition(':')
                    if key in ('MemTotal','MemAvailable'):
                        bits=rest.split()
                        if len(bits)!=2 or bits[1]!='kB': raise ValueError('Unexpected memory unit')
                        values[key]=int(bits[0])*1024
                        if len(values)==2: break
                total=values['MemTotal']; available=values['MemAvailable']
                if 0<=available<=total and total>0:
                    out.update(memory_used=total-available,memory_total=total)
            except (OSError,ValueError,KeyError,IndexError): pass
        return out

HOST=HostSampler()


def save_session_report(config, data, demo=False):
    """Persist a user-requested bounded report in a private, fixed local directory."""
    import json, os, tempfile
    if (not isinstance(data,dict) or data.get('schema')!=1 or
            not isinstance(data.get('samples'),list) or len(data['samples'])>2400 or
            not isinstance(data.get('events'),list) or len(data['events'])>500 or
            not isinstance(data.get('statistics'),dict) or type(data.get('demo')) is not bool or data['demo']!=bool(demo)):
        raise ValueError('Invalid session report.')
    try: payload=json.dumps(data,allow_nan=False,indent=2)+'\n'
    except (TypeError,ValueError,RecursionError): raise ValueError('Invalid report data.') from None
    if len(payload.encode('utf-8'))>6*1024*1024: raise ValueError('Session report too large.')
    folder=Path(config)/('demo-session-reports' if demo else 'session-reports')
    if Path(config).is_symlink() or folder.is_symlink():
        raise ValueError('The private session report directory cannot be a symbolic link.')
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='system-harbour-session-',suffix='.json',dir=folder)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: f.write(payload)
    except BaseException:
        Path(name).unlink(missing_ok=True); raise
    return Path(name)
