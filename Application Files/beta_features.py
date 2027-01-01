"""Bounded, opt-in lighting experiments. No fan/pump commands or extra sensor reads."""
import math
import re
import threading
import time

SENSORS = ('cpu', 'gpuCore', 'gpuHotspot', 'gpuMemory', 'liquid')


DEFAULT_COLOURS = ('448dff', '39cf85', 'e7c746', 'f18c37', 'e64343')


def default_stops(sensor):
    points = (20,25,30,35,40) if sensor == 'liquid' else (25,40,55,70,85)
    return [{'temperature':t,'colour':c} for t,c in zip(points,DEFAULT_COLOURS)]


def validate_stops(stops):
    if not isinstance(stops,list) or not 2 <= len(stops) <= 8:
        raise ValueError('Choose 2–8 colour stops.')
    result=[]
    for stop in stops:
        if not isinstance(stop,dict) or set(stop)!={'temperature','colour'}:
            raise ValueError('Invalid colour stop.')
        t,c=stop['temperature'],stop['colour']
        if type(t) is not int or not 0<=t<=125 or not isinstance(c,str) or not re.fullmatch(r'[0-9a-fA-F]{6}',c) or (result and t<=result[-1]['temperature']):
            raise ValueError('Colour stops require increasing whole temperatures (0–125°C) and valid colours.')
        result.append({'temperature':t,'colour':c.lower()})
    return result


def validate_thermal_rules(rules):
    # Stored configurations are data only, never permission to run hardware.
    if not isinstance(rules,list) or len(rules)>16: raise ValueError('Choose up to 16 RGB targets.')
    out=[];seen=set()
    for rule in rules:
        if not isinstance(rule,dict) or set(rule)-{'target','sensor','brightness','stops','transition'}: raise ValueError('Invalid lighting rule.')
        key,sensor,brightness=rule.get('target'),rule.get('sensor'),rule.get('brightness')
        if not isinstance(key,str) or not 5<=len(key)<=512 or not key.startswith(('sdk:','nzxt:')) or any(ord(c)<32 or ord(c)==127 for c in key) or key in seen: raise ValueError('Invalid or duplicate lighting target.')
        if sensor not in SENSORS or type(brightness) is not int or not 10<=brightness<=100: raise ValueError('Invalid sensor or brightness.')
        transition=rule.get('transition','step')
        if transition not in ('step','blend'): raise ValueError('Invalid transition.')
        stops=validate_stops(rule['stops']) if 'stops' in rule else default_stops(sensor)
        out.append({'target':key,'sensor':sensor,'brightness':brightness,'stops':stops,'transition':transition});seen.add(key)
    return out


def thermal_colour(sensor, temperature, brightness, stops=None, transition='step'):
    if sensor not in SENSORS or type(temperature) not in (int, float) or not math.isfinite(temperature) or not 0 <= temperature <= 125:
        raise ValueError('Select an available temperature sensor.')
    if type(brightness) is not int or not 10 <= brightness <= 100:
        raise ValueError('Lighting brightness must be 10–100%.')
    stops=default_stops(sensor) if stops is None else validate_stops(stops)
    if transition not in ('step','blend'): raise ValueError('Invalid transition.')
    lower=stops[0]; upper=None
    for stop in stops[1:]:
        if temperature<stop['temperature']: upper=stop; break
        lower=stop
    ratio=0 if transition=='step' or upper is None else max(0,(temperature-lower['temperature'])/(upper['temperature']-lower['temperature']))
    a=lower['colour']; b=upper['colour'] if upper else a
    return ''.join(f'{math.floor((int(a[i:i+2],16)*(1-ratio)+int(b[i:i+2],16)*ratio)*brightness/100+0.5):02x}' for i in (0,2,4))


