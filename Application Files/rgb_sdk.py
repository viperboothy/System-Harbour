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
    matches=[(d,r) for d,r in zip(devices,rows) if r['key']==req.get('key') and r['usable']]
    if len(matches)!=1: raise ValueError('Device unavailable or ambiguous. Rescan.')
    d,r=matches[0]; mode=next((m for m in r['modes'] if m['name']==req.get('mode')),None)
    if not mode: raise ValueError('Unsupported lighting mode. Rescan.')
    hexcolor=req.get('color','')
    if mode['color'] and not re.fullmatch(r'[0-9a-fA-F]{6}',hexcolor): raise ValueError('Invalid colour')
    choice=mode['name']
    if 'brightness' in req:
        level=req['brightness']
        if not mode.get('brightness') or type(level) is not int or not 1<=level<=100:
            raise ValueError('Native brightness unavailable or outside the supported range.')
        choice=copy(next(m for m in d.modes if m.name==mode['name']))
        choice.brightness=round(choice.brightness_min+(choice.brightness_max-choice.brightness_min)*level/100)
    d.set_mode(choice,save=False)
    if mode['color']: d.set_color(color_class(*(int(hexcolor[i:i+2],16) for i in (0,2,4))))
    return {'devices':inventory(devices),'message':'Lighting request sent to '+r['name']+'. Verify the physical LEDs.'}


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
