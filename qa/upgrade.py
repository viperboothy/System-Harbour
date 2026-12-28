"""Install and update under fresh temporary homes. Never starts live controllers.

Use 'python3 qa/upgrade.py COMMIT [--from-revision REV]'. Supply --published
for an actual public release, only after auditing the matching commit. Compare
every downloaded member to a local git archive before running the demo probe.
"""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
NAMES=('Application Files','Install System Harbour.desktop','Run System Harbour.desktop')
def archive(rev):
    return subprocess.check_output(['git','archive','--format=zip',rev,'--',*NAMES],cwd=ROOT)
def install(payload,home,env):
    src=home/'src'
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        assert z.testzip() is None
        assert all('test_' not in p and not p.startswith('/') and '..' not in Path(p).parts for p in z.namelist())
        z.extractall(src)
    subprocess.run(['bash',str(src/NAMES[0]/'install.sh')],env=env,cwd=home,check=True,stdout=subprocess.DEVNULL)
    return home/'.local/share/nzxt-rgb-controller'
def run(home,dest,env,code,*args):
    subprocess.run([sys.executable,'-EsB','-c',code,*args],cwd=dest,env=env,timeout=100,check=True)
def check(old,payload,version,published):
    with tempfile.TemporaryDirectory(prefix='harbour-upgrade-') as tmp:
        home=Path(tmp)
        env=dict(HOME=tmp,PATH=os.defpath,LANG='C.UTF-8')
        dest=install(archive(old) if old else payload,home,env)
        config=home/'.config/nzxt-rgb-controller'
        sample=config/'game-profiles.json'
        picture=base64.b64encode((home/'src'/NAMES[0]/'samples/lcd-test.png').read_bytes()).decode()
        record=dict(device='Demo display',mime='image/png',
                    settings=dict(mode='static',image=picture,image_rotation=0,optimise_gif=False,simple_gif=False))
        display=dict(device='Demo display',brightness=0,record=record)
        fixture=json.dumps({'profiles':{'Default':{'effect':'fixed','color':'abcdef','brightness':0,'off':True,'display':display}},
                            'games':{},'enabled':False,'desktop':'Default'})
        sample.write_text(fixture)
        sample.chmod(0o600)
        graphic=config/'lcd-display.json'
        graphic.write_text(json.dumps(record))
        graphic.chmod(0o600)
        def retained():
            assert json.loads(graphic.read_text())==record and sample.read_text()==fixture
            for f in (sample,graphic):
                assert not f.is_symlink() and f.stat().st_mode & 0o777==0o600
        if old:
            package=home/'expected.zip'
            package.write_bytes(payload)
            run(home,dest,env,UPGRADE,version,str(package),'online' if published else 'offline')
        retained()
        run(home,dest,env,PROBE,version)
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            installed=[p for p in dest.iterdir() if p.is_file()]
            assert len(installed)==39
            for p in installed: assert p.read_bytes()==z.read('Application Files/'+p.name),p.name
        if old:
            snapshot,=(config/'app-rollbacks').glob('snapshot-*')
            run(home,dest,env,'import maintenance as m,sys;d,c,*_=m.paths();m.rollback(d,c,sys.argv[1])',snapshot.name)
            with zipfile.ZipFile(io.BytesIO(archive(old))) as z:
                for p in installed:
                    if p.name!='maintenance.py':assert p.read_bytes()==z.read('Application Files/'+p.name)
        run(home,dest,env,'import maintenance as m;m.uninstall(*m.paths())')
        retained()
        assert not (dest/'controller.py').exists()
        print((old or 'Clean install'),'->',version,'OK, 39 files, demo launch, profile, graphic and modes retained,',
              'rollback,' if old else '', 'uninstall')
PROBE="""
import app_updates as a, sys
from pathlib import Path
assert a.VERSION==sys.argv[1]
assert a.probe_startup(Path.cwd(),a.VERSION)
import json, reliability as r
from game_profiles import GameProfiles
cfg=a.installed_paths()[1]
data=GameProfiles.validate(json.loads((cfg/'game-profiles.json').read_text()))
backup=r.write_backup(cfg,True,data,{})
r.stage_backup(cfg,True,json.loads(backup.read_text()))
r.apply_pending(cfg,True)
restored=GameProfiles.validate(json.loads((cfg/'demo-game-profiles.json').read_text()))
assert restored['profiles']['Default']['brightness']==0 and not restored['enabled']
assert restored['profiles']['Default']['display']==data['profiles']['Default']['display']
"""
UPGRADE="""
from pathlib import Path
import contextlib, inspect, io, sys, zipfile, hashlib
from types import SimpleNamespace as N
from unittest.mock import patch
import app_updates as a, github_releases as g, gpu_cooling as gpu
version,path,mode=sys.argv[1:]
payload=Path(path).read_bytes()
def members(buf):
    with zipfile.ZipFile(io.BytesIO(buf)) as z:
        return {name:z.read(name) for name in z.namelist()}
offer=dict(available=True,version=version,tag='v'+version,size=len(payload),sha256=hashlib.sha256(payload).hexdigest())
u=a.Updates()
s=N(controller=N(config=a.installed_paths()[1],demo=False,startup_done=True,external_startup_done=True,
                 pending_actions=0,radiator_boost=N(active=False,recovery_ok=None)),
    profiles=N(thread=None),monitor=N(thread=None))
def call(op,**kw):
    assert u.enter()
    try:return u.handle(s,dict(operation=op,**kw))
    finally:u.leave()
with contextlib.ExitStack() as st:
    st.enter_context(patch.object(gpu,'systemwide_state',return_value='inactive'))
    if mode=='offline':
        st.enter_context(patch.object(g,'check_release',return_value=offer))
        st.enter_context(patch.object(g,'download_release',return_value=payload))
    actual=call('check')
    assert actual['version']==version,actual.get('version')
    args=dict(version=version,sha256=actual['sha256'])
    assert call('download',**args)['ready']
    assert members(u.payload)==members(payload)
    assert call('install',confirmed=True,**args)['restarting']
    options={'verify_launch':True} if 'verify_launch' in inspect.signature(u.finish).parameters else {}
    assert u.finish(s,**options)=='installed'
    print(mode,a.VERSION,'->',version,'SHA-256',actual['sha256'])
"""
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('commit')
    parser.add_argument('--from-revision',action='append')
    parser.add_argument('--published',action='store_true')
    options=parser.parse_args()
    buf=archive(options.commit)
    import re
    with zipfile.ZipFile(io.BytesIO(buf)) as z:
        target=re.search(r'VERSION\s*=\s*["\x27]([^"\x27]+)',z.read('Application Files/cooler_adapters.py').decode())[1]
    for previous in [None]+(options.from_revision or ['fd48c6d','5582154']):
        check(previous,buf,target,options.published)
