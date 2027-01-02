"""Install and update under fresh temporary homes. Never starts live controllers.

Use 'python3 qa/upgrade.py COMMIT [--from-revision REV]'. Supply --published
for an actual public release, only after auditing the matching commit. Compare
every downloaded member to a local git archive before running the demo probe.
Use "python3 -B qa/upgrade.py --matrix" for the offline 2.0 working-tree
fixtures. Version substitutions only occur inside memory-backed test ZIPs.
If loopback is unavailable, --matrix --offline-files exercises the same
file transactions without starting an HTTP server. This cannot verify launch.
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

if __package__:
    from . import package_check
else:
    import package_check

ROOT=Path(__file__).resolve().parents[1]
NAMES=('Application Files','Install System Harbour.desktop','Run System Harbour.desktop')
def archive(rev):
    return subprocess.check_output(['git','archive','--format=zip',rev,'--',*NAMES],cwd=ROOT)


def later_baseline(version):
    """Exercise proposed writer boundaries without implying unpublished releases exist."""
    original=archive('v1.9.0-beta.44')
    target=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as src,zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as out:
        for entry in src.infolist():
            data=src.read(entry)
            if entry.filename in {NAMES[0]+'/'+name for name in package_check.VERSION_FILES}:
                data=data.replace(b'1.9.0-beta.44',version.encode())
            out.writestr(entry,data)
    payload=target.getvalue()
    package_check.verify(payload,'v'+version,legacy_preflight=True)
    return payload
def install(payload,home,env,*,folder='src',driver_path=None):
    src=home/folder
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        assert z.testzip() is None
        assert all('test_' not in p and not p.startswith('/') and '..' not in Path(p).parts for p in z.namelist())
        z.extractall(src)
    command=['bash',str(src/NAMES[0]/'install.sh')]
    if driver_path:command.append(str(driver_path))
    subprocess.run(command,env=env,cwd=home,check=True,stdout=subprocess.DEVNULL)
    return home/'.local/share/nzxt-rgb-controller'
def run(home,dest,env,code,*args):
    # Old in-app updaters create files using the active user's umask.
    subprocess.run([sys.executable,'-EsB','-c',code,*args],cwd=dest,env=env,timeout=100,check=True,umask=0o077)
def check(old,payload,version,published,previous=None,*,launch=True,manual=False):
    with tempfile.TemporaryDirectory(prefix='harbour-upgrade-') as tmp:
        home=Path(tmp)
        env=dict(HOME=tmp,PATH=os.defpath,LANG='C.UTF-8')
        if old and previous is None:
            previous=archive(old)
        driver_path=None
        if manual:
            driver_path=home/'custom driver'
            driver_path.write_text('#!/bin/sh\nexit 99\n')
            driver_path.chmod(0o700)
        dest=install(previous or payload,home,env,driver_path=driver_path)
        launcher=home/'.local/bin/nzxt-rgb-controller'
        cli=home/'.local/bin/system-harbour-maintenance'
        entry=home/'.local/share/applications/nzxt-rgb-controller.desktop'
        def launchers():
            assert all(p.is_file() and os.access(p,os.X_OK) for p in (launcher,cli))
            assert 'Name=System Harbour' in entry.read_text() and str(launcher) in entry.read_text()
            assert 'controller.py' in launcher.read_text() and 'maintenance.py' in cli.read_text()
        launchers()
        config=home/'.config/nzxt-rgb-controller'
        sample=config/'game-profiles.json'
        picture=base64.b64encode((home/'src'/NAMES[0]/'samples/lcd-test.png').read_bytes()).decode()
        record=dict(device='Demo display',mime='image/png',
                    settings=dict(mode='static',image=picture,image_rotation=0,optimise_gif=False,simple_gif=False))
        display=dict(device='Demo display',brightness=0,record=record)
        fixture=json.dumps({'profiles':{'Default':{'effect':'fixed','color':'abcdef','brightness':0,'off':True,'display':display}},
                            'games':{'24':'Default'},'applications':{'exe:/fixture/game':'Default'},'enabled':False,'desktop':'Default'})
        sample.write_text(fixture)
        sample.chmod(0o600)
        graphic=config/'lcd-display.json'
        graphic.write_text(json.dumps(record))
        graphic.chmod(0o600)
        driver=dest/'liquidctl-envs/current'
        if not old or old in ('v1.9.0-beta.44','1.9.0-beta.45','1.9.0-beta.46','1.9.0-beta.47',
                              '1.9.0-rc.1','1.9.0','2.0.0-beta.1','2.0.0-beta.2','2.0.0-rc.1'):
            driver.parent.mkdir()
            driver.write_text('build-fixture1')
            driver.chmod(0o600)
        keep_driver=driver.exists()
        def retained():
            if keep_driver:
                assert driver.read_text()=='build-fixture1' and driver.stat().st_mode & 0o777==0o600
            assert json.loads(graphic.read_text())==record and sample.read_text()==fixture
            for f in (sample,graphic):
                assert not f.is_symlink() and f.stat().st_mode & 0o777==0o600
        if manual:
            import shlex
            assert old
            if not published and package_check.github_releases.requires_publisher(version):
                run(home,dest,env,LEGACY_DISCOVERY,version)
            assert install(payload,home,env,folder='upgrade')==dest
            assert shlex.split(launcher.read_text().splitlines()[-1])[-3:]==['--cli',str(driver_path),'$@']
        elif old:
            package=home/'expected.zip'
            package.write_bytes(payload)
            run(home,dest,env,UPGRADE,version,str(package),'online' if published else 'offline',
                'launch' if launch else 'files')
        retained()
        launchers()
        run(home,dest,env,PROBE,version,'launch' if launch else 'files')
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            installed=[p for p in dest.iterdir() if p.is_file()]
            assert len(installed)==39
            for p in installed:
                assert p.read_bytes()==z.read('Application Files/'+p.name),p.name
                expected=0o600 if old and not manual else 0o644
                assert not p.is_symlink() and p.stat().st_mode & 0o777==expected,p.name
        if old:
            snapshot,=(config/'app-rollbacks').glob('snapshot-*')
            run(home,dest,env,'import maintenance as m,sys;d,c,*_=m.paths();m.rollback(d,c,sys.argv[1])',snapshot.name)
            with zipfile.ZipFile(io.BytesIO(previous)) as z:
                for p in installed:
                    if p.name!='maintenance.py':assert p.read_bytes()==z.read('Application Files/'+p.name)
        # The fixture has no active services or installed privileged helper.
        run(home,dest,env,UNINSTALL)
        retained()
        assert not (dest/'controller.py').exists() and not launcher.exists() and not entry.exists()
        assert cli.is_file()
        install(payload,home,env,folder='reinstall')
        retained()
        launchers()
        run(home,dest,env,'import app_updates as a,sys;assert a.VERSION==sys.argv[1]',version)
        print((old or 'Clean install'),'manual' if manual else '', '->',version,'OK, 39 files,',
              'demo launch,' if launch else 'launch NOT TESTED,','profile, graphic and modes retained,',
              'rollback,' if old else '', 'uninstall and reinstall',flush=True)
LEGACY_DISCOVERY="""
# Use the previously installed, unmodified updater. Only the release list
# transport is substituted. No legacy ZIP may be offered for a 2.x tag.
import json,sys
from unittest.mock import patch
import app_updates as a, github_releases as g
target=sys.argv[1]
tag='v'+target
base='System_Harbour_SteamOS_'+tag+'.signed.zip'
assert g.is_newer(target,a.VERSION)
assets=[dict(name=name,state='uploaded',size=10,digest='sha256:'+'a'*64) for name in (base,base+'.sig')]
feed=[dict(tag_name=tag,draft=False,prerelease='-' in target,assets=assets)]
with patch.object(g,'_read',return_value=json.dumps(feed).encode()) as transport:
    if hasattr(g,'verify_publisher'):
        assert a.VERSION=='2.0.0-beta.1' and target=='2.0.0-beta.2'
        offer=g.check_release(a.VERSION)
        assert offer.get('blocked') and not offer['available'] and 'No trusted publisher' in offer['message']
    else:
        try:g.check_release(a.VERSION)
        except ValueError as error:
            assert tag in str(error) and 'not ready' in str(error)
        else:raise AssertionError('Older client must refuse a signature-only release.')
    transport.assert_called_once_with(g._RELEASES,g._METADATA_LIMIT)
