"""Local synthetic workload. No network, device writes, administrator or browser."""
import pathlib
import tempfile
import time
import resource
import sys
import json
import statistics
import os

with tempfile.TemporaryDirectory() as d:
    os.environ['HOME']=d
    os.environ['XDG_CONFIG_HOME']=d
    sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1] / 'Application Files'))
    from portable import PortableController
    from game_profiles import GameProfiles
    from controller import LiveMonitor
    c=PortableController(demo=True,config=d)
    c.action('startup')
    c.action('external_scan')
    p=GameProfiles(c)
    data=p.state()
    data['profiles']['Game']={**data['profiles']['Default'],'color':'010203'}
    p.save(data)
    monitor=LiveMonitor(c)
    try:
        for workload in ('idle','rapid_poll','switch'):
            start=time.perf_counter();cpu=time.process_time();n=0;reads=0
            latencies=[]
            old=monitor.sample_count
            while time.perf_counter()-start<10:
                before=time.perf_counter()
                if workload=='switch':
                    p.apply('Game' if n%2 else 'Default')
                count=20 if workload=='rapid_poll' else 1
                for _ in range(count):
                    json.dumps(monitor.snapshot())
                    json.dumps(p.state())
                reads+=count
                latencies.append(1000*(time.perf_counter()-before))
                n+=1
                time.sleep(0.5 if workload=='idle' else 0.05)
            dt=time.perf_counter()-start
            print(json.dumps(dict(workload=workload,wall_s=round(dt,2),process_cpu_pct=round(100*(time.process_time()-cpu)/dt,2),peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),monitor_attempts=monitor.sample_count-old,loops=n,reads=reads,median_ms=round(statistics.median(latencies),3))),flush=True)
    finally:
        monitor.close()
        p.close()
