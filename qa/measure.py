"""Reference-PC performance measurements. Never starts the app, a game or a hardware test.

tree reads only the specified user's processes and their descendants. frames
accepts paired lists of frame times in milliseconds. Output excludes identifiers,
process names, file paths and raw frame data. See Application Files/BETA_TESTING.md.
"""
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import time


def _finite(value):
    try:return type(value) in (int,float) and math.isfinite(value)
    except OverflowError:return False


def _counter(value):
    return type(value) is int and value>=0 and _finite(value)


def _root_pids(roots):
    try:pids=tuple(roots)
    except TypeError:raise ValueError('Choose a running application process.') from None
    if not pids or any(not _counter(pid) or pid==0 for pid in pids):
        raise ValueError('Choose a running application process.')
    return pids


def task_ticks(raw):
    # Field 2 is enclosed in parentheses and can itself include spaces or ')'.
    head,separator,end=raw.rpartition(b') ')
    rest=end.split()  # rest[0] is field 3 (state)
    if not separator or b'(' not in head or len(rest)<20:raise ValueError('Invalid process counters.')
    fields=(head.split(b' ',1)[0],rest[11],rest[12],rest[19])
    if not all(field.isdigit() for field in fields):raise ValueError('Invalid process counters.')
    pid,user,system,started=map(int,fields)
    if pid<=0:raise ValueError('Invalid process counters.')
    return (pid,started),user+system


def pss_kib(raw):
    amount=None
    for line in raw.splitlines():
        fields=line.split()
        if not fields or fields[0]!=b'Pss:':continue
        if amount is not None or len(fields)!=3 or fields[2]!=b'kB' or not fields[1].isdigit():
            raise ValueError('Invalid proportional memory.')
        amount=int(fields[1])
    if amount is None:raise ValueError('Proportional memory unavailable.')
    return amount


def snapshot(roots,proc=Path('/proc')):
    """Follow only selected trees. An unreadable branch cannot count as zero."""
    roots=_root_pids(roots)
    queue=list(roots)
    visited=set()
    ticks={}
    memory=0
    issues=0
    while queue:
        pid=queue.pop()
        if pid in visited:continue
        if pid<=0 or len(visited)>=4096:raise ValueError('Unexpected process tree size.')
        visited.add(pid)
        base=proc/str(pid)
        try:
            if base.stat().st_uid!=os.getuid():
                raise ValueError('Process is outside this user account.')
            identity,value=task_ticks((base/'stat').read_bytes())
            if identity[0]!=pid:raise ValueError('Process identity changed.')
            tasks=[p for p in (base/'task').iterdir() if p.name.isdecimal()]
            if not tasks:raise ValueError('Task list unavailable.')
            for task in tasks:
                queue.extend(int(v) for v in (task/'children').read_bytes().split())
            try:amount=pss_kib((base/'smaps_rollup').read_bytes())
            except (OSError,ValueError):amount=None
            if task_ticks((base/'stat').read_bytes())[0]!=identity:
                raise ValueError('Process identity changed.')
        except (OSError,ValueError):
            if pid in roots:raise ValueError('A selected process exited or its counters are unreadable.') from None
            issues+=1
            continue
        ticks[identity]=value
        if amount is None:memory=None
        elif memory is not None:memory+=amount
    return ticks,None if issues else memory,issues


class Window:
    """Aggregate deltas for surviving processes. Flag churn and missing observations."""
    def __init__(self,roots,hz):
        if not _finite(hz) or hz<=0:raise ValueError('Clock tick rate unavailable.')
        self.hz=hz
        self.roots=set(_root_pids(roots))
        self.previous=None
        self.start=None
        self.ticks=0
        self.changes=0
        self.incomplete=0
        self.unreadable=0
        self.memory=[]
        self.counts=[]

    def add(self,when,current,pss,unreadable):
        if not _finite(when):raise ValueError('Invalid sample time.')
        if not _counter(unreadable) or pss is not None and not _counter(pss):
            raise ValueError('Invalid memory or branch count.')
        if not isinstance(current,dict):raise ValueError('Invalid process counters.')
        pids=set()
        for key,value in current.items():
            if (not isinstance(key,tuple) or len(key)!=2 or not _counter(key[0]) or key[0]==0
                    or key[0] in pids or not _counter(key[1]) or not _counter(value)):
                raise ValueError('Invalid process counters.')
            pids.add(key[0])
        if not self.roots<=pids:raise ValueError('A selected process is missing from the sample.')
        if self.previous is None:self.start=when
        else:
            if when<=self.last or not _finite(when-self.start):raise ValueError('Measurement clock changed.')
            if {k for k in current if k[0] in self.roots} != {k for k in self.previous if k[0] in self.roots}:
                raise ValueError('A selected process changed identity. Start a new trial.')
            # Validate the whole observation before committing any deltas.
            gained=0
            for identity in self.previous.keys()&current.keys():
                delta=current[identity]-self.previous[identity]
                if delta<0:raise ValueError('Process counters moved backwards.')
                gained+=delta
            self.ticks+=gained
            if self.previous.keys()!=current.keys():self.changes+=1
        self.last=when
        self.previous=current.copy()
        if pss is None:self.incomplete+=1
        else:self.memory.append(pss)
        self.unreadable+=unreadable
        self.counts.append(len(current))

    def result(self):
        if len(self.counts)<2:raise ValueError('At least two samples are required.')
        seconds=self.last-self.start
        if round(seconds,3)==0:raise ValueError('The sampling window has no measurable duration.')
        measured=round(100*self.ticks/self.hz/seconds,4)
        if not math.isfinite(measured):raise ValueError('Invalid CPU measurement.')
        consistent=not self.changes and not self.unreadable
        complete=not self.incomplete and consistent
        mb=lambda kib:round(kib*1024/1e6,3)
        return dict(seconds=round(seconds,3),samples=len(self.counts),min_processes=min(self.counts),
            max_processes=max(self.counts),membership_changes=self.changes,unreadable_branches=self.unreadable,
            incomplete_pss_samples=self.incomplete,cpu_percent_one_core=measured if consistent else None,
            matched_cpu_percent_one_core=measured,median_pss_mb=mb(statistics.median(self.memory)) if complete else None,
            peak_pss_mb=mb(max(self.memory)) if complete else None,
            growth_pss_mb=mb(self.memory[-1]-self.memory[0]) if complete else None)


