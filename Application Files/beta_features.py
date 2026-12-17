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