print('Installed',a.VERSION,'refused unsupported',tag,'before download.',flush=True)
"""
UNINSTALL='''
import maintenance as m
from unittest.mock import patch
with patch.object(m,'require_revoked_gpu') as revoked:
    m.uninstall(*m.paths())
    revoked.assert_called_once()
'''
PROBE="""
import app_updates as a, sys
from pathlib import Path
assert a.VERSION==sys.argv[1]
if sys.argv[2]=='launch':
    assert a.probe_startup(Path.cwd(),a.VERSION)
import json, reliability as r
from game_profiles import GameProfiles
cfg=a.installed_paths()[1]
data=GameProfiles.validate(json.loads((cfg/'game-profiles.json').read_text()))
if hasattr(r,'WorkspaceSettings'):
    workspace=r.WorkspaceSettings(cfg,True)
    assert not workspace.warning
    workspace.change(dict(operation='settings_save',section='dashboard',revision=0,
                          value=dict(r.dashboard_defaults(),view='compact')))
backup=r.write_backup(cfg,True,data,{})
r.stage_backup(cfg,True,json.loads(backup.read_text()))
r.apply_pending(cfg,True)
restored=GameProfiles.validate(json.loads((cfg/'demo-game-profiles.json').read_text()))
assert restored['profiles']['Default']['brightness']==0 and not restored['enabled']
assert restored['profiles']['Default']['display']==data['profiles']['Default']['display']
assert restored['profiles']['Default']['off'] and restored['games']=={'24':'Default'}
assert restored['applications']=={'exe:/fixture/game':'Default'}
if hasattr(r,'WorkspaceSettings'):
    assert r.WorkspaceSettings(cfg,True).data['dashboard']['view']=='compact'
    assert not (cfg/'workspace.json').exists()
