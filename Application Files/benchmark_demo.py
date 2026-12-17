#!/usr/bin/env python3
"""Isolated backend-only demo benchmark; no physical hardware or real configuration."""
import argparse,json,os,statistics,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path

def run(samples=30):
    with tempfile.TemporaryDirectory() as tmp:
        env={**os.environ,'HOME':tmp,'XDG_CONFIG_HOME':tmp,'XDG_DATA_HOME':tmp}
        start=time.perf_counter()
        p=subprocess.Popen([sys.executable,str(Path(__file__).with_name('controller.py')),'--demo','--no-browser'],env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        try:
            import select
            if not select.select([p.stdout],[],[],20)[0]: raise RuntimeError('Demo startup timed out.')
            line=p.stdout.readline().strip();url,token=line.split('http://',1)[1].split('/#');base='http://'+url
            headers={'X-Controller-Token':token}
            def get(route):
                with urllib.request.urlopen(urllib.request.Request(base+route,headers=headers),timeout=5) as r: return json.load(r)
            get('/api/state'); startup=(time.perf_counter()-start)*1000
            get('/api/gpu')
            times=[]
            for _ in range(samples):
                t=time.perf_counter();get('/api/live');times.append((time.perf_counter()-t)*1000);time.sleep(.05)
            time.sleep(1.05)
            resource=get('/api/gpu')['backend_usage']
            return {'mode':'isolated demo; backend only','samples':samples,'startup_ms':round(startup,2),'live_median_ms':round(statistics.median(times),3),'live_p95_ms':round(sorted(times)[max(0,int(.95*len(times)+.999)-1)],3),'backend_usage':resource,'note':'Not a native SteamOS, Qt, physical sensor or gaming benchmark.'}
        finally:
            p.terminate()
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait()
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--samples',type=int,default=30);a=parser.parse_args()
    if not 2<=a.samples<=200:parser.error('Choose 2–200 samples.')
    print(json.dumps(run(a.samples),indent=2))