def lighting_targets(controller):
    """Only detected initialized NZXT ports and usable static-colour SDK devices."""
    from portable import master_sdk_mode
    rows={}
    with controller.lock:
        name=controller.selected.get('nzxt-rgb')
        if controller.initialized and name and not controller.override:
            channels=controller.rgb_targets()
            for channel in ([c for c in channels if c!='sync'] or channels):
                key='nzxt:'+name+':'+channel
                rows[key]={'id':key,'label':name+' · '+channel,'kind':'nzxt','name':name,'channel':channel}
    with controller.external_lock:
        devices=controller.external.devices
        if not any(d.get('nzxt') for d in devices):
            for d in devices:
                mode=master_sdk_mode(d,'fixed',False)
                if d.get('usable') and mode and isinstance(d.get('key'),str) and sum(x.get('key')==d['key'] for x in devices)==1:
                    key='sdk:'+d['key']
                    rows[key]={'id':key,'label':d['name']+' · '+str(d.get('location','')),'kind':'sdk','key':d['key'],'name':d['name'],'location':d.get('location'),'mode':mode['name']}
    return rows


def apply_lighting_targets(controller, targets, colour):
    """Revalidate exact target descriptors; never fall back to system-wide lighting."""
    from controller import build_command
    with controller.sync_lock:
        # A temperature session supersedes stale profile and temporary commands.
        if getattr(controller,'lights',None):
            controller.lights.reset()
        available=lighting_targets(controller)
        if any(available.get(t['id'])!=t for t in targets): return False
        for t in targets:
            if t['kind']=='nzxt':
                with controller.lock:
                    if not controller.initialized or controller.selected.get('nzxt-rgb')!=t['name'] or t['channel'] not in controller.rgb_targets(): return False
                    result=controller.run(build_command({'target':t['channel'],'effect':'fixed','colors':[colour]}))
                    if not result.get('ok'): return False
            else:
                with controller.external_lock:
                    devices=controller.external.devices
                    matches=[d for d in devices if d.get('key')==t['key']]
                    if len(matches)!=1 or any(d.get('nzxt') for d in devices): return False
                    d=matches[0]
                    if not d.get('usable') or d.get('name')!=t['name'] or d.get('location')!=t['location'] or not any(m.get('name')==t['mode'] and m.get('color') for m in d.get('modes',[])): return False
                    result=controller.external.action('external_apply',{'key':t['key'],'mode':t['mode'],'color':colour})
                    if not result or not all(r.get('ok') for r in result): return False
        return True