"""
UPGRADE="""
from pathlib import Path
import contextlib, inspect, io, sys, zipfile, hashlib
from types import SimpleNamespace as N
from unittest.mock import patch
import app_updates as a, github_releases as g, gpu_cooling as gpu
version,path,mode,probe=sys.argv[1:]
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
    elif '-' not in version and hasattr(a,'preferences'):
        call('save_preferences',automatic=False,channel='stable')
    actual=call('check')
    assert actual['version']==version,actual.get('version')
    args=dict(version=version,sha256=actual['sha256'])
    assert call('download',**args)['ready']
    assert members(u.payload)==members(payload)
    assert call('install',confirmed=True,**args)['restarting']
    options={'verify_launch':probe=='launch'} if 'verify_launch' in inspect.signature(u.finish).parameters else {}
    assert u.finish(s,**options)=='installed'
    print(mode,a.VERSION,'->',version,'SHA-256',actual['sha256'])
"""


def published_signed_archive(version,local):
    """Use the trusted checkout before any digest-only client or installer runs."""
    releases=package_check.github_releases
    offer=releases.check_release('0.0.0','beta' if '-' in version else 'stable')
    if (offer.get('available') is not True or offer.get('version')!=version or
            offer.get('publisher_required') is not True or not releases.requires_publisher(version)):
        raise ValueError('Expected a signed, published release matching the chosen revision.')
    payload=releases.download_release(offer)
    package_check.verify(payload,'v'+version)
    def members(data):
        with zipfile.ZipFile(io.BytesIO(data)) as source:
            return {p.filename:source.read(p) for p in source.infolist() if not p.is_dir()}
    if members(payload)!=members(local):
        raise ValueError('Public ZIP differs from the chosen revision.')
    return payload


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('commit',nargs='?')
    parser.add_argument('--matrix',action='store_true')
    parser.add_argument('--offline-files',action='store_true',help='Matrix only. Omit the loopback startup probe.')
    parser.add_argument('--from-revision',action='append')
    parser.add_argument('--published',action='store_true')
    options=parser.parse_args()
    if not __debug__:parser.error('Enable Python assertions for upgrade verification.')
    if options.offline_files and not options.matrix:parser.error('--offline-files requires --matrix')
    if options.matrix:
        if options.commit or options.published or options.from_revision:
            parser.error('--matrix is offline and uses the working tree only')
        beta=package_check.working_archive('2.0.0-beta.1')
        rc=package_check.working_archive('2.0.0-rc.1')
        stable=package_check.working_archive('2.0.0')
        launch=not options.offline_files
        if not launch:print('FILE CHECKS ONLY. Demo launch and restart not tested.',flush=True)
        print('Offline fixtures substitute the transport. No publisher is authenticated.',flush=True)
        for previous in [None,'fd48c6d','v1.9.0-beta.39','v1.9.0-beta.43','v1.9.0-beta.44']:
            check(previous,beta,'2.0.0-beta.1',False,launch=launch)
            if previous:
                check(previous,beta,'2.0.0-beta.1',False,launch=launch,manual=True)
        print('Synthetic later 1.9 versions use the beta.44 code and writer layout.',flush=True)
        for previous in ['1.9.0-beta.45','1.9.0-beta.46','1.9.0-beta.47','1.9.0-rc.1','1.9.0']:
            prior=later_baseline(previous)
            check(previous,beta,'2.0.0-beta.1',False,prior,launch=launch)
            check(previous,beta,'2.0.0-beta.1',False,prior,launch=launch,manual=True)
        patch=package_check.working_archive('2.0.0-beta.2')
        # Use the published reader, including its original one-version trust policy.
        original=archive('v2.0.0-beta.1')
        check('2.0.0-beta.1',patch,'2.0.0-beta.2',False,original,launch=launch)
        check('2.0.0-beta.1',patch,'2.0.0-beta.2',False,original,launch=launch,manual=True)
        check('2.0.0-beta.2',stable,'2.0.0',False,patch,launch=launch)
        check('2.0.0-beta.1',stable,'2.0.0',False,beta,launch=launch)
        check('2.0.0-rc.1',stable,'2.0.0',False,rc,launch=launch)
        sys.exit(0)
    if not options.commit:
        parser.error('Supply a commit or --matrix')
    buf=archive(options.commit)
    import re
    with zipfile.ZipFile(io.BytesIO(buf)) as z:
        target=re.search(r'VERSION\s*=\s*["\x27]([^"\x27]+)',z.read('Application Files/cooler_adapters.py').decode())[1]
    signed=options.published and int(target.split('.')[0])>=2
    if signed:buf=published_signed_archive(target,buf)
    for previous in [None]+(options.from_revision or ['fd48c6d','5582154']):
        prior=archive(previous) if previous else None
        manual=False
        if signed and prior:
            with zipfile.ZipFile(io.BytesIO(prior)) as z:
                manual=b'def verify_publisher(' not in z.read('Application Files/github_releases.py')
        check(previous,buf,target,options.published,prior,manual=manual)