def measure(roots,seconds,interval):
    roots=_root_pids(roots)
    if not _finite(seconds) or not _finite(interval) or not 1<=interval<=seconds<=72*3600:
        raise ValueError('Use a 1–259200 second window with a 1 second or longer interval within that window.')
    window=Window(roots,os.sysconf('SC_CLK_TCK'))
    start=time.monotonic()
    deadline=start+seconds
    wake=start
    while True:
        data=snapshot(roots)
        now=time.monotonic()
        window.add(now,*data)
        if now>=deadline:break
        # Skip missed deadlines when gathering counters takes longer than expected.
        wake=min(deadline,start+(math.floor((now-start)/interval)+1)*interval)
        time.sleep(max(0,wake-now))
    return window.result()


def frame_summary(lines):
    times=[]
    for index,line in enumerate(lines):
        if not isinstance(line,str):raise ValueError('Expected one frame time in milliseconds per line.')
        value=line.strip()
        if index==0 and value=='frame_ms':continue
        if not value or not value.isascii() or '_' in value:raise ValueError('Review invalid or missing frame data.')
        if len(value)>32 or len(times)>=2_000_000:raise ValueError('Frame series exceeds its limit.')
        try:ms=float(value)
        except ValueError:raise ValueError('Expected one frame time in milliseconds per line.') from None
        if not math.isfinite(ms) or not 0<ms<=60000:raise ValueError('Review invalid or missing frame data.')
        times.append(ms)
    if not times:raise ValueError('Frame series is empty.')
    times.sort()
    elapsed=math.fsum(times)/1000
    if elapsed<=0 or not math.isfinite(len(times)/elapsed) or round(elapsed,5)==0:
        raise ValueError('Frame series has no measurable duration.')
    return dict(frames=len(times),seconds=round(elapsed,5),average_fps=round(len(times)/elapsed,6),
                median_ms=round(statistics.median(times),4),p95_ms=times[math.ceil(.95*len(times))-1],
                p99_ms=times[math.ceil(.99*len(times))-1],max_ms=times[-1])


def frame_file(path):
    if not path.is_file() or path.stat().st_size>64*1024*1024:raise ValueError('Choose a local frame-time file up to 64 MiB.')
    with path.open(encoding='utf-8-sig') as stream:return frame_summary(stream)


def paired(pairs):
    results=[]
    seen=set()
    for path_a,path_b in pairs:
        for path in (path_a,path_b):
            info=path.stat()
            key=(info.st_dev,info.st_ino)
            if key in seen:raise ValueError('Each run needs a separate frame-time file.')
            seen.add(key)
        off,on=frame_file(path_a),frame_file(path_b)
        impact=100*(off['average_fps']-on['average_fps'])/off['average_fps']
        results.append(dict(app_off=off,app_on=on,impact_pct=round(impact,5)))
    if not results:raise ValueError('Provide at least one paired trial.')
    impacts=[r['impact_pct'] for r in results]
    unequal=[i for i,r in enumerate(results,1) if r['app_off']['seconds']!=r['app_on']['seconds']]
    # The count alone cannot establish comparable scenes, hardware or settings.
    return dict(pairs=results,mean_impact_pct=round(statistics.fmean(impacts),5),
                median_impact_pct=statistics.median(impacts),worst_impact_pct=max(impacts),
                repeated=len(results)>=3,unequal_duration_pairs=unequal,
                comparison='inconclusive' if unequal or len(results)<3 else 'review required')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='operation',required=True)
    tree=commands.add_parser('tree',help='Sample a running app and its children')
    tree.add_argument('--pid',type=int,action='append',required=True,help='Root PID, repeat for separate app-owned processes')
    tree.add_argument('--seconds',type=float,default=60)
    tree.add_argument('--interval',type=float,default=2)
    tree.add_argument('--phase',choices=['startup','idle','minimised','switching','gaming','soak'],required=True)
    frames=commands.add_parser('frames',help='Compare matched off/on runs using the same factory cooling')
    frames.add_argument('--pair',type=Path,metavar=('OFF','ON'),nargs=2,action='append',required=True)
    args=parser.parse_args()
    try:
        if args.operation=='tree':report=dict(phase=args.phase,**measure(args.pid,args.seconds,args.interval))
        else:report=paired(args.pair)
        print(json.dumps(report,allow_nan=False))
    except (OSError,UnicodeError):
        parser.error('Cannot read the selected local data. Check access and process lifetime.')
    except (ValueError,OverflowError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
