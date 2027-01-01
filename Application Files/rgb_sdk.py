"""Optional OpenRGB SDK integration. No local bus access or privileged commands."""
from copy import copy
import hashlib
import json
import re
import sys


# Use only advertised, ordinary hardware lighting effects; external control is
# not an animation, and unknown/configuration modes are intentionally excluded.
GPU_NATIVE_EFFECTS={'rainbow','rainbow wave','runway','spectrum cycle','spectrum cycles',
                    'color cycle','colour cycle','color shift','colour shift','breathing',
                    'pulse','pulsing','wave','chase','flash','flashing','strobe'}

def native_brightness(mode):
    # openrgb-python only populates these three fields when the mode and
    # negotiated protocol support brightness. Some hardware reverses the range.
    lo,hi,value=(getattr(mode,k,None) for k in ('brightness_min','brightness_max','brightness'))
    return (all(type(n) is int and 0<=n<=0xffffffff for n in (lo,hi,value))
            and lo!=hi and min(lo,hi)<=value<=max(lo,hi))

def validate_led_colours(row, name, colours):
    """Accept one complete vector for the exact, uniquely advertised mode."""
    modes=[m for m in row.get('modes',[]) if m.get('name')==name]
    count=row.get('led_count')
    if (len(modes)!=1 or not modes[0].get('color') or modes[0].get('per_led') is not True
            or type(count) is not int or not 1<=count<=256
            or not isinstance(colours,list) or len(colours)!=count
            or any(not isinstance(c,str) or not re.fullmatch('[a-fA-F0-9]{6}',c) for c in colours)):
        raise ValueError('Per-LED layout unavailable or changed. Review this device again.')
    return list(colours)


def describe(d):
    m=d.metadata
    identity=[str(d.name),str(d.type.name),str(getattr(m,'vendor','')),str(getattr(m,'location','')),str(getattr(m,'serial','')),str(getattr(m,'description',''))]
    key=hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    nzxt=bool(re.search(r'nzxt|kraken|smart device|hue 2', ' '.join(identity), re.I))
    modes=[]; reported=[]
    for mode in d.modes:
        n=mode.name.casefold().strip(); cm=getattr(mode.color_mode,'name','')
        reported.append({'name':mode.name,'color_mode':cm})
        level={'brightness':True} if n!='off' and native_brightness(mode) else {}
        if n=='off' or (n in ('static','direct','breathing','solid','fixed','custom','steady','constant','static color','static colour') and cm in ('PER_LED','MODE_SPECIFIC') and (cm!='PER_LED' or len(d.leds)>0)):
            if (cm=='PER_LED' and n in ('static','direct','fixed','solid') and 1<=len(d.leds)<=256
                    and callable(getattr(d,'set_colors',None)) and sum(x.name==mode.name for x in d.modes)==1):
                level['per_led']=True
            modes.append({'name':mode.name,'color':n!='off',**level})
        elif identity[1].upper() in ('GPU','DRAM','RAM','MEMORY','MOTHERBOARD') and n in GPU_NATIVE_EFFECTS and cm=='NONE':
            modes.append({'name':mode.name,'color':False,**level})
    return {'key':key,'name':identity[0],'type':identity[1],'location':identity[3],'nzxt':nzxt,'modes':modes,'reported_modes':reported,'led_count':len(d.leds),'usable':not nzxt and bool(modes)}


def inventory(devices):
    rows=[]
    for index,d in enumerate(devices):
        try: rows.append(describe(d))
        except (AttributeError,TypeError,ValueError) as e:
            # A malformed device descriptor must not discard the other devices.
            name=str(getattr(d,'name','') or '')
            typ=str(getattr(getattr(d,'type',None),'name','Unknown'))
            rows.append({'key':'unavailable-'+str(index),'name':name or 'Unknown SDK device','type':typ,
                         'location':'','nzxt':not name or bool(re.search(r'nzxt|kraken|smart device|hue 2',name,re.I)),
                         'modes':[],'reported_modes':[],'led_count':0,'usable':False,
                         'reason':'SDK descriptor unavailable: '+(str(e) or type(e).__name__)})
    for r in rows:
        if r.get('reason'): continue
        if sum(x['key']==r['key'] for x in rows)!=1:
            r['usable']=False; r['reason']='Indistinguishable device identities'
        elif r['nzxt']: r['reason']='Reserved for liquidctl'
        elif not r['modes']: r['reason']='No supported lighting mode exposed by this SDK device'
        else: r['reason']='Available'
    return rows


