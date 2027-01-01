"""Local synthetic backend measurements. No network, hardware control, administrator or GUI."""
import time

START=time.perf_counter()

import argparse
import json
import math
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace


def memory():
    """Backend process only, KiB as reported by Linux."""
    try:
        data=Path('/proc/self/smaps_rollup').read_text().splitlines()
        return {line.split(':')[0]:int(line.split()[1]) for line in data
                if line.startswith(('Pss:','Rss:'))}
    except (OSError,ValueError,IndexError):
        return {}


def _pss():
    amount=memory().get('Pss')
    return amount if type(amount) is int and amount>=0 else None


def _has_values(row,keys):
    if not isinstance(row,dict):return False
    values=[row[k] for k in keys if k in row]
    return bool(values) and all(type(v) in (int,float) and v>=0 and math.isfinite(v) for v in values)


def usable_host(data):
    if not isinstance(data,dict) or data.get('stale') or data.get('busy'):return False
    cards=data.get('gpus')
    return isinstance(cards,list) and any(_has_values(card,('rpm','utilization','power')) for card in cards)


def usable_cooler(data):
    if not isinstance(data,dict) or data.get('stale') or data.get('busy'):return False
    rows=data.get('readings')
    cooler=rows.get('nzxt-kraken') if isinstance(rows,dict) else None
    return (isinstance(cooler,dict) and cooler.get('ok') is True and
            _has_values(cooler.get('values'),('pump','fan','liquid')))


def phase(name,duration,trial,controller,profiles,monitor,reader,stamps):
    # Preserve the beta.44 fixture for idle, rapid_poll and switch comparisons.
    delay={'idle':.5,'rapid_poll':.05,'switch':.05,'dashboard':1,'hidden_poll':1}[name]
    latencies=[]
    reads=host_reads=0
    first=_pss()
    known_library=None
    old=monitor.sample_count
    start=time.perf_counter()
    cpu=time.process_time()
    while time.perf_counter()-start<duration:
        before=time.perf_counter()
        if name=='switch':
            result=profiles.apply('Game' if len(latencies)%2 else 'Default')
            if not result['ok']:raise RuntimeError('Demo profile switch failed.')
        count=20 if name=='rapid_poll' else 1
        for _ in range(count):
            json.dumps(monitor.snapshot())
            # The hidden UI retains USB sampling. The host overview runs at
            # most every three seconds at the default refresh setting.
            if name=='dashboard' or (name=='hidden_poll' and len(latencies)%3==0):
                host_reads+=1
                data=reader.snapshot()
                if not usable_host(data):
                    raise RuntimeError('Missing simulated host sample.')
                current=profiles.state(known_library=known_library)
                known_library=current['library_revision']
                data.update(profiles=current,connected_sensors=profiles.connections(),
                            connection_status=controller.external.connection_health(),
                            monitor_samples=monitor.sample_count,demo=True)
                json.dumps(data)
            elif name!='hidden_poll':
                json.dumps(profiles.state())
        reads+=count
        now=time.perf_counter()
        latencies.append(1000*(now-before))
        time.sleep(min(delay,max(0,duration-(now-start))))
    dt=time.perf_counter()-start
    used=time.process_time()-cpu
    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    attempts=monitor.sample_count-old
    all_stamps=stamps.copy()
    if (any(type(s) not in (int,float) or not math.isfinite(s) for s in all_stamps)
            or any(b<=a for a,b in zip(all_stamps,all_stamps[1:]))):
        raise ValueError('Invalid simulated sample times.')
    samples=[s for s in all_stamps if start<=s<start+dt]
    prior=next((s for s in reversed(all_stamps) if s<start),None)
    boundary_gap=samples[0]-prior if samples and prior is not None else None
    intervals=[b-a for a,b in zip(samples,samples[1:])]
    end=_pss()
    growth=end-first if end is not None and first is not None else None
    return dict(trial=trial,workload=name,demo=True,renderer=False,usb_measured=False,
                wall_s=round(dt,3),process_cpu_pct=round(100*used/dt,3),
                peak_mib=round(peak/1024,2),pss_kib=end,pss_change_kib=growth,
                monitor_samples=len(samples),sampling='simulated' if intervals and len(samples)==attempts else 'inconclusive',
                monitor_attempts=attempts,loops=len(latencies),reads=reads,host_reads=host_reads,
                median_ms=round(statistics.median(latencies),3),max_ms=round(max(latencies),3),
                boundary_interval_s=round(boundary_gap,4) if boundary_gap is not None else None,
                median_interval_s=round(statistics.median(intervals),4) if intervals else None,
                max_interval_s=round(max(intervals),4) if intervals else None)


def run(trial,seconds,include_hidden=False):
    with tempfile.TemporaryDirectory(prefix='harbour-performance-') as d:
        for key in ('HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME','XDG_RUNTIME_DIR'):
            os.environ[key]=d
        for key in ('DISPLAY','WAYLAND_DISPLAY','DBUS_SESSION_BUS_ADDRESS'):
            os.environ.pop(key,None)
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Application Files'))
        from portable import PortableController
        from game_profiles import GameProfiles
        from controller import LiveMonitor,host_readings,monitoring_clock
        from system_monitor import SnapshotReader
        from reliability import VERSION

        stamps=[]
        ready=threading.Event()
        class MeasuredDemo(PortableController):
            def live_readings(self):
                started=time.perf_counter()
                result=super().live_readings()
                # The monitor counts attempts. Only usable samples establish cadence.
                if usable_cooler(result):
                    stamps.append(started)
                    ready.set()
                return result

        c=MeasuredDemo(demo=True,config=d)
        c.action('startup')
        c.action('external_scan')
        monitor=LiveMonitor(c)
        p=GameProfiles(c,monitor.snapshot)
        server=SimpleNamespace(controller=c,monitor=monitor,profiles=p)
        reader=SnapshotReader(lambda:host_readings(server),monitoring_clock)
        try:
            if not usable_host(reader.snapshot()) or not ready.wait(5):
                raise RuntimeError('The simulated backend failed to supply initial readings.')
            print(json.dumps(dict(trial=trial,workload='startup',backend_ready_s=round(time.perf_counter()-START,4),
                                  version=VERSION,python=sys.version.split()[0],demo=True,renderer=False,
                                  usb_measured=False)),flush=True)
            data=p.state()
            data['profiles']['Game']={**data['profiles']['Default'],'color':'010203'}
            p.save(data)
            workloads=['idle','rapid_poll','switch','dashboard']
            if include_hidden:workloads.append('hidden_poll')
            for name in workloads:
                print(json.dumps(phase(name,seconds,trial,c,p,monitor,reader,stamps)),flush=True)
        finally:
            reader.close()
            monitor.close()
            p.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds',type=float,default=10,help='Duration per phase, in seconds')
    parser.add_argument('--repeat',type=int,default=1,help='Separate processes with new temporary homes')
    parser.add_argument('--include-hidden',action='store_true',help='Also model default hidden-window requests without a renderer')
    parser.add_argument('--trial',type=int,help=argparse.SUPPRESS)
    options=parser.parse_args()
    if not 1<=options.seconds<=3600 or not 1<=options.repeat<=30:
        parser.error('Choose 1–3600 seconds and 1–30 runs.')
    if options.trial is not None or options.repeat==1:
        run(options.trial or 1,options.seconds,options.include_hidden)
    else:
        for trial in range(1,options.repeat+1):
            subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),
                            '--trial',str(trial),'--seconds',str(options.seconds),
                            *(['--include-hidden'] if options.include_hidden else [])],check=True)


if __name__=='__main__':
    main()