class ThermalLighting:
    """Bounded request-driven session, with independent source and brightness per target."""
    def __init__(self, clock=time.monotonic, wall=time.time):
        self.clock=clock; self.wall=wall; self.lock=threading.RLock(); self.until=0; self.status='Stopped'; self.rules=[]; self.last_sample=0

    def stop(self, reason='Stopped; last colours retained. Apply a profile to restore lighting.'):
        with self.lock:
            self.until=0; self.status=reason
            return self.state()

    def state(self):
        with self.lock:
            if self.until and (self.clock()>=self.until or self.clock()-self.last_sample>15):
                self.until=0; self.status='Session expired or sensor updates stopped; last colours retained.'
            first=self.rules[0] if self.rules else {}
            return {'active':bool(self.until),'message':self.status,'sensor':first.get('sensor'),'colour':first.get('colour'),
                    'selected':[r['target']['id'] for r in self.rules],
                    'rules':[{'target':r['target']['id'],'sensor':r['sensor'],'brightness':r['brightness'],'stops':r['stops'],'transition':r['transition'],'colour':r['colour']} for r in self.rules]}

    def request(self, data, profiles, controller):
        if not isinstance(data,dict): raise ValueError('Invalid lighting request.')
        op=data.get('operation')
        with profiles.apply_lock, self.lock:
            if op=='stop': return self.stop()
            if op=='status': return {**self.state(),'targets':list(lighting_targets(controller).values())}
            if profiles.state()['enabled']: return self.stop('Disable automatic profile switching before starting temperature lighting.')
            if op=='start':
                if data.get('confirmed') is not True: raise ValueError('Explicit session confirmation required.')
                if self.state()['active']: raise ValueError('Stop the current temperature lighting session first.')
                rules=data.get('rules')
                if rules is None:  # beta.2 request compatibility
                    ids=data.get('targets')
                    if not isinstance(ids,list): raise ValueError('Choose supported RGB targets.')
                    rules=[{'target':k,'sensor':data.get('sensor'),'brightness':data.get('brightness')} for k in ids]
                rules=validate_thermal_rules(rules)
                available=lighting_targets(controller); validated=[]
                if not rules: raise ValueError('Choose 1–16 supported RGB targets.')
                for rule in rules:
                    key=rule['target']
                    if key not in available: raise ValueError('Each selected target must be available.')
                    validated.append({**rule,'target':available[key],'colour':None,'last':-math.inf})
                self.rules=validated; self.last_sample=self.clock(); self.until=self.clock()+900; self.status='Waiting for fresh readings.'
                return self.state()
            if op!='sample': raise ValueError('Unknown temperature lighting operation.')
            if not self.state()['active']: return self.state()
            stamp=data.get('timestamp')
            if type(stamp) not in (int,float) or not math.isfinite(stamp) or not -2<=self.wall()-stamp<=12:
                return self.stop('Sensor reading stale; session stopped.')
            values=data.get('temperatures')
            if values is None:
                sensor=data.get('sensor'); values={sensor:data.get('temperature')} if isinstance(sensor,str) else {}
            if not isinstance(values,dict): return self.stop('Sensor readings unavailable; session stopped.')
            try: colours=[thermal_colour(r['sensor'],values.get(r['sensor']),r['brightness'],r['stops'],r['transition']) for r in self.rules]
            except ValueError: return self.stop('Required sensor unavailable; session stopped.')
            now=self.clock();self.last_sample=now
            # Validate ALL target identities before any change, even if their colour is unchanged.
            available=lighting_targets(controller)
            if any(available.get(r['target']['id'])!=r['target'] for r in self.rules):
                return self.stop('Selected lighting target changed; session stopped.')
            for r,colour in zip(self.rules,colours):
                if now-r['last']<30 or colour==r['colour']: continue
                r['last']=now
                try: result=apply_lighting_targets(controller,[r['target']],colour)
                except (OSError,ValueError,RuntimeError): result=False
                if not result: return self.stop('Lighting command failed; session stopped. Some selected lights may already have changed.')
                r['colour']=colour; self.status='Colour requests accepted; verify physical LEDs. No cooling changes.'
            return self.state()


# Ordinary profile lighting shares the same exact controller names, port numbers
# and SDK identity hashes as temperature lighting. None of these are array indices.
def validate_devices(rows):
    from controller import build_command, integer
    if not isinstance(rows, dict) or len(rows)>64:
        raise ValueError('Choose up to 64 individual lighting targets.')
    out={}
    for key,row in rows.items():
        if (not isinstance(key,str) or not re.fullmatch(r'nzxt:[^\x00-\x1f\x7f]{1,200}:led[1-4]|sdk:[A-Za-z0-9._-]{1,128}',key)
                or not isinstance(row,dict) or row.get('policy') not in ('follow','custom','leave')):
            raise ValueError('Invalid individual lighting choice.')
        label=row.get('label','')
        if not isinstance(label,str) or len(label)>48 or any(ord(c)<32 or ord(c)==127 for c in label):
            raise ValueError('Use a short, single-line lighting label.')
        fields={'policy','label'}
        # A follow/leave rule can retain a custom preset for later use.
        if row.get('policy')=='custom' or set(row)-fields:
            fields.add('brightness')
            integer(row.get('brightness'),0,100,'Individual brightness')
            if key.startswith('nzxt:'):
                fields.update(('effect','colors','speed'))
                build_command({**row,'target':key.rsplit(':',1)[1]})
            else:
                fields.update(('mode','color'))
                if (not isinstance(row.get('mode'),str) or not re.fullmatch(r'[^\x00-\x1f\x7f]{1,80}',row['mode'])
                        or not isinstance(row.get('color'),str) or not re.fullmatch(r'[a-fA-F0-9]{6}',row['color'])):
                    raise ValueError('Invalid device effect or colour.')
        if set(row)-fields:
            raise ValueError('Unexpected individual lighting field.')
        out[key]=dict(row)
    return out