def operate(client, req, color_class):
    devices=list(client.devices); rows=inventory(devices)
    if req['action']=='scan': return {'devices':rows,'message': 'SDK device list received.'}
    if req['action']!='apply': raise ValueError('Unknown SDK action')
    if any(r['nzxt'] for r in rows): raise ValueError('Disable NZXT device detectors in OpenRGB and restart its server before applying lighting, to avoid competing drivers.')
    matches=[i for i,r in enumerate(rows) if r['key']==req.get('key') and r['usable']]
    if len(matches)!=1: raise ValueError('Device unavailable or ambiguous. Rescan.')
    index=matches[0]
    d,r=devices[index],rows[index]
    mode=next((m for m in r['modes'] if m['name']==req.get('mode')),None)
    if not mode or sum(m['name']==mode['name'] for m in r['reported_modes'])!=1:
        raise ValueError('Unsupported or ambiguous lighting mode. Rescan.')
    hexcolor=req.get('color','')
    if mode['color'] and not re.fullmatch(r'[0-9a-fA-F]{6}',hexcolor): raise ValueError('Invalid colour')
    vector=None
    if 'led_colors' in req:
        colours=validate_led_colours(r,mode['name'],req['led_colors'])
        layout=tuple(getattr(led,'name',None) for led in d.leds)
        vector=[color_class(*(int(c[i:i+2],16) for i in (0,2,4))) for c in colours]
    choice=mode['name']
    if 'brightness' in req:
        level=req['brightness']
        if not mode.get('brightness') or type(level) is not int or not 1<=level<=100:
            raise ValueError('Native brightness unavailable or outside the supported range.')
        choice=copy(next(m for m in d.modes if m.name==mode['name']))
        choice.brightness=round(choice.brightness_min+(choice.brightness_max-choice.brightness_min)*level/100)
    def confirmed_inventory():
        # The SDK can replace or reorder its device objects when a mode is
        # selected. The original object alone cannot establish a safe target.
        fresh=list(client.devices)
        current=inventory(fresh)
        if (index>=len(fresh) or fresh[index] is not d or any(row['nzxt'] for row in current)
                or not current[index]['usable'] or current[index]['key']!=r['key']
                or mode not in current[index]['modes']
                or sum(m['name']==mode['name'] for m in current[index]['reported_modes'])!=1):
            raise ValueError('Device or mode changed. Lighting may be partly applied. Rescan and review.')
        if vector is not None:
            # A mode switch can reorder LEDs without changing the count.
            validate_led_colours(current[index],mode['name'],req['led_colors'])
            if layout!=tuple(getattr(led,'name',None) for led in d.leds):
                raise ValueError('LED order changed. Lighting may be partly applied. Rescan and review.')
        return current

    d.set_mode(choice,save=False)
    current=confirmed_inventory()
    if vector is not None:
        d.set_colors(vector)
    elif mode['color']: d.set_color(color_class(*(int(hexcolor[i:i+2],16) for i in (0,2,4))))
    if mode['color']:current=confirmed_inventory()
    return {'devices':current,'message':'Lighting request sent to '+r['name']+'. Verify the physical LEDs.'}


def main():
    client=None
    try:
        from openrgb import OpenRGBClient
        from openrgb.utils import RGBColor
        req=json.load(sys.stdin)
        client=OpenRGBClient('127.0.0.1',6742,'SteamOS RGB Controller')
        result=operate(client,req,RGBColor)
        print(json.dumps({'ok':True,**result}))
    except Exception as e:
        print(json.dumps({'ok':False,'message':str(e) or type(e).__name__}))
    finally:
        if client is not None:
            try: client.disconnect()
            except Exception: pass

if __name__=='__main__': main()
