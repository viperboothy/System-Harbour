"""Small read-only Linux host sampler; no external processes or hardware writes."""
import threading
import time
from pathlib import Path

class HostSampler:
    def __init__(self, proc=Path('/proc')):
        self.proc=Path(proc); self.previous=None; self.lock=threading.Lock()

    def sample(self, demo=False):
        out={'timestamp':time.time(),'cpu_percent':None,'memory_used':None,'memory_total':None,'swap_used':None,'swap_total':None}
        if demo:
            return dict(out,cpu_percent=12.0,memory_used=8*1024**3,memory_total=32*1024**3,swap_used=0,swap_total=4*1024**3)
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
                    if key in ('MemTotal','MemAvailable','SwapTotal','SwapFree'):
                        bits=rest.split()
                        if len(bits)!=2 or bits[1]!='kB': raise ValueError('Unexpected memory unit')
                        values[key]=int(bits[0])*1024
                        if len(values)==4: break
                if 'SwapTotal' in values and 0<=values.get('SwapFree',-1)<=values['SwapTotal']:
                    out.update(swap_used=values['SwapTotal']-values['SwapFree'],swap_total=values['SwapTotal'])
                total=values['MemTotal']; available=values['MemAvailable']
                if 0<=available<=total and total>0:
                    out.update(memory_used=total-available,memory_total=total)
            except (OSError,ValueError,KeyError,IndexError): pass
        return out

HOST=HostSampler()


def save_session_report(config, data, demo=False):
    """Persist a user-requested bounded report in a private, fixed local directory."""
    import json, os, tempfile
    if (not isinstance(data,dict) or type(data.get('schema')) is not int or data['schema']!=1 or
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
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        Path(name).unlink(missing_ok=True); raise
    return Path(name)


class SnapshotReader:
    """One read-only worker per source, shared across browser windows.

    Callers can time out independently. Slow or superseded work cannot be
    published to a newer generation. Never used to authorise hardware writes.
    """
    def __init__(self, read, clock, reuse=0.9, timeout=8):
        self.read=read
        self.clock=clock
        self.reuse=reuse
        self.timeout=timeout
        self.ready=threading.Condition()
        self.closed=False
        self.generation=0
        self.pending=False
        self.value=None
        self.started=None
        self.sequence=0
        self.thread=threading.Thread(target=self._loop,name='host-telemetry',daemon=True)
        self.thread.start()

    def _loop(self):
        while True:
            with self.ready:
                self.ready.wait_for(lambda:self.closed or self.pending)
                if self.closed:
                    return
                generation=self.generation
            started=self.clock()
            try:
                sample=self.read()
            except Exception:
                # Optional driver and inventory readers may disappear on resume.
                sample=None
            with self.ready:
                if generation==self.generation and not self.closed:
                    self.started=started
                    self.value=sample if 0<=self.clock()-started<self.timeout else None
                    self.sequence+=1
                    self.pending=False
                    self.ready.notify_all()

    def snapshot(self, *, fresh=False):
        from copy import deepcopy
        with self.ready:
            if self.closed:
                return None
            age=self.clock()-self.started if self.started is not None else None
            if fresh or self.value is None or not 0<=age<self.reuse:
                generation,sequence=self.generation,self.sequence
                self.pending=True
                self.ready.notify_all()
                if not self.ready.wait_for(lambda:self.closed or self.sequence!=sequence or
                                           self.generation!=generation,timeout=self.timeout):
                    return None
                if self.closed or self.generation!=generation or self.value is None:
                    return None
            age=self.clock()-self.started
            if not 0<=age<self.timeout:
                return None
            return dict(deepcopy(self.value),sample_age_ms=round(1000*age),sample_id=self.sequence)

    def invalidate(self):
        with self.ready:
            self.generation+=1
            self.value=None
            self.pending=False
            self.ready.notify_all()

    def close(self):
        with self.ready:
            self.closed=True
            self.value=None
            self.ready.notify_all()
        self.thread.join(timeout=1)