def _studio_name(text):
    if not isinstance(text,str) or not 1<=len(text)<=48 or not text.isprintable() or text!=text.strip():
        raise ValueError('Choose a short, single-line name.')
    return text.casefold()


def validate_light_preset(value):
    """Only portable visual values. Never include targets, approvals or commands."""
    from game_profiles import lighting
    if not isinstance(value,dict) or not isinstance(value.get('effect'),str) or set(value)!={'name','color','brightness','off','effect','palette'}:
        raise ValueError('Invalid lighting preset.')
    _studio_name(value['name'])
    palette=value['palette']
    if (not isinstance(palette,list) or not 1<=len(palette)<=16 or
            any(not isinstance(c,str) or not re.fullmatch('[0-9a-fA-F]{6}',c) for c in palette)):
        raise ValueError('Choose between one and sixteen RGB colours.')
    return {**lighting(value),'name':value['name'],'palette':[c.lower() for c in palette]}


def validate_lighting_workspace(value):
    if not isinstance(value,dict) or set(value)!={'presets','groups','favourites'}:
        raise ValueError('Invalid local lighting library.')
    presets,groups,pinned=(value[k] for k in ('presets','groups','favourites'))
    for rows in (presets,groups,pinned):
        if not isinstance(rows,list) or len(rows)>64:
            raise ValueError('Keep up to 64 entries per lighting collection.')
    presets=[validate_light_preset(v) for v in presets]
    for group in groups:
        if not isinstance(group,dict) or set(group)!={'name','targets'}:
            raise ValueError('Invalid local group.')
        targets=group['targets']
        if (not isinstance(targets,list) or not 1<=len(targets)<=64 or
                not all(isinstance(k,str) for k in targets) or len(set(targets))!=len(targets)):
            raise ValueError('Choose unique devices for each group.')
        validate_devices({k:{'policy':'leave'} for k in targets})
    for rows in (presets,groups):
        if len({_studio_name(v['name']) for v in rows})!=len(rows):
            raise ValueError('Choose distinct names for the saved entries.')
    if (not all(isinstance(n,str) for n in pinned) or len(set(pinned))!=len(pinned)
            or set(pinned)-{p['name'] for p in presets}):
        raise ValueError('Choose favourites from saved presets.')
    return dict(presets=presets,groups=groups,favourites=pinned)


def scaled_colour(colour,level):
    return ''.join(f'{(int(colour[i:i+2],16)*level+50)//100:02x}' for i in (0,2,4))


def lighting_report(targets):
    counts={s:sum(t['state']==s for t in targets) for s in ('accepted','skipped','failed')}
    state=('partial' if counts['skipped'] or counts['failed'] else 'accepted') if counts['accepted'] else ('failed' if counts['failed'] else 'skipped')
    return {**counts,'state':state,'targets':targets}


