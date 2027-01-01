"""Isolated, optional SDK helper and setup for the controller."""
import json
import os
import platform
import subprocess
import shutil
import sys
from pathlib import Path
import re
import socket
import time
from controller import ROOT
from managed_rgb import ManagedRGB, PlatformError
from rgb_install import download_image, ensure_bridge, environment_ready
import hardware_inventory as inventory
import ram_access

class ExternalRGB:
    def __init__(self,demo=False):
        self.demo=demo
        self.devices=[]
        self.inventory=None
        self.ram_cache=None
        self.backend_version=None
        self.version_checked=False
        self.setup_status='pending'
        self.scan_attempted=False
        self.rgb_scan_complete=False
        self.message='Select Install / repair RGB control to check, install and start the backend.'
        self.manager=ManagedRGB()
        self.recovery_used=False
        self.stopped_by_user=False
        self.connection_status='Not checked'
        self.venv=Path.home()/'.local/share/nzxt-rgb-controller/openrgb-venv'
    def pending_lighting(self,backend=None):
        """Inventory-only rows for the UI; never enter SDK apply or sync target lists."""
        data=self.inventory or {}; rows=[]
        backend=backend or {}
        approved=set(backend.get('approved_detectors',[]))
        def reason(kind,identified):
            if not identified: return 'Hardware model not identified'
            access=data.get('ram_diagnostics',{}).get('access')
            if kind=='ram' and access and access['supported'] and not access['accessible']:
                return access['message']
            exact=[d['name'] for d in data.get('suggestions',[]) if d.get('kind')==kind and d.get('confidence')=='exact']
            if not exact:
                if kind=='motherboard' and data.get('alternative_backends'): return 'Inventory only — experimental alternative; not verified'
                return 'Inventory only — no verified RGB detector match'
            if not approved.intersection(exact): return 'Matched RGB detector — run automatic setup to approve'
            if not backend.get('managed') and not self.devices: return 'Approved detector — RGB backend not running'
            return 'Approved detector — SDK has not exposed a lighting controller; check diagnostics'
        types={str(d.get('type','')).upper() for d in self.devices if not d.get('nzxt')}
        ram=data.get('ram') or []
        memory_types={'DRAM','RAM','MEMORY'}
        if not types.intersection(memory_types):
            names={r.get('Manufacturer','')+' '+r.get('Part Number','') for r in ram}
            label=' / '.join(sorted(names)) if names else 'RAM'
            rows.append({'name':label,'kind':'RAM','reason':reason('ram',bool(ram))})
        elif inventory.matched_ram_detector(ram,approved):
            ready=sum(1 for d in self.devices if d.get('usable') and not d.get('nzxt')
                      and str(d.get('type','')).upper() in memory_types)
            if ready<len(ram):
                rows.append({'name':'RAM','kind':'RAM','partial':True,
                             'reason':f'{ready} of {len(ram)} RAM lighting controllers available. Check Settings → Lighting.'})
        if 'MOTHERBOARD' not in types:
            board=data.get('motherboard') or {}
            label=' '.join(v for v in (board.get('board_vendor'),board.get('board_name')) if v) or 'Motherboard'
            rows.append({'name':label,'kind':'Motherboard','reason':reason('motherboard',bool(board.get('board_name')))})
        return rows
    def state(self):
        backend=self.manager.state() if not self.demo else {'binary':'Demo','managed':False,'configured':True}
        from hardware_capabilities import lighting_feature
        health=self.connection_health()
        return {'capability':lighting_feature(self.devices,self.setup_status,health,self.rgb_scan_complete),'devices':self.devices,'pending_lighting':self.pending_lighting(backend),'message':self.message,'installed':self.demo or self.bridge_ready(),'inventory':self.inventory,'setup_status':self.setup_status,'automatic_plan':self.automatic_plan() if not self.demo else [],'backend':backend,'backend_version':self.backend_version,'connection_status':health}
    def connection_health(self):
        if self.stopped_by_user: return self.connection_status
        if self.demo: return 'Demo'
        if self.connection_status=='Connected' and self.manager.process is not None and not self.manager.running():
            return 'Managed server exited; reconnect on next lighting request'
        return self.connection_status

    @staticmethod
    def disconnected(message):
        return bool(re.search(r'OpenRGBDisconnected|connection (?:refused|reset|aborted|closed)|broken pipe|Errno (?:111|104|32)',str(message),re.I))

    def bridge_ready(self):
        return environment_ready(self.venv) and (self.venv/'bin/python').is_file()

    def sdk_request(self,python,req):
        if not environment_ready(self.venv):raise ValueError('Finish SDK bridge setup before connecting.')
        p=subprocess.run([str(python),'-IB',str(ROOT/'rgb_sdk.py')],input=json.dumps(req),capture_output=True,text=True,timeout=15)
        if p.returncode!=0: raise ValueError('SDK helper failed. Check the bridge installation.')
        return json.loads(p.stdout.strip().splitlines()[-1])

    def recover_sdk(self,python,req):
        # Never enable detectors, stop another process, or repeatedly restart a failed scan.
        if self.stopped_by_user: raise ValueError('Automatic recovery disabled after a manual stop.')
        m=self.manager
        if m.listening():
            result=self.sdk_request(python,req)
            return result,'Retried SDK connection once. '
        if m.process is None or m.running() or self.recovery_used:
            raise ValueError('No listening SDK server; use manual RGB recovery. No competing process was stopped.')
        self.recovery_used=True
        _,detectors=m.detector_config()
        approved=set(m.approved_detectors())
        if not approved or approved!=set(m.verified_detectors()) or approved!={k for k,v in detectors.items() if v is True} or any(m.is_nzxt_detector(k) for k in approved):
            raise ValueError('Detector approval or verification changed; automatic restart refused.')
        if m.other_running() or (m.gui and m.gui.poll() is None):
            raise ValueError('Another OpenRGB process is running; automatic restart refused.')
        m.validate_config();m.invalidate_verification()
        try:
            m.start(True)
            scan=self.sdk_request(python,{'action':'scan'})
            if not scan.get('ok') or not scan.get('devices') or any(d.get('nzxt') for d in scan['devices']): raise ValueError('Recovery scan unsuccessful or NZXT conflict detected.')
            self.devices=scan['devices']
            if self.missing_kinds(sorted(approved)): raise ValueError('Previously verified devices missing after restart.')
            result=self.sdk_request(python,req)
            if not result.get('ok'): raise ValueError(result.get('message','SDK retry failed'))
            m.remember_verified()
            return result,'Managed server restarted once; approved devices rescanned. '
        except (OSError,ValueError,IndexError,subprocess.TimeoutExpired):
            m.stop();raise

    def check_inventory(self,privileged=False):
        if self.demo:
            return self.report(True,'Demo: hardware inventory simulated.')
        try:
            _,catalogue=self.manager.detector_config()
        except ValueError: catalogue={}
        self.inventory=inventory.collect(catalogue,previous=self.inventory,privileged=privileged,cache_path=self.ram_cache)
        return [dict(ok=True,command='Hardware inventory',output=inventory.summary(self.inventory))]

    def change_ram_access(self, settings):
        # Permission and detector approval are separate. Cancelling either must
        # leave the current SDK process and startup preferences alone.
        if (self.demo or not isinstance(settings,dict) or settings.get('confirmed') is not True
                or settings.get('operation') not in ('install','remove')):
            return self.report(False,'RAM access changes require explicit approval on the real host.')
        self.check_inventory()
        try:
            message=ram_access.request(settings['operation'],self.inventory.get('ram',[]))
            ok=True
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            message='RAM access change incomplete. '+str(error)
            ok=False
        self.message=message
        return [dict(ok=ok,command='RAM access',output=message)]+self.check_inventory()

    def check_backend_version(self):
        if self.demo or self.version_checked: return []
        binary=self.manager.binary()
        if not binary: return []
        self.version_checked=True
        try:
            p=subprocess.run([binary,'--nodetect','--noautoconnect','--version'],capture_output=True,text=True,timeout=25,env=self.manager.environment(binary))
            output=(p.stdout+'\n'+p.stderr).strip()
            match=re.search(r'(?im)^(?:OpenRGB(?:\s+version)?\s*[:v]?\s*|Version:\s*)(\d+\.\d+(?:\.\d+)?[^\s]*)',output)
            if p.returncode==0 and match: self.backend_version=match.group(1)
        except (OSError,subprocess.TimeoutExpired,TypeError): pass
        return [dict(ok=True,command='OpenRGB version (no detection)',output=self.backend_version or 'Version unavailable; installed backend retained. No update or scan attempted.')]

    def automatic_plan(self):
        """Exact hardware matches only, including narrowly mapped RAM models."""
        data=self.inventory or {}
        matches=sorted({d['name'] for d in data.get('suggestions',[]) if d.get('confidence')=='exact' and not self.manager.is_nzxt_detector(d['name'])})
        return matches

    def prepare_automatic(self,approved):
        """Prepare dependencies and identify hardware; never run a live scan here."""
        if approved is not True: return self.report(False,'Automatic setup requires permission to prepare OpenRGB and read the hardware inventory.')
        if self.demo:
            self.inventory={'suggestions':[], 'ram':[]}; return self.pending('Demo: automatic preparation simulated.')
        m=self.manager
        try:
            if not m.running() and (m.listening() or m.other_running() or (m.gui and m.gui.poll() is None)):
                return self.report(False,'Close the other OpenRGB application, then retry. No processes were stopped.')
            self.progress('Preparing the private OpenRGB SDK…')
            ensure_bridge(self.venv,self.progress)
            if not m.binary():
                self.progress('Installing official OpenRGB privately…')
                download_image(m.base,m.flags,self.progress)
            try: m.detector_config()
            except ValueError:
                self.progress('Preparing detector catalogue without hardware access…')
                m.bootstrap_catalogue()
                m.detector_config() # fail closed if preparation did not create a valid catalogue
            self.progress('Identifying GPU, motherboard and RAM…')
            checked=self.check_inventory()
            checked+=self.check_backend_version() if isinstance(self.manager,ManagedRGB) else []
            if not (self.inventory or {}).get('ram'):
                self.progress('Reading RAM model (administrator authentication may be requested)…')
                checked+=self.check_inventory(privileged=True)
            names=self.automatic_plan()
            result=self.pending('Automatic setup prepared. '+('Matched '+str(len(names))+' detector(s); approve the proposed live scan.' if names else 'No exact supported controller matches. Existing lighting is unchanged.')+' No hardware scan has been run.')
            return result+checked
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            return self.report(False,'Automatic setup incomplete: '+str(e))

    def progress(self,message):
        self.message=message

    def missing_kinds(self, detectors):
        data=self.inventory or {}
        kinds={d['kind'] for d in data.get('suggestions',[])
               if d.get('confidence')=='exact' and d['name'] in (detectors or [])}
        types=[str(d.get('type','')).upper() for d in self.devices if d.get('usable') and not d.get('nzxt')]
        kind_types={'gpu':{'GPU'},'motherboard':{'MOTHERBOARD'},'ram':{'DRAM','RAM','MEMORY'}}
        missing={k for k in kinds if not kind_types.get(k,set()).intersection(types)}
        # This matched kit exposes one controller per module. Other kits can share one.
        ram=data.get('ram') or []
        if inventory.matched_ram_detector(ram,detectors or []) and sum(t in kind_types['ram'] for t in types)<len(ram):
            missing.add('ram')
        return sorted(missing)

    def scan_after_start(self, detectors):
        # A listening TCP socket can precede the end of device enumeration.
        # Reconnect to the SDK only; never invoke a second hardware detection.
        result=self.action('external_scan',{})
        for _ in range(3):
            if not self.manager.running() or any(d.get('nzxt') for d in self.devices): break
            if all(r['ok'] for r in result) and not self.missing_kinds(detectors): break
            self.progress('Waiting for OpenRGB device enumeration…')
            time.sleep(2)
            result=self.action('external_scan',{})
        return result

    def recovery_plan(self, selected):
        if not isinstance(selected,list) or len(selected)<2: return []
        # Prefer the previously successful subset; do not re-enable a removed detector.
        verified=self.manager.verified_detectors()
        if isinstance(verified,list) and verified and set(verified)<set(selected):
            return sorted(verified)
        # A GPU-only fallback is part of the explicitly approved combined scan.
        gpu=sorted({d['name'] for d in (self.inventory or {}).get('suggestions',[])
                    if d.get('confidence')=='exact' and d.get('kind')=='gpu' and d['name'] in selected})
        ram=any(d.get('kind')=='ram' and d['name'] in selected for d in (self.inventory or {}).get('suggestions',[]))
        return gpu if ram and gpu and set(gpu)<set(selected) else []

    def recover_partial(self, result, fallback, selected):
        missing=self.missing_kinds(selected)
        if not fallback or (all(r['ok'] for r in result) and not missing): return result
        # Never restart after an unexpected competing NZXT controller.
        if any(d.get('nzxt') for d in self.devices) or any('NZXT' in r.get('output','') and 'detected' in r.get('output','').lower() for r in result): return result
        partial=next((row['reason'] for row in self.pending_lighting({'approved_detectors':selected}) if row.get('partial')), '')
        self.progress('Additional detector failed; restoring previously approved lighting…')
        failure_log=''
        try:
            if isinstance(getattr(self.manager,'base',None),Path):
                log=self.manager.base/'openrgb-server.log'
                if log.is_file():
                    shutil.copyfile(log,self.manager.base/'openrgb-last-failed-scan.log')
                    with log.open('rb') as f:
                        f.seek(max(0,log.stat().st_size-3000)); failure_log=f.read().decode(errors='replace')
            self.manager.stop()
            recovered=self.repair_all(True,False,True,fallback)
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            return result+self.report(False,'Could not restore earlier RGB configuration: '+str(e))
        if not all(r['ok'] for r in recovered) or self.missing_kinds(fallback) or not any(d.get('usable') and not d.get('nzxt') for d in self.devices):
            self.manager.invalidate_verification()
            return result+recovered+self.report(False,'RGB recovery did not expose the expected devices. See diagnostics.')
        # Keep original failure details but report the successful, reduced setup.
        previous=[dict(r,ok=True,pending=True,command='RGB initial attempt: '+r.get('command','OpenRGB')) for r in result]
        if failure_log: previous.append(dict(ok=True,pending=True,command='Initial OpenRGB server log',output=failure_log))
        note='Recovered working RGB: '+', '.join(fallback)+'. Additional detectors were disabled ('+', '.join(sorted(set(selected)-set(fallback)))+'). RAM/motherboard may remain unavailable. Failed scan will not be retried automatically.'
        if partial: note='The initial scan found '+partial+' '+note
        self.setup_status='ready'
        self.message=note
        return previous+recovered+[dict(ok=True,pending=True,command='OpenRGB recovery',output=note)]

    def repair_all(self,approved,auto_close=False,auto_config=False,detectors=None):
        self.scan_attempted=False
        if approved is not True: return self.report(False,'Setup requires your approval.')
        if self.demo:
            return self.action('external_scan',{})
        self.devices=[]
        try:
            if auto_close is True:
                self.progress('Closing existing OpenRGB processes…')
                self.manager.stop_all()
            if not self.manager.running() and (self.manager.listening() or self.manager.other_running() or (self.manager.gui and self.manager.gui.poll() is None)):
                raise ValueError('Close any other OpenRGB process (including the tray icon), then click Install / repair RGB control again. Existing processes are not stopped automatically.')
            self.progress('Checking the SDK bridge…')
            bridge=ensure_bridge(self.venv,self.progress)
            if self.manager.running() and auto_config is True:
                self.manager.stop()
            if self.manager.running():
                self.progress('Verifying the running backend…')
                result=self.action('external_scan',{})
                if all(r['ok'] for r in result) and not any(d['nzxt'] for d in self.devices):
                    return result
                self.manager.stop()
            binary=self.manager.binary()
            if binary:
                self.progress('Checking existing OpenRGB executable…')
                try: self.manager.flags(binary)
                except PlatformError: raise
                except (OSError,ValueError,subprocess.TimeoutExpired): binary=None
            if not binary:
                download_image(self.manager.base,self.manager.flags,self.progress)
            if auto_config is True:
                try: self.manager.detector_config()
                except ValueError:
                    self.progress('Creating detector catalogue in a hardware-isolated sandbox…')
                    message=self.manager.bootstrap_catalogue()
                    return self.report(False,message)
                if not detectors:
                    return self.report(False,'Detector list ready. Select your exact supported RAM/GPU detectors in the controller, then click Install / repair RGB control again. No hardware scan was run.')
                self.progress('Applying approved detectors and disabling all others…')
                self.manager.auto_configure(detectors)
            try: self.manager.validate_config()
            except ValueError:
                if auto_config is True: raise
                try: self.manager.detector_config()
                except ValueError: return self.report(False,self.manager.bootstrap_catalogue())
                self.progress('First-time setup: OpenRGB configuration will open without hardware detection. Disable every NZXT detector; enable only compatible RAM/GPU/motherboard detectors. Save and fully exit OpenRGB (including tray). Setup continues automatically.')
                self.manager.configure()
                try: code=self.manager.gui.wait(timeout=300)
                except subprocess.TimeoutExpired:
                    raise ValueError('Configuration is still open. Save and exit OpenRGB, then click Install / repair RGB control again.')
                if code:
                    log=self.manager.base/'openrgb-configure.log'
                    raise ValueError('OpenRGB configuration closed with an error. '+(log.read_text(errors='replace')[-1000:] if log.is_file() else 'Retry setup in Desktop Mode.'))
                self.manager.validate_config()
            self.progress('Starting the local OpenRGB server…')
            self.manager.invalidate_verification()
            self.scan_attempted=True
            self.manager.start(True)
            self.progress('Checking the SDK and scanning compatible devices…')
            result=self.scan_after_start(detectors) if auto_config is True else self.action('external_scan',{})
            if not all(r['ok'] for r in result) or any(d['nzxt'] for d in self.devices):
                conflict=any(d.get('nzxt') for d in self.devices)
                self.manager.stop(); self.devices=[]
                return self.report(False,'Backend stopped for safety: '+('NZXT devices detected. ' if conflict else 'SDK scan failed. ')+result[-1]['output'])
            n=sum(d['usable'] for d in self.devices)
            if n and auto_config is True and not self.missing_kinds(detectors): self.manager.remember_verified()
            self.setup_status='ready' if n else 'no_devices'
            return self.report(True,bridge+' OpenRGB installed/running; SDK scan complete. '+str(n)+' controllable device(s).'+(' No compatible devices are accessible yet; check model support and Linux USB/I2C permissions.' if not n else ' Select a device to control its lighting.')+'\n'+result[-1]['output'])
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            self.setup_status='error'
            return self.report(False,'RGB setup incomplete: '+str(e))

    def startup(self):
        """Start only a previously approved, unchanged private configuration. No installs."""
        if self.stopped_by_user: return self.pending('Automatic RGB startup skipped after a manual stop.')
        if self.demo: return self.action('external_scan',{})
        m=self.manager
        try:
            if not self.bridge_ready() or not m.binary():
                return self.report(False,'Automatic RGB startup skipped: install/repair RGB control once.')
            if not m.running() and (m.listening() or m.other_running() or (m.gui and m.gui.poll() is None)):
                return self.report(False,'Automatic RGB startup skipped: another OpenRGB process is open. Close it or manually scan an approved existing server.')
            try:
                _,detectors=m.detector_config()
            except ValueError as e:
                if m.running(): raise
                self.progress('Preparing the missing catalogue in a hardware-isolated sandbox…')
                message=m.bootstrap_catalogue()
                return self.report(False,message)
            approved=set(m.approved_detectors())
            enabled={k for k,v in detectors.items() if v is True}
            if not approved and not enabled:
                return self.pending('RGB setup ready: approve the suggested hardware in Settings → Lighting. No hardware scan was run.')
            if not approved or approved!=enabled or any(m.is_nzxt_detector(k) for k in enabled):
                return self.report(False,'Automatic RGB startup skipped: detector configuration changed. Review and approve it again.')
            if set(m.verified_detectors()) != approved:
                return self.pending('RGB startup awaiting a successful manual scan of the approved detectors. No hardware scan was run.')
            m.validate_config()
            # Remove the success marker before scanning: even a hard freeze cannot cause an automatic scan loop.
            m.invalidate_verification()
            message=m.start(True)
            result=self.scan_after_start(sorted(approved))
            if not all(r['ok'] for r in result) or any(d['nzxt'] for d in self.devices):
                m.stop(); self.devices=[]
                return self.report(False,'Automatic RGB startup failed or NZXT was detected; managed backend stopped. '+result[-1]['output'])
            if any(d['usable'] for d in self.devices) and not self.missing_kinds(sorted(approved)):
                m.remember_verified(); self.setup_status='ready'
            else:
                self.setup_status='pending' if self.devices else 'no_devices'
                if self.missing_kinds(sorted(approved)): result+=self.pending('Previously approved devices are missing. Working devices remain available; automatic startup requires a successful setup again.')
            return [dict(ok=True,command='OpenRGB startup',output=message)]+result
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            return self.report(False,'Automatic RGB startup needs attention: '+str(e))

    def pending(self,message):
        self.setup_status='pending'
        self.message=message
        return [dict(ok=True,pending=True,command='OpenRGB SDK',output=message)]

    def diagnostics(self):
        """Read-only diagnostics; never probe I2C, start hardware or elevate privileges."""
        m=self.manager
        lines=['Platform: '+platform.machine()+' / '+platform.release(),
               'OpenRGB executable: '+str(m.binary()), 'SDK bridge Python: '+str(self.venv/'bin/python'),
               'SDK bridge present: '+str(self.bridge_ready()),
               'Managed server running: '+str(m.running()), 'TCP 127.0.0.1:6742 listening: '+str(m.listening()),
               'Qt headless platform: '+str(m.headless_platform),
               'Display environment: DISPLAY='+str(bool(os.environ.get('DISPLAY')))+' WAYLAND_DISPLAY='+str(bool(os.environ.get('WAYLAND_DISPLAY')))]
        if isinstance(m.config,Path):
            config_file=m.config/'OpenRGB.json'
            lines.append('Private configuration: '+str(config_file)+'; exists: '+str(config_file.is_file()))
            try:
                data=json.loads(config_file.read_text())
                if isinstance(data,dict):
                    lines.append('Configuration sections: '+', '.join(sorted(data)))
                    if isinstance(data.get('Detectors'),dict):
                        lines.append('Detector section keys: '+', '.join(sorted(data['Detectors'])))
            except (OSError,ValueError): pass
        try:
            _,detectors=m.detector_config()
            lines.append('Detector catalogue: '+str(len(detectors))+' entries; enabled: '+', '.join(sorted(k for k,v in detectors.items() if v)))
        except ValueError as e: lines.append('Detector configuration: '+str(e))
        buses=sorted(Path('/dev').glob('i2c-*'))
        lines.append('I2C device nodes (permission check only): '+(', '.join(x.name+(' (read/write)' if os.access(x,os.R_OK|os.W_OK) else ' (not read/write)') for x in buses) or 'none'))
        if not self.inventory and shutil.which('lspci'):
            try:
                r=subprocess.run(['lspci','-nn'],capture_output=True,text=True,timeout=5)
                lines.extend(x for x in r.stdout.splitlines() if re.search(r'VGA|3D controller|Display controller|SMBus',x,re.I))
            except (OSError,subprocess.TimeoutExpired): pass
        # Inventory is logged separately by the caller; do not repeat it here.
        for name in ('openrgb-configure.log','openrgb-catalogue.log','openrgb-server.log','openrgb-last-failed-scan.log'):
            log=m.base/name
            try:
                with log.open('rb') as f:
                    f.seek(max(0,log.stat().st_size-5000)); tail=f.read(5000).decode(errors='replace')
                lines.append(name+' (last recorded output, may be from an earlier attempt):\n'+tail)
            except OSError: lines.append(name+': no log yet')
        return '\n'.join(lines)

    def action(self,action,settings):
        if action=='external_ram_access': return self.change_ram_access(settings)
        if action=='external_startup':
            if self.stopped_by_user: return self.startup()
            checked=self.check_inventory() if not self.demo else []
            result=self.startup()
            # Catalogue may have been created during startup; refresh only if it was missing.
            if not self.demo and not (self.inventory or {}).get('suggestions') and any('Detector list ready' in r.get('output','') for r in result):
                checked=self.check_inventory()
            access=(self.inventory or {}).get('ram_diagnostics',{}).get('access')
            if (access and access['supported'] and not access['accessible']
                    and all(row['ok'] for row in result) and 'ram' in self.missing_kinds([ram_access.DETECTOR])):
                self.message=access['message']
                result.append(dict(ok=True,pending=True,command='RAM access',output=self.message))
            return checked+result+self.check_backend_version() if not self.demo else result
        if action=='external_auto_prepare': return self.prepare_automatic(settings.get('approved'))
        if action=='external_inventory': return self.check_inventory()
        if action=='external_ram_admin':
            if settings.get('approved') is not True: return self.report(False,'Administrator RAM read requires approval.')
            return self.check_inventory(privileged=True)
        if action=='external_diagnostics':
            if self.demo: return self.report(True,'Demo: RGB diagnostics simulated.')
            checked=self.check_inventory()
            return self.report(True,self.diagnostics())+checked
        if action=='external_repair_all':
            self.setup_status='pending'
            self.scan_attempted=False
            checked=[]
            if settings.get('automatic') is True and not self.demo:
                # Re-read identifiers, never trust the browser to choose arbitrary detectors.
                if settings.get('approved') is not True or settings.get('auto_config') is not True:
                    return self.report(False,'Automatic scan requires approval and private configuration.')
                checked=self.check_inventory()
                expected=self.automatic_plan()
                selected=settings.get('detectors')
                if not expected or not isinstance(selected,list) or selected!=expected:
                    return self.report(False,'Hardware matches changed or no exact match is available. Prepare automatic setup again. No scan was run.')+checked
                access=self.inventory.get('ram_diagnostics',{}).get('access')
                if settings.get('require_ram_access') is True and (
                        ram_access.DETECTOR not in selected or not access or not access['supported']
                        or not access['accessible'] or access['rule']=='conflict'):
                    return self.report(False,'RAM access or the adapter match changed. Check Settings → Lighting. No scan was run.')+checked
                if ram_access.DETECTOR in selected and access and access['supported'] and not access['accessible']:
                    return self.report(False,access['message']+' No scan was run.')+checked
            if not self.demo and settings.get('approved') is True and settings.get('read_ram') is True and settings.get('automatic') is not True:
                checked=self.check_inventory(privileged=True)
            selected=settings.get('detectors')
            fallback=self.recovery_plan(selected) if not self.demo and settings.get('approved') is True and settings.get('auto_config') is True else []
            result=self.repair_all(settings.get('approved'),settings.get('auto_close'),settings.get('auto_config'),selected)
            if fallback and self.scan_attempted:
                result=self.recover_partial(result,fallback,selected)
            if not all(r['ok'] for r in result): self.setup_status='error'
            if settings.get('automatic') is True and not self.demo and all(r['ok'] for r in result) and not any(r.get('command')=='OpenRGB recovery' for r in result):
                missing=self.missing_kinds(selected)
                if missing:
                    self.manager.invalidate_verification()
                    result+=self.pending('Some approved controllers were missing or incomplete ('+', '.join(missing)+'). Working devices remain available; automatic startup is withheld until all matched categories pass.')
            if not self.demo and settings.get('approved') is True and not checked: checked=self.check_inventory()
            return result+checked
        if action in ('external_stop','external_stop_all'):
            if action=='external_stop_all' and settings.get('approved') is not True:
                return self.report(False,'Closing other OpenRGB instances requires approval.')
            # Block queued startup and lighting requests for this session, even
            # if closing a process fails. Only a successful scan reconnects.
            self.stopped_by_user=True
            self.devices=[]
            self.rgb_scan_complete=False
            try:
                if self.demo: message='Demo: backend stop simulated.'
                elif action=='external_stop_all': message=self.manager.stop_all()
                else: message=self.manager.stop()
            except (OSError,ValueError,subprocess.TimeoutExpired) as e:
                self.connection_status='OpenRGB stop unconfirmed'
                return self.report(False,str(e))
            self.connection_status='Stopped by user'
            self.setup_status='pending'
            return self.report(True,message)
        if action in ('external_configure','external_start'):
            if self.demo:
                if action=='external_start': return self.action('external_scan',{})
                return self.report(True,'Demo: backend action simulated.')
            try:
                if settings.get('auto_close') is True:
                    self.devices=[]
                    self.manager.stop_all()
                if action=='external_configure': return self.report(True,self.manager.configure())
                if not self.bridge_ready(): return self.report(False,'SDK bridge missing. Install / repair RGB backend first.')
                self.devices=[]
                message=self.manager.start(settings.get('approved'))
                result=self.action('external_scan',{})
                return [{'ok':True,'command':'OpenRGB backend','output':message}]+result
            except (OSError,ValueError,subprocess.TimeoutExpired) as e:
                return self.report(False,str(e))
        if action=='external_check':
            if self.demo: return self.report(True,'Demo: SDK connection simulated.')
            python=self.venv/'bin/python'
            if not self.bridge_ready(): return self.report(False,'SDK bridge missing. Select Install / repair SDK bridge.')
            try:
                probe=subprocess.run([str(python),'-IB','-c','from openrgb import OpenRGBClient; from openrgb.utils import RGBColor'],capture_output=True,text=True,timeout=5)
                if probe.returncode: return self.report(False,'SDK bridge import failed. Select Install / repair SDK bridge.')
                with socket.create_connection(('127.0.0.1',6742),timeout=2): pass
                return self.report(True,'SDK bridge imports successfully; TCP port 127.0.0.1:6742 accepts connections. Select Scan other RGB devices to verify the actual SDK protocol and hardware.')
            except ConnectionRefusedError:
                self.devices=[]
                return self.report(False,'SDK bridge available, but OpenRGB server is not listening on 127.0.0.1:6742. Use Configure detectors then Start backend, or connect to an existing configured local server.')
            except (OSError,subprocess.TimeoutExpired) as e:
                return self.report(False,'SDK check failed: '+str(e))
        if action=='external_setup':
            if self.demo: return self.report(True,'Demo: no installation performed.')
            terminal=shutil.which('konsole')
            if not terminal: return self.report(False,'Konsole missing. Run bash '+str(ROOT/'openrgb_setup.sh')+' manually.')
            subprocess.Popen([terminal,'--hold','-e','bash',str(ROOT/'openrgb_setup.sh')],stdin=subprocess.DEVNULL,start_new_session=True)
            return self.report(True,'Installer opened. Confirm in Konsole. When it finishes, configure detectors, then start the backend.')
        if action=='external_scan': self.devices=[]
        if action=='external_apply':
            if self.stopped_by_user: return self.report(False,'Lighting paused after a manual stop. Start or scan OpenRGB to reconnect.')
            row=next((d for d in self.devices if d['key']==settings.get('key') and d['usable']),None)
            if not row or not any(m['name']==settings.get('mode') for m in row['modes']): return self.report(False,'Select a detected device and mode first.')
            if 'led_colors' in settings:
                from rgb_sdk import validate_led_colours
                try:
                    validate_led_colours(row,settings['mode'],settings['led_colors'])
                except ValueError as e:
                    return self.report(False,str(e))
            if 'brightness' in settings and (type(settings['brightness']) is not int or not 1<=settings['brightness']<=100 or
                    not any(m['name']==settings['mode'] and m.get('brightness') for m in row['modes'])):
                return self.report(False,'Native brightness unavailable. Check the selected mode.')
            if not re.fullmatch(r'[0-9a-fA-F]{6}',str(settings.get('color',''))): return self.report(False,'Invalid colour.')
            if any(d['nzxt'] for d in self.devices): return self.report(False,'Disable NZXT detectors in OpenRGB before using this panel.')
        if self.demo:
            if action=='external_scan':
                self.stopped_by_user=False
                self.rgb_scan_complete=True
                self.connection_status='Demo'
                self.devices=[{'key':n,'name':name,'type':typ,'location':'Simulated','nzxt':False,'usable':True,'reason':'Demo','modes':[{'name':'Static','color':True},{'name':'Off','color':False}]} for n,name,typ in [('ram1','Demo RGB RAM 1','DRAM'),('ram2','Demo RGB RAM 2','DRAM'),('gpu','Demo GPU','GPU')]]
                for d in self.devices[:2]: d['modes'] += [{'name':'Rainbow','color':False},{'name':'Breathing','color':True}]
                self.devices[0]['led_count']=8
                self.devices[0]['modes'].append({'name':'Direct','color':True,'per_led':True})
                self.devices[-1]['modes'] += [{'name':n,'color':False} for n in ('Rainbow Wave','Runway','Spectrum Cycle')]
            return self.report(True,'Demo: '+('three devices found.' if action=='external_scan' else 'lighting simulated.'))
        python=self.venv/'bin/python'
        if not self.bridge_ready(): return self.report(False,'SDK bridge missing. Select Install SDK bridge.')
        try:
            req={'action':'scan'} if action=='external_scan' else {'action':'apply',**{k:settings[k] for k in ('key','mode','color','brightness','led_colors') if k in settings}}
            recovery=''
            try: result=self.sdk_request(python,req)
            except (OSError,ValueError) as e:
                if not self.disconnected(e): raise
                result={'ok':False,'message':str(e)}
            if not result.get('ok') and action=='external_apply' and self.disconnected(result.get('message','')):
                self.connection_status='Reconnecting'
                result,recovery=self.recover_sdk(python,req)
            if result.get('ok'):
                self.connection_status='Connected'
                self.devices=result['devices']
                msg=recovery+result['message']
                if action=='external_scan':
                    self.stopped_by_user=False
                    self.rgb_scan_complete=True
                    for d in self.devices:
                        msg+='\n'+d['name']+' | '+d['type']+' | '+d.get('location','')+' | '+d.get('reason','')+' | LEDs: '+str(d.get('led_count','unknown'))+' | SDK modes: '+(', '.join(m['name']+' ('+m['color_mode']+')' for m in d.get('reported_modes',[])) or 'none')
                    for pending in self.pending_lighting(self.manager.state()):
                        if pending.get('partial'):
                            msg+='\n'+pending['reason']
                            continue
                        msg+='\nNo '+pending['kind']+' lighting controller exposed by SDK: '+pending['name']+' — '+pending['reason']
                if any(d['nzxt'] for d in self.devices): msg+=' NZXT detected in OpenRGB: disable its NZXT detectors and restart before applying external RGB.'
                return self.report(True,msg)
            self.devices=[]
            message=result.get('message','SDK connection failed')
            self.connection_status='SDK request failed: '+message
            if 'Connection refused' in message or 'Errno 111' in message:
                return self.report(False,'OpenRGB SDK server is not listening on 127.0.0.1:6742. Use Configure detectors then Start backend. A separately configured local server also works.')
            return self.report(False,message+' — check SDK server at 127.0.0.1:6742 and bridge installation.')
        except (OSError,ValueError,IndexError,subprocess.TimeoutExpired) as e:
            self.devices=[]
            self.connection_status='SDK unavailable: '+str(e)
            return self.report(False,self.connection_status)
    def report(self,ok,message):
        self.message=message
        if not ok: self.setup_status='error'
        return [{'ok':ok,'command':'OpenRGB SDK','output':message}]
