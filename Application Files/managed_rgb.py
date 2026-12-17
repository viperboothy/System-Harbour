"""User-owned OpenRGB process, with explicit detector approval and localhost binding."""
import os
import re
import json
import shutil
import socket
import signal
import select
import subprocess
import time
import tempfile
from pathlib import Path

class PlatformError(ValueError):
    """A Qt startup failure is not evidence of a corrupt AppImage."""

class ManagedRGB:
    def __init__(self, base=None):
        self.base=Path(base or Path.home()/'.local/share/nzxt-rgb-controller')
        self.config=self.base/'openrgb-config'
        self.log=self.base/'openrgb-server.log'
        self.process=None
        self.gui=None
        self.headless_platform=None

    def binary(self):
        local=self.base/'OpenRGB.AppImage'
        if local.is_file() and os.access(local,os.X_OK): return str(local)
        return shutil.which('openrgb')

    def listening(self):
        try:
            with socket.create_connection(('127.0.0.1',6742),timeout=.3): return True
        except OSError: return False

    def running(self):
        return self.process is not None and self.process.poll() is None

    @staticmethod
    def is_nzxt_detector(name):
        return bool(re.search(r'nzxt|kraken|smart.device|hue[ +_\-]*[2+]',name,re.I))

    def detector_config(self):
        path=self.config/'OpenRGB.json'
        try:
            data=json.loads(path.read_text())
            detectors=data['Detectors']['detectors']
        except (OSError,ValueError,KeyError,TypeError):
            raise ValueError('No usable OpenRGB detector catalogue yet. Open the configuration without detection, save and close it.')
        if (not isinstance(detectors,dict) or not detectors or
            any(not isinstance(k,str) or type(v) is not bool for k,v in detectors.items()) or
            not any(self.is_nzxt_detector(k) for k in detectors)):
            raise ValueError('Detector catalogue is incomplete or unrecognised. Open Supported Devices, save and close OpenRGB first.')
        return data,detectors

    def bootstrap_catalogue(self):
        """Generate a catalogue in an isolated namespace; never fall back to a host scan."""
        if self.running() or self.listening() or self.other_running() or (self.gui and self.gui.poll() is None):
            raise ValueError('Close all OpenRGB processes before preparing the detector catalogue.')
        binary=self.binary()
        bwrap=shutil.which('bwrap')
        if not bwrap:
            raise ValueError('Bubblewrap (bwrap) is missing. Hardware-isolated catalogue creation is unavailable; no scan was run.')
        if not binary or not str(binary).lower().endswith('.appimage'):
            raise ValueError('Isolated catalogue creation currently requires the managed OpenRGB AppImage.')
        self.config.mkdir(parents=True,exist_ok=True)
        log_path=self.base/'openrgb-catalogue.log'
        with tempfile.TemporaryDirectory(prefix='catalogue-',dir=self.base) as work:
            # Minimal filesystem; no host /dev, /sys, /run, home, GUI or network.
            cmd=[bwrap,'--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL','--clearenv',
                 '--ro-bind','/usr','/usr','--dev','/dev','--proc','/proc','--tmpfs','/sys','--tmpfs','/run','--tmpfs','/tmp',
                 '--dir','/home','--dir','/home/sandbox','--dir','/etc','--bind',work,'/work',
                 '--ro-bind',str(Path(binary).resolve()),'/OpenRGB.AppImage']
            for name in ('/lib','/lib64','/bin','/sbin'):
                host=Path(name)
                if host.is_symlink(): cmd+=['--symlink',os.readlink(host),name]
                elif host.is_dir(): cmd+=['--ro-bind',name,name]
            for name in ('/etc/ld.so.cache','/etc/fonts','/etc/localtime'):
                if Path(name).exists(): cmd+=['--ro-bind',name,name]
            if Path('/proc/bus').is_dir(): cmd+=['--tmpfs','/proc/bus']
            cmd+=['--setenv','HOME','/home/sandbox','--setenv','PATH','/usr/bin:/bin',
                  '--setenv','XDG_CONFIG_HOME','/work','--setenv','QT_QPA_PLATFORM','offscreen',
                  '--setenv','APPIMAGE_EXTRACT_AND_RUN','1','--chdir','/work',
                  '/OpenRGB.AppImage','--config','/work','--noautoconnect','--list-devices','--loglevel','info']
            try:
                with log_path.open('w') as log:
                    result=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,timeout=90)
            except subprocess.TimeoutExpired:
                raise ValueError('Isolated catalogue generation timed out; no host hardware scan was attempted. See '+log_path.name)
            if result.returncode:
                raise ValueError('Isolated catalogue generation failed; no host scan was attempted. '+log_path.read_text(errors='replace')[-1000:])
            try:
                generated=json.loads((Path(work)/'OpenRGB.json').read_text())['Detectors']['detectors']
            except (OSError,ValueError,KeyError,TypeError):
                raise ValueError('OpenRGB did not generate a catalogue in isolation. See '+log_path.name)
            if (not isinstance(generated,dict) or len(generated)<20 or
                any(not isinstance(k,str) or type(v) is not bool for k,v in generated.items()) or
                not any(self.is_nzxt_detector(k) for k in generated)):
                raise ValueError('Isolated detector catalogue incomplete; no host scan was attempted.')
            path=self.config/'OpenRGB.json'
            if path.exists():
                data=json.loads(path.read_text())
                if not isinstance(data,dict): raise ValueError('Existing OpenRGB configuration is invalid.')
                backup=self.config/('OpenRGB.before-catalogue-'+str(time.time_ns())+'.json')
                shutil.copyfile(path,backup); backup.chmod(0o600)
            else: data={}
            section=data.get('Detectors',{})
            if not isinstance(section,dict): raise ValueError('Existing detector settings are invalid.')
            section['detectors']={k:False for k in generated}
            data['Detectors']=section
            self.atomic_json(path,data)
            self.atomic_json(self.base/'approved-detectors.json',[])
            self.invalidate_verification()
            return f'Detector list ready. {len(generated)} entries created in isolation, all disabled. Select exact compatible RAM/GPU detectors and run Install / repair RGB control. No host hardware scan was run.'

    def approved_detectors(self):
        try:
            data=json.loads((self.base/'approved-detectors.json').read_text())
            return data if isinstance(data,list) and all(isinstance(x,str) for x in data) else []
        except (OSError,ValueError): return []

    def verified_detectors(self):
        """Only a completed, usable SDK scan qualifies for automatic startup."""
        try:
            record=json.loads((self.base/'verified-detectors.json').read_text())
            binary=self.binary()
            st=Path(binary).stat()
            if record.get('binary') != [str(Path(binary).resolve()),st.st_size,st.st_mtime_ns]: return []
            names=record.get('detectors')
            return names if isinstance(names,list) and all(isinstance(x,str) for x in names) else []
        except (OSError,ValueError,TypeError,AttributeError): return []

    def invalidate_verification(self):
        (self.base/'verified-detectors.json').unlink(missing_ok=True)

    def remember_verified(self):
        _,detectors=self.detector_config()
        selected=sorted(k for k,v in detectors.items() if v is True)
        if not selected or selected!=sorted(self.approved_detectors()) or any(self.is_nzxt_detector(k) for k in selected): return False
        binary=self.binary()
        st=Path(binary).stat()
        self.atomic_json(self.base/'verified-detectors.json',{'detectors':selected,'binary':[str(Path(binary).resolve()),st.st_size,st.st_mtime_ns]})
        return True

    @staticmethod
    def atomic_json(path,data):
        fd,tmp=tempfile.mkstemp(prefix='.detectors-',dir=path.parent)
        try:
            with os.fdopen(fd,'w') as f:
                json.dump(data,f,indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            Path(tmp).unlink(missing_ok=True)

    def auto_configure(self,selected):
        # No hardware detection here: edit only the controller's private config.
        if self.running() or self.listening() or self.other_running() or (self.gui and self.gui.poll() is None):
            raise ValueError('Close OpenRGB before changing detector settings.')
        data,detectors=self.detector_config()
        if not isinstance(selected,list) or not selected or len(selected)>64 or any(not isinstance(x,str) for x in selected):
            raise ValueError('Select the exact supported RAM/GPU detector names first. No backend was started.')
        selected=set(selected)
        if any(x not in detectors or self.is_nzxt_detector(x) for x in selected):
            raise ValueError('A selected detector is unknown or belongs to NZXT. No changes were made.')
        self.invalidate_verification()
        path=self.config/'OpenRGB.json'
        backup=self.config/('OpenRGB.before-auto-'+str(time.time_ns())+'.json')
        shutil.copyfile(path,backup); backup.chmod(0o600)
        for name in detectors: detectors[name]=name in selected
        self.atomic_json(path,data)
        self.validate_config()
        self.atomic_json(self.base/'approved-detectors.json',sorted(selected))
        return f'Automatically configured {len(selected)} approved detector(s); all other listed detectors disabled. Backup: {backup.name}'

    def state(self):
        try:
            _,detectors=self.detector_config()
            catalog=sorted(k for k in detectors if not self.is_nzxt_detector(k))
        except ValueError: catalog=[]
        return {'binary':self.binary(), 'managed':self.running(), 'config':str(self.config), 'configured':(self.config/'OpenRGB.json').is_file(), 'detector_catalog':catalog, 'approved_detectors':self.approved_detectors(), 'verified_detectors':self.verified_detectors()}

    def environment(self,binary,gui=False):
        env=os.environ.copy()
        # OpenRGB AppImage builds may ship xcb but not the Wayland QPA plugin.
        # Scope the override to OpenRGB; never change the desktop session.
        if str(binary).lower().endswith('.appimage') or env.get('WAYLAND_DISPLAY') or env.get('QT_QPA_PLATFORM','').startswith('wayland'):
            env['QT_QPA_PLATFORM']='xcb' if gui else (self.headless_platform or ('xcb' if env.get('DISPLAY') else 'offscreen'))
        # AppImage extraction mode works on systems without FUSE (including some SteamOS installs).
        if str(binary).endswith('.AppImage') and not os.access('/dev/fuse',os.R_OK|os.W_OK):
            env['APPIMAGE_EXTRACT_AND_RUN']='1'
        return env

    def flags(self, binary):
        # Probe without detection; if Qt fails, try headless plugins before giving up.
        env=self.environment(binary)
        platforms=list(dict.fromkeys([env.get('QT_QPA_PLATFORM'), 'offscreen','minimal']))
        errors=[]
        for platform in platforms:
            trial=env.copy()
            if platform: trial['QT_QPA_PLATFORM']=platform
            p=subprocess.run([binary,'--nodetect','--noautoconnect','--help'],capture_output=True,text=True,timeout=45,env=trial)
            text=p.stdout+'\n'+p.stderr
            if p.returncode and ('qt.qpa.plugin' in text.lower() or 'could not connect to display' in text.lower()):
                errors.append(str(platform)+': '+text[-650:]); continue
            if p.returncode or not all(flag in text for flag in ('--config','--nodetect','--noautoconnect','--server-host','--server-port','--server','--gui')):
                raise ValueError('OpenRGB cannot run or lacks required command-line options. Check the AppImage, FUSE or use a compatible native installation. '+text[-500:])
            self.headless_platform=platform
            return text
        raise PlatformError('OpenRGB Qt startup failed. Tried: '+ ' | '.join(errors))

    def other_running(self):
        # Do not start a competing backend even when its SDK server is off.
        for entry in Path('/proc').glob('[0-9]*/comm'):
            try:
                if 'openrgb' in entry.read_text().strip().lower():
                    status=(entry.parent/'status').read_text()
                    if not re.search(r'^State:\s+Z',status,re.M): return True
            except OSError: pass
        return False

    @staticmethod
    def is_openrgb_executable(path):
        name=Path(path).name.lower()
        return name=='openrgb' or bool(re.fullmatch(r'openrgb(?:[_-][a-z0-9._-]+)?\.appimage',name))

    def close_other(self):
        """Only verified same-user OpenRGB executables; no broad kill or sudo."""
        if not hasattr(os,'pidfd_open') or not hasattr(signal,'pidfd_send_signal'):
            raise ValueError('Safe automatic process closing is unavailable on this Linux version. Close OpenRGB manually.')
        closed=0
        for entry in Path('/proc').glob('[0-9]*'):
            if not entry.name.isdigit() or int(entry.name)==os.getpid(): continue
            fd=None
            try:
                if entry.stat().st_uid!=os.getuid(): continue
                fd=os.pidfd_open(int(entry.name))
                if entry.stat().st_uid!=os.getuid(): continue
                if not self.is_openrgb_executable(os.readlink(entry/'exe')): continue
                signal.pidfd_send_signal(fd,signal.SIGTERM)
                poll=select.poll(); poll.register(fd,select.POLLIN)
                if not poll.poll(4000):
                    raise ValueError('OpenRGB did not exit after a close request. Close it manually; no forced termination was used.')
                closed+=1
            except (FileNotFoundError,ProcessLookupError,PermissionError): pass
            finally:
                if fd is not None: os.close(fd)
        deadline=time.monotonic()+2
        while (self.listening() or self.other_running()) and time.monotonic()<deadline:
            time.sleep(.1)
        if self.listening() or self.other_running():
            raise ValueError('An OpenRGB process or port 6742 is still active. Close it manually. Unknown or other-user processes were not terminated.')
        return f'Closed {closed} additional OpenRGB process(es).'

    def stop_all(self):
        self.stop()
        if self.gui is not None and self.gui.poll() is None:
            self.gui.terminate()
            try: self.gui.wait(timeout=5)
            except subprocess.TimeoutExpired: raise ValueError('OpenRGB configuration is still open. Close it manually.')
        return self.close_other()

    def configure(self):
        binary=self.binary()
        if not binary: raise ValueError('OpenRGB is missing. Download its official AppImage and use Install / repair RGB backend.')
        if self.listening() or self.running() or self.other_running() or (self.gui and self.gui.poll() is None):
            raise ValueError('Close other OpenRGB windows or stop the managed backend before configuring.')
        self.flags(binary)
        self.config.mkdir(parents=True,exist_ok=True)
        with (self.base/'openrgb-configure.log').open('w') as log:
            self.gui=subprocess.Popen([binary,'--config',str(self.config),'--nodetect','--noautoconnect','--gui'],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env=self.environment(binary,gui=True))
        return 'Configuration window opened without device detection. In Settings → Supported Devices, disable every NZXT detector and enable only supported RAM/GPU detectors you want. Save and close OpenRGB before starting the backend.'

    def validate_config(self):
        p=self.config/'OpenRGB.json'
        try: data=json.loads(p.read_text())
        except (OSError,ValueError): raise ValueError('Open configuration first, save detector settings and close the window.')
        detectors=data.get('Detectors',{}).get('detectors',{}) if isinstance(data,dict) and isinstance(data.get('Detectors'),dict) else {}
        if not isinstance(detectors,dict): raise ValueError('Unrecognised detector configuration. Managed startup blocked; use a manually configured local SDK server instead.')
        nzxt={k:v for k,v in detectors.items() if self.is_nzxt_detector(k)}
        if not nzxt or any(v is not False for v in nzxt.values()):
            raise ValueError('NZXT detectors are not confirmed disabled in the saved configuration. Disable every NZXT detector, save and close configuration.')

    def start(self,approved):
        if self.running(): return 'Managed OpenRGB backend already running.'
        if self.listening(): raise ValueError('An SDK server already listens on port 6742. Use Scan to connect to it, or close it before managed startup.')
        if self.other_running() or (self.gui and self.gui.poll() is None): raise ValueError('Close the existing OpenRGB process before starting the managed backend.')
        if approved is not True: raise ValueError('Confirm detector configuration and hardware compatibility before starting OpenRGB.')
        binary=self.binary()
        if not binary: raise ValueError('OpenRGB missing. Install / repair RGB backend first.')
        self.validate_config()
        self.flags(binary)
        self.base.mkdir(parents=True,exist_ok=True)
        with self.log.open('w') as log:
            self.process=subprocess.Popen([binary,'--config',str(self.config),'--noautoconnect','--server','--server-host','127.0.0.1','--server-port','6742'],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env=self.environment(binary))
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            if self.process.poll() is not None:
                raise ValueError('OpenRGB exited. See '+str(self.log)+'\n'+self.log.read_text(errors='replace')[-1000:])
            if self.listening(): return 'Managed OpenRGB server started on localhost. Scan for RAM/GPU.'
            time.sleep(.25)
        self.stop()
        raise ValueError('OpenRGB did not start listening within 60 seconds. See '+str(self.log))

    def stop(self):
        if self.running():
            self.process.terminate()
            try: self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill(); self.process.wait(timeout=3)
        self.process=None
        return 'Managed backend stopped. Any separately started OpenRGB server was left alone.'