class DeviceLighting:
    """Serialised RGB commands. Undo/temporary off use session evidence only.

    Profile overrides store original colours. Only final wire commands enter the
    session journal. Never guess a device's previous setting from a saved draft.
    """
    def __init__(self,controller):
        self.c=controller
        self.last={}
        self.undo={}
        self.dark={}
        self.failed={}
        self.applying=False
        self.generation=0
        self.resume_commands={}
        self.identify_job=None
        self.identify_result={'active':False,'ok':True,'message':'No lighting test running.'}

    def invalidate(self):
        self.finish_identify()
        self.generation+=1
        self.resume_commands={}

    def reset(self):
        self.invalidate()
        self.last.clear()
        self.undo.clear()
        self.dark.clear()
        self.failed.clear()

    def _keys(self):
        c=self.c
        name=c.selected.get('nzxt-rgb')
        with c.lock:
            ports=['nzxt:'+name+':'+ch for ch in c.rgb_targets() if ch!='sync'] if name and c.initialized else []
        with c.external_lock:
            keys=['sdk:'+d['key'] for d in c.external.devices if d.get('key') and d.get('usable') and not d.get('nzxt')]
        return ports+keys

    def _plan(self,master,rows):
        """Resolve against the inventory. Revalidate inside the lock before each write."""
        from portable import master_sdk_mode, rgb_effects
        c=self.c
        with c.external_lock:
            devices=list(c.external.devices)
        conflict=any(d.get('nzxt') for d in devices)
        name=c.selected.get('nzxt-rgb')
        if rows is None:
            # Backwards-compatible master profiles address the whole selected hub.
            keys=['nzxt:'+(name or '')+':sync']+['sdk:'+d.get('key','') for d in devices]
            if not devices: keys.append('sdk:')
        else:
            # Only explicitly enrolled devices. A newly connected or unmatched
            # device must not inherit settings from another port or DIMM.
            keys=list(rows)
        category_count={}
        for index,key in enumerate(dict.fromkeys(keys),1):
            row=(rows or {}).get(key,{'policy':'follow'})
            hub=key.startswith('nzxt:')
            channel=key.rsplit(':',1)[-1]
            label=('NZXT hub' if channel=='sync' else 'Port '+channel[-1]) if hub else 'RGB device '+str(index)
            if row['policy']=='leave':
                yield key,label,None,'Excluded by choice.'
                continue
            custom=row['policy']=='custom'
            level=row['brightness'] if custom else master.get('brightness',100)
            off=level==0 or (not custom and master.get('off',False))
            if hub:
                if not c.initialized or not name or key!='nzxt:'+name+':'+channel or channel not in c.rgb_targets():
                    yield key,label,None,'Matching initialised lighting controller unavailable.'
                    continue
                effect='off' if off else row['effect'] if custom else {'fixed':'fixed','rainbow':'spectrum-wave','breathing':'breathing'}.get(master['effect'])
                if effect not in rgb_effects(name):
                    yield key,label,None,'Unsupported effect.'
                    continue
                colours=[] if effect in ('off','spectrum-wave') else row['colors'] if custom else [master['color']]
                cmd={'target':channel,'effect':effect,'colors':[scaled_colour(col,level) for col in colours],
                     'speed':row.get('speed','normal') if custom else 'normal'}
                unscaled=effect=='spectrum-wave' and level!=100
            else:
                matches=[d for d in devices if d.get('key')==key[4:] and d.get('usable')]
                if conflict:
                    yield key,label,None,'Conflicting NZXT detector in OpenRGB.'
                    continue
                if len(matches)!=1 or not key[4:]:
                    yield key,label,None,'No unique matching device. Check RGB setup.'
                    continue
                d=matches[0]
                kind=str(d.get('type','')).upper()
                family='Memory module' if kind in ('DRAM','RAM','MEMORY') else 'Graphics card' if kind=='GPU' else 'Motherboard' if kind=='MOTHERBOARD' else 'External light'
                category_count[family]=category_count.get(family,0)+1
                label=family+' '+str(category_count[family])
                mode=(next((m for m in d['modes'] if m.get('name')==row['mode']),None) if custom and not off
                      else master_sdk_mode(d,master['effect'],off))
                if not mode:
                    yield key,label,None,'Unsupported effect.'
                    continue
                colour='000000' if off else row['color'] if custom else master['color']
                native=bool(mode.get('brightness') and not off and mode['name'].lower()!='off')
                cmd={'key':d['key'],'mode':mode['name'],'color':colour if native else scaled_colour(colour,level)}
                if native: cmd['brightness']=level
                unscaled=not off and not native and not mode.get('color') and mode['name'].lower()!='off' and level!=100
            yield key,label,cmd,'Native effect brightness not adjustable.' if unscaled else ''

    def _send(self,key,cmd,save):
        from controller import build_command
        from portable import rgb_effects
        c=self.c
        if key.startswith('nzxt:'):
            name=c.selected.get('nzxt-rgb')
            if (not c.initialized or not name or key!='nzxt:'+name+':'+cmd['target']
                    or cmd['target'] not in c.rgb_targets() or cmd['effect'] not in rgb_effects(name)):
                raise ValueError('Controller changed.')
            if save:
                return c.action('apply',cmd)['results']
            with c.lock:
                return [c.run(build_command(cmd))]
        with c.external_lock:
            devices=c.external.devices
            if (key!='sdk:'+cmd['key'] or any(d.get('nzxt') for d in devices)
                    or sum(d.get('key')==cmd['key'] and d.get('usable',False) for d in devices)!=1):
                raise ValueError('RGB device changed.')
            return c.external.action('external_apply',cmd)

    def _batch(self,plan,*,save=False,temporary=False):
        results=[]; targets=[]; previous={}; changed={}; failed={}
        dashboard={'nzxt':None,'ports':{},'external':{},'lcd_brightness':None}
        self.invalidate()
        self.applying=True
        try:
            for key,label,cmd,reason in plan:
                if cmd is None:
                    state='failed' if reason.startswith('Conflicting') else 'skipped'
                    results.append(dict(ok=state!='failed',pending=state=='skipped',command=label,output=reason))
                else:
                    try:
                        status=self._send(key,cmd,save)
                    except (ValueError,OSError,RuntimeError):
                        status=[dict(ok=False,command=label,output='Device unavailable or changed. Check the selected lighting device.')]
                    results.extend(status)
                    if not status or not all(s.get('ok') for s in status):
                        state='failed'; reason='Command failed. Check connection and retry.'
                        failed[key]=cmd
                        if temporary and key in self.last:
                            # Keep the exact pre-blackout command available for
                            # explicit restoration, but revoke current evidence.
                            previous[key]=self.last[key]
                            reason='Temporary command unconfirmed. Check the connection before restoring the prior lighting.'
                        # A partial SDK write or transport timeout can change
                        # the lights before reporting failure. A hub-wide
                        # command may have reached any port on this hub.
                        if cmd.get('target')=='sync':
                            for port in tuple(self.last):
                                if port.startswith(key.removesuffix('sync')):
                                    self.last.pop(port)
                        else:
                            self.last.pop(key,None)
                    else:
                        state='accepted'
                        if 'target' in cmd:
                            if cmd['target']=='sync':
                                dashboard['nzxt']=cmd
                                for port in self.c.rgb_targets():
                                    if port!='sync': changed[key[:-4]+port]={**cmd,'target':port}
                            else:
                                dashboard['ports'][cmd['target']]=cmd
                                changed[key]=cmd
                        else:
                            d=next((d for d in self.c.external.devices if d.get('key')==cmd['key']),{})
                            dashboard['external'][cmd['key']]={**cmd,'uses_color':any(m['name']==cmd['mode'] and m.get('color') for m in d.get('modes',[]))}
                            changed[key]=cmd
                targets.append(dict(target=label,state=state,reason=reason or 'Command accepted. Check physical lighting.'))
        finally:
            self.applying=False
        for key,cmd in changed.items():
            if key in self.last: previous[key]=self.last[key]
            self.last[key]=cmd
            self.dark.pop(key,None)
        if not temporary:
            self.resume_commands=changed
            self.failed=failed
            self.undo=previous
        return results,targets,dashboard,previous

    def _result(self,results,targets,dashboard):
        report=lighting_report(targets)
        n=report['accepted']
        ok=bool(n) and not report['failed'] and all(r.get('ok') for r in results)
        summary=f"{n} target(s) accepted, {report['skipped']} skipped, {report['failed']} failed. "
        summary+='Verify physical LEDs.' if ok else 'Review lighting details and diagnostics.'
        if any('brightness not adjustable' in t['reason'] for t in targets):
            summary+=' Native effect brightness not adjustable.'
        return {**self.c.state(),'ok':ok,'results':results,'sync_dashboard':dashboard,'sync_summary':summary,
                'sync_lcd_brightness':dashboard['lcd_brightness'],'lighting_report':report,
                'lighting_generation':self.generation,'can_undo_lighting':bool(self.undo),'can_restore_lighting':bool(self.dark),'can_retry_lighting':bool(self.failed)}

    def _address_leds(self, settings, selected, devices, plan):
        """Manual Studio command only. Never migrate LED vectors into profile data."""
        from rgb_sdk import validate_led_colours
        if (not selected or settings.get('rgb_only') is not True or settings.get('led_confirmed') is not True
                or not devices or len(devices)!=1 or len(plan)!=1):
            raise ValueError('Review one lighting device before addressing its LEDs.')
        key,_,cmd,_=plan[0]
        row=devices[key]
        if (not cmd or not key.startswith('sdk:') or row['policy']!='custom'
                or not row['brightness'] or row['mode']!=cmd.get('mode')):
            raise ValueError('Choose a compatible static mode and a nonzero brightness.')
        with self.c.external_lock:
            current=[d for d in self.c.external.devices if d.get('key')==key[4:] and d.get('usable')]
            if len(current)!=1:
                raise ValueError('Lighting device changed. Review again.')
            colours=validate_led_colours(current[0],cmd['mode'],settings['led_colors'])
        level=100 if 'brightness' in cmd else row['brightness']
        cmd['led_colors']=[scaled_colour(c,level) for c in colours]

    def apply(self,settings,selected=False):
        from game_profiles import lighting
        from managed_rgb import ManagedRGB
        c=self.c
        master=lighting({'brightness':100,'effect':'fixed','off':False,**settings})
        if type(settings.get('rgb_only',False)) is not bool:
            raise ValueError('Invalid RGB-only setting.')
        devices=validate_devices(settings['individualLighting']) if 'individualLighting' in settings else None
        if selected and not devices:
            raise ValueError('Choose a lighting device.')
        plan=list(self._plan(master,devices))
        if 'led_colors' in settings:
            self._address_leds(settings,selected,devices,plan)
        results,targets,dashboard,_=self._batch(plan,save=True)
        level=0 if master['off'] else master['brightness']
        if not selected and not settings.get('rgb_only') and 'brightness' in settings:
            # Legacy API clients can still explicitly link a master command to the LCD.
            state='skipped'
            if c.kraken_initialized and c.selected.get('nzxt-kraken'):
                r=c.action('lcd',{'mode':'brightness','value':level})
                results.extend(r['results'])
                state='accepted' if r['ok'] else 'failed'
                if r['ok']: dashboard['lcd_brightness']=level
            targets.append(dict(target='Kraken LCD',state=state,reason='Check the display separately.'))
        if (not selected and 'brightness' in settings and any(t['state']=='accepted' for t in targets)
                and all(r.get('ok') for r in results)):
            preference={'color':master['color'].lower(),'brightness':master['brightness'],'off':level==0}
            if master['effect']!='fixed': preference['effect']=master['effect']
            try:
                ManagedRGB.atomic_json(c.master_path,preference)
                c.master_lighting=preference
            except OSError:
                results.append(dict(ok=False,command='Save master lighting',output='Could not save the lighting preference.'))
        return self._result(results,targets,dashboard)

    def replay(self,op):
        if op=='lighting_off':
            # Leave unknown and unavailable devices alone. A second click must
            # never turn an existing restore point into a saved Off state.
            rows={k:{'policy':'follow'} for k in self._keys() if k in self.last and k not in self.dark}
            if not rows: raise ValueError('Apply lighting first or restore the temporary blackout. No known lighting to change.')
            plan=self._plan({'color':'000000','effect':'fixed','off':True},rows)
            result,targets,dashboard,previous=self._batch(list(plan),temporary=True)
            self.dark.update(previous)
            self.failed.clear(); self.undo.clear()
        else:
            source={'lighting_restore':self.dark,'lighting_retry':self.failed,'lighting_undo':self.undo}[op]
            if not source: raise ValueError('No matching lighting operation to replay.')
            plan=[(key,'RGB target '+str(i),cmd,'') for i,(key,cmd) in enumerate(source.items(),1)]
            result,targets,dashboard,_=self._batch(plan,save=op=='lighting_retry',temporary=op=='lighting_restore')
            if op=='lighting_undo': self.undo.clear()
        return self._result(result,targets,dashboard)


    def resume(self,expected_generation):
        # One replay per wake event. Only previously accepted exact identities
        # are eligible. A newer manual action or a rescan invalidates the ticket.
        with self.c.sync_lock:
            if (type(expected_generation) is not int or expected_generation!=self.generation
                    or not self.resume_commands or self.identify_job):
                return None
            plan=[(key,'RGB target '+str(i),cmd,'') for i,(key,cmd) in enumerate(self.resume_commands.items(),1)]
            result,targets,dashboard,_=self._batch(plan)
            return self._result(result,targets,dashboard)

    def identify_targets(self):
        with self.c.sync_lock:
            return [{'id':key,'label':t['label'],'generation':self.generation} for key,t in lighting_targets(self.c).items()
                    if key in self.last and key not in self.dark]

    def identify(self,settings):
        with self.c.sync_lock:
            if not isinstance(settings,dict) or set(settings)!={'confirmed','id','generation'}:
                raise ValueError('Review the lighting test and selected target first.')
            key=settings.get('id')
            if settings.get('confirmed') is not True:
                raise ValueError('Confirm the three-second lighting test first.')
            if self.identify_job:
                raise ValueError('Finish the current lighting test first.')
            if type(settings.get('generation')) is not int or settings['generation']!=self.generation:
                raise ValueError('Lighting changed. Review the test again before continuing.')
            if not isinstance(key,str) or key not in self.last or key in self.dark:
                raise ValueError('Apply lighting to this device first so it can be restored.')
            t=lighting_targets(self.c).get(key)
            if not t:
                raise ValueError('The selected device is unavailable. Check individual lighting.')
            self.invalidate()
            # A moderate, steady cyan colour, with no animation or strobing.
            cmd=({'target':t['channel'],'effect':'fixed','colors':['008080'],'speed':'normal'}
                 if t['kind']=='nzxt' else {'key':t['key'],'mode':t['mode'],'color':'008080'})
            if t['kind']=='sdk':
                d=next((d for d in self.c.external.devices if d['key']==t['key']),{})
                if any(m.get('brightness') and m['name']==t['mode'] for m in d.get('modes',[])):
                    cmd.update(color='00ffff',brightness=50)
            timer=threading.Timer(3,self.finish_identify,args=(self.generation,))
            timer.daemon=True
            self.identify_job=(key,self.last[key],timer)
            try:
                result=self._send(key,cmd,False)
                if not result or not all(r.get('ok') for r in result):
                    raise ValueError('Lighting request not accepted.')
                self.identify_result={'active':True,'ok':True,'message':'Steady cyan requested for three seconds. Check the selected light.'}
                timer.start()
                return dict(self.identify_result)
            except (ValueError,OSError,RuntimeError):
                final=self.finish_identify()
                self.identify_result={**final,'ok':False,'message':'Test command failed. '+final['message']}
                return dict(self.identify_result)

    def finish_identify(self,generation=None):
        with self.c.sync_lock:
            if self.identify_job and (generation is None or generation==self.generation):
                key,previous,timer=self.identify_job
                self.identify_job=None
                timer.cancel()
                try:
                    result=self._send(key,previous,False)
                    ok=bool(result) and all(r.get('ok') for r in result)
                except (ValueError,OSError,RuntimeError):
                    ok=False
                if not ok: self.last.pop(key,None)
                detail=('Restore command accepted. Check the physical light.' if ok else
                        'Restore failed. Check the connection and reapply the previous lighting manually.')
                self.identify_result={'active':False,'ok':ok,'message':detail}
            return dict(self.identify_result)
