#!/usr/bin/env python3
"""Experimental, process-local Kraken 2023 Elite LCD repair.

Based on the ideas in liquidctl PRs #915 and #916 (creativeheadz, GPL-3.0-or-later).
No installed liquidctl source or firmware is changed. Only used for LCD graphics and coolant display restoration.
"""
import importlib.abc
import importlib.machinery
import importlib.metadata
import sys
import io
import math
import hashlib
import json
import os
import tempfile
from pathlib import Path

MODEL = 'NZXT Kraken 2023 Elite (broken)'
VERSION = '1.16.0'
MODULE = 'liquidctl.driver.kraken3'
SERIAL = 'if handle.serial_number == self.device.serial_number'
READ = '    def _write_then_read(self, data):\n        self._write(data)\n        return self._read()'


def patched_source(source):
    if source.count(SERIAL) != 1 or source.count(READ) != 1:
        raise RuntimeError('Unexpected driver source; experimental repair refused.')
    # Match only nonempty serials, preserving exact matches for other products.
    serial = ('if (handle.serial_number == self.device.serial_number or '
              '(self.product_id == 0x300C and handle.serial_number and self.device.serial_number '
              'and handle.serial_number.rstrip("\\x00") '
              'and handle.serial_number.rstrip("\\x00") == self.device.serial_number.rstrip("\\x00")))')
    read = '''    def _write_then_read(self, data):
        if self.product_id != 0x300C:
            self._write(data)
            return self._read()
        self.device.clear_enqueued_reports()
        self._write(data)
        # The initial undocumented probe has no consumed result. Preserve it.
        if list(data[:2]) == [0x36, 0x03]:
            return self._read()
        expected = bytes((data[0] + 1, data[1]))
        trace = getattr(self, '_controller_lcd_trace', False)
        if trace:
            print(f'HID request {bytes(data).hex(" ")} expected {expected.hex(" ")}', flush=True)
        for _ in range(_MAX_READ_ATTEMPTS):
            msg = self._read()
            if not msg:
                break
            if trace:
                status = f'{msg[14]:02x}' if len(msg)>14 else 'missing'
                print(f'HID reply {bytes(msg[:2]).hex(" ")} status byte14={status}', flush=True)
            if bytes(msg[:2]) == expected:
                return msg
        raise RuntimeError("LCD transfer response could not be verified for " + expected.hex(" "))'''
    return source.replace(SERIAL, serial).replace(READ, read)


def verify_gif_end(device):
    """Wrap the existing end-transfer write; do not send additional commands."""
    original_write=device._write
    def checked_write(data):
        if list(data[:2]) != [0x36,0x02]:
            return original_write(data)
        device.device.clear_enqueued_reports()
        print('GIF end transfer: waiting for 37 02 acknowledgement.',flush=True)
        result=original_write(data)
        for _ in range(12):
            msg=device._read()
            if not msg: break
            status=f'{msg[14]:02x}' if len(msg)>14 else 'missing'
            print(f'GIF end reply {bytes(msg[:2]).hex(" ")} status byte14={status}',flush=True)
            if bytes(msg[:2])==b'\x37\x02':
                if len(msg)<=14 or msg[14]!=1:
                    raise RuntimeError('GIF end-transfer acknowledgement rejected; display switch not attempted.')
                print('GIF transfer end acknowledged.',flush=True)
                return result
        raise RuntimeError('GIF end-transfer acknowledgement missing; display switch not attempted.')
    device._write=checked_write


LCD_MEMORY_KIB = 24320


def bucket_regions(buckets, label):
    """Validate the firmware's bucket metadata; addresses/sizes are in KiB."""
    if set(buckets) != set(range(16)):
        raise RuntimeError('Incomplete LCD memory table; GIF upload refused.')
    regions = {}
    for slot, raw in sorted(buckets.items()):
        if len(raw) < 23 or bytes(raw[:2]) != b'\x31\x04' or raw[14] != slot:
            raise RuntimeError(f'Invalid LCD memory reply for bucket {slot}; GIF upload refused.')
        start = int.from_bytes(bytes(raw[17:19]), 'little')
        size = int.from_bytes(bytes(raw[19:21]), 'little')
        print(f'LCD memory {label}: slot {slot:02d}, start {start}, size {size} KiB, metadata {bytes(raw[14:23]).hex(" ")}', flush=True)
        if size:
            if start + size > LCD_MEMORY_KIB:
                raise RuntimeError(f'LCD memory bucket {slot} is out of bounds; no automatic wipe.')
            regions[slot] = (start, start + size)
        elif any(raw[15:]):
            raise RuntimeError(f'LCD memory bucket {slot} has inconsistent empty metadata; no automatic wipe.')
    intervals = sorted((a,b,k) for k,(a,b) in regions.items())
    for i,(start,end,slot) in enumerate(intervals):
        for other_start,other_end,other in intervals[i+1:]:
            if other_start >= end: break
            raise RuntimeError(f'Overlapping LCD memory buckets {slot} and {other}; no automatic wipe.')
    return regions


def safe_gap(regions, size):
    if not 0 < size <= LCD_MEMORY_KIB:
        raise RuntimeError('Invalid GIF allocation size.')
    cursor = 0
    for start,end in sorted(regions.values()):
        if start - cursor >= size: return cursor
        cursor = max(cursor,end)
    if LCD_MEMORY_KIB - cursor >= size: return cursor
    raise RuntimeError('No safe contiguous LCD memory for GIF; no automatic wipe.')


def gif_attachment(device, usb_root=Path('/sys/bus/usb/devices'), boot_path=Path('/proc/sys/kernel/random/boot_id')):
    """Identify the same attached unit, not just the model or serial alone."""
    try:
        serial=device.device.serial_number.rstrip('\x00')
        if not serial: return None
        matches=[]
        for entry in usb_root.iterdir():
            try:
                if (entry/'idVendor').read_text().strip().lower()!='1e71' or (entry/'idProduct').read_text().strip().lower()!='300c' or (entry/'serial').read_text().strip().rstrip('\x00')!=serial: continue
                matches.append([entry.name,(entry/'busnum').read_text().strip(),(entry/'devnum').read_text().strip()])
            except OSError: continue
        if len(matches)!=1: return None
        return [boot_path.read_text().strip(),serial,*matches[0]]
    except (OSError,AttributeError,TypeError): return None


def gif_key(path,rotation,optimise,simple):
    return [hashlib.sha256(Path(path).read_bytes()).hexdigest(),rotation,optimise,simple,VERSION]


def gif_metadata(raw):
    return {str(k):bytes(v[14:23]).hex() for k,v in raw.items()}


def save_gif_receipt(path,attachment,key,slot,raw):
    if not attachment: return
    tmp=None
    try:
        fd,tmp=tempfile.mkstemp(prefix='.gif-receipt-',dir=path.parent)
        with os.fdopen(fd,'w') as f:
            json.dump({'attachment':attachment,'key':key,'slot':slot,'metadata':gif_metadata(raw)},f)
        os.replace(tmp,path);tmp=None
    except OSError as e: print('GIF reuse receipt unavailable: '+str(e),flush=True)
    finally:
        if tmp: Path(tmp).unlink(missing_ok=True)


def reuse_gif(device,path,attachment,key):
    # Metadata does not prove the payload's contents. Require the same attached
    # device and full table, and never allocate or erase a slot in this path.
    try:
        if not attachment or path.stat().st_size>16384: return False
        receipt=json.loads(path.read_text())
        if receipt['attachment']!=attachment or receipt['key']!=key: return False
        slot=receipt['slot']
        if type(slot) is not int or not 0<=slot<16: return False
        raw=device._query_buckets();regions=bucket_regions(raw,'reuse')
        if slot not in regions or receipt['metadata']!=gif_metadata(raw): return False
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,AttributeError): return False
    if not device._switch_bucket(slot): raise RuntimeError('Saved GIF bucket switch rejected; no new allocation attempted.')
    print(f'GIF reused existing slot {slot}; no USB image upload. Verify physical animation.',flush=True)
    return True


def install_gif_memory_checks(device, receipt_callback=None):
    """Keep the existing GIF protocol; verify storage and USB writes.

    Only empty slots are used. No occupied slot or full image table is deleted.
    The working static-image path is not changed.
    """
    original_query = device._query_buckets
    original_switch = device._switch_bucket
    state = {'regions':None, 'allocation':None, 'bytes':0}
    def query():
        raw = original_query()
        state['regions'] = bucket_regions(raw, 'before')
        return raw
    def prepare(slot, filled):
        if filled or state['regions'] is None or slot in state['regions']:
            raise RuntimeError('No empty LCD image slot; existing graphics retained. No automatic wipe.')
        # Preserve upstream empty-slot preparation, but never recurse into occupied slots.
        response = device._write_then_read([0x32,0x02,slot])
        if len(response)<=14 or response[14]!=1:
            raise RuntimeError('Empty LCD slot preparation was rejected; existing graphics retained.')
        return slot
    def offset(buckets, slot, size):
        if state['regions'] is None or slot in state['regions']:
            raise RuntimeError('No verified empty LCD slot.')
        start = safe_gap(state['regions'],size)
        state['allocation'] = (slot,start,size)
        print(f'GIF safe allocation: slot {slot}, start {start}, size {size} KiB.',flush=True)
        return list(start.to_bytes(2,'little'))
    def bulk(data):
        count = device.bulk_device.write(0x02,data)
        if count != len(data):
            raise RuntimeError(f'Incomplete GIF USB write: {count}/{len(data)} bytes.')
        state['bytes'] += count
        print(f'GIF USB write verified: {count} bytes; total {state["bytes"]}.',flush=True)
    def switch(slot,*args,**kwargs):
        allocation=state['allocation']
        if not allocation or allocation[0]!=slot:
            raise RuntimeError('GIF display switch has no verified allocation.')
        _,start,size=allocation
        raw_after=original_query()
        after=bucket_regions(raw_after,'after')
        if after.get(slot)!=(start,start+size):
            raise RuntimeError('GIF memory readback does not match allocation; display switch aborted.')
        if any(after.get(k)!=v for k,v in state['regions'].items()):
            raise RuntimeError('Existing LCD image metadata changed unexpectedly; display switch aborted.')
        print(f'GIF allocation readback verified; {state["bytes"]} USB bytes sent. Playback still needs visual confirmation.',flush=True)
        result=original_switch(slot,*args,**kwargs)
        if result and receipt_callback: receipt_callback(slot,raw_after)
        return result
    device._query_buckets=query
    device._prepare_bucket=prepare
    device._get_bucket_memory_offset=offset
    device._bulk_write=bulk
    device._switch_bucket=switch


def prepare_gif(path, resolution, rotation):
    """Build a bounded, palette-based GIF at the actual LCD resolution.

    Decode composited frames, sample long animations and retain skipped time.
    Do not send anything to the USB device until encoding has succeeded.
    """
    from PIL import Image, ImageSequence
    with Image.open(path) as image:
        if image.format != 'GIF' or image.n_frames < 2:
            raise ValueError('Select a GIF with at least two frames.')
        count=image.n_frames
        if count>300 or image.width*image.height*count>150_000_000:
            raise ValueError('GIF is too complex to prepare safely. Try a shorter/smaller animation (up to 300 source frames).')
        stride=math.ceil(count/60)
        frames=[]; durations=[]
        for i,frame in enumerate(ImageSequence.Iterator(image)):
            duration=max(20, int(frame.info.get('duration',100) or 100))
            if i%stride==0:
                rgba=frame.convert('RGBA')
                rgb=Image.new('RGB',rgba.size,'black'); rgb.paste(rgba,mask=rgba.getchannel('A'))
                rgb=rgb.resize(resolution,Image.Resampling.LANCZOS).rotate(-90*(rotation%4))
                frames.append(rgb)
                durations.append(duration)
            else: durations[-1]+=duration
        if len(frames)<2: raise ValueError('GIF contains too few frames.')
        if max(durations)>600_000: raise ValueError('GIF frame delay too long.')
        # One global palette, no transparency optimisation. Some embedded GIF
        # decoders are less tolerant of changing palettes and delta transparency.
        sheet=Image.new('RGB',(96,96*len(frames)))
        for i,frame in enumerate(frames):
            sheet.paste(frame.resize((96,96)),(0,i*96))
        palette=sheet.quantize(colors=64,method=Image.Quantize.MEDIANCUT)
        frames=[frame.quantize(palette=palette,dither=Image.Dither.NONE) for frame in frames]
        result=io.BytesIO()
        frames[0].save(result,format='GIF',save_all=True,append_images=frames[1:],duration=durations,loop=0,disposal=2,interlace=False,optimize=False,palette=bytes(palette.getpalette()))
        data=result.getvalue()
        if len(data)>12*1024*1024:
            raise ValueError('Optimised GIF still exceeds 12 MiB. Try a shorter, simpler GIF.')
        with Image.open(io.BytesIO(data)) as check:
            if check.n_frames<2: raise ValueError('GIF does not contain visibly different frames after optimisation.')
        print(f'GIF prepared: {len(frames)} sampled frames, shared palette, {len(data)/1024:.0f} KiB, {resolution[0]}x{resolution[1]}',flush=True)
        return data



def prepare_simple_gif(path, resolution, rotation):
    """Experimental decoder test: low frame count, complete opaque frames.

    No protocol changes. Preserve approximate source duration; encode each frame
    separately to avoid Pillow delta rectangles and per-frame colour tables.
    """
    from PIL import Image, ImageOps, ImageSequence, GifImagePlugin
    with Image.open(path) as image:
        if image.format != 'GIF' or not 2 <= image.n_frames <= 300:
            raise ValueError('Choose an animated GIF with 2–300 source frames.')
        if image.width*image.height*image.n_frames>150_000_000:
            raise ValueError('GIF exceeds safe preparation size.')
        stride=math.ceil(image.n_frames/12)
        frames=[]; delays=[]
        for i, frame in enumerate(ImageSequence.Iterator(image)):
            delay=max(20, int(frame.info.get('duration',100) or 100))
            if i%stride==0:
                rgba=frame.convert('RGBA')
                rgb=Image.new('RGB',rgba.size,'black');rgb.paste(rgba,mask=rgba.getchannel('A'))
                rgb=ImageOps.pad(rgb,resolution,method=Image.Resampling.LANCZOS,color='black').rotate(-90*(rotation%4))
                frames.append(rgb);delays.append(delay)
            else: delays[-1]+=delay
        # Deliberately slow playback and keep each frame at a whole 10 ms tick.
        delays=[max(160,round(d/10)*10) for d in delays]
        if max(delays)>600_000: raise ValueError('GIF frame delay too long.')
        sheet=Image.new('RGB',(96,96*len(frames)))
        for i, frame in enumerate(frames): sheet.paste(frame.resize((96,96)),(0,i*96))
        palette=sheet.quantize(colors=32,method=Image.Quantize.MEDIANCUT)
        frames=[frame.quantize(palette=palette,dither=Image.Dither.NONE) for frame in frames]
        for frame in frames: frame.info.clear()
        if len({frame.tobytes() for frame in frames})<2:
            raise ValueError('No visibly distinct frames after sampling; choose a different GIF.')
        header,_=GifImagePlugin.getheader(frames[0],palette=bytes(palette.getpalette()),info={'loop':0,'optimize':False})
        out=io.BytesIO();out.write(b''.join(header))
        for frame,delay in zip(frames,delays):
            out.write(b''.join(GifImagePlugin.getdata(frame,duration=delay,disposal=1,interlace=False,include_color_table=False)))
        out.write(b';');data=out.getvalue()
        if len(data)>12*1024*1024: raise ValueError('Compatibility GIF exceeds 12 MiB.')
        with Image.open(io.BytesIO(data)) as check:
            if check.n_frames!=len(frames): raise RuntimeError('Compatibility GIF frame verification failed.')
            for frame in ImageSequence.Iterator(check):
                frame.load()
        print(f'Compatibility GIF: {len(frames)} complete opaque frames, 32-colour palette, {len(data)/1024:.0f} KiB, {resolution[0]}x{resolution[1]}, delays {min(delays)}–{max(delays)} ms.',flush=True)
        return data


class Loader(importlib.abc.Loader):
    def __init__(self, original, rotation=0, optimise=False, simple=False, receipt=None, reuse_only=False):
        self.original=original; self.rotation=rotation; self.optimise=optimise; self.simple=simple; self.receipt=receipt; self.reuse_only=reuse_only
    def create_module(self, spec): return None
    def exec_module(self, module):
        source = self.original.get_source(MODULE)
        if not source: raise RuntimeError('Original driver source unavailable.')
        exec(compile(patched_source(source), module.__spec__.origin, 'exec'), module.__dict__)
        original = module.KrakenZ3.set_screen
        extra_rotation=self.rotation//90
        optimise=self.optimise; simple=self.simple
        def guarded(device, channel, mode, value, **kwargs):
            if device.vendor_id != 0x1E71 or device.product_id != 0x300C or channel != 'lcd' or mode not in ('static','gif','liquid'):
                raise RuntimeError('LCD repair is restricted to Kraken 2023 Elite graphics and coolant display.')
            device._get_fw_version()
            if tuple(device._fw or ()) != (1,1,0):
                raise RuntimeError('LCD repair requires firmware 1.1.0; no image sent.')
            if mode in ('gif','liquid'):
                device._controller_lcd_trace=True
                print(f'LCD diagnostic: {mode}; firmware 1.1.0; liquidctl 1.16.0',flush=True)
            callback=None
            if mode=='gif' and self.receipt is not None:
                attachment=gif_attachment(device)
                key=gif_key(value,self.rotation,optimise,simple)
                if self.reuse_only:
                    if not reuse_gif(device,self.receipt,attachment,key):
                        print('GIF reuse unavailable; no upload attempted. Saved file retained; apply manually if needed.',flush=True)
                    return
                self.receipt.unlink(missing_ok=True)
                callback=lambda slot,raw:save_gif_receipt(self.receipt,attachment,key,slot,raw)
            if mode=='gif' and hasattr(device,'_send_data') and hasattr(device,'_write'):
                verify_gif_end(device)
                send=device._send_data
                def trace_send(data,info):
                    print(f'GIF payload: {len(data)} bytes; transfer type {info[0]:02x}',flush=True)
                    return send(data,info)
                device._send_data=trace_send
            # Do not let the upstream driver ignore a rejected LCD mode switch.
            # Limit stricter transfer checks to GIF and coolant restore, leaving
            # the already-working static image path alone.
            if mode in ('gif','liquid') and hasattr(device,'_switch_bucket'):
                switch=device._switch_bucket
                def verified_switch(*args,**kw):
                    if not switch(*args,**kw):
                        raise RuntimeError('LCD rejected display mode/bucket switch; screen change not confirmed.')
                    print('LCD mode/bucket switch acknowledged by device.',flush=True)
                    return True
                device._switch_bucket=verified_switch
            if mode=='gif' and hasattr(device,'_setup_bucket'):
                setup=device._setup_bucket
                def verified_setup(*args,**kw):
                    if not setup(*args,**kw):
                        raise RuntimeError('LCD rejected GIF memory allocation; transfer aborted.')
                    print('GIF memory allocation acknowledged by device.',flush=True)
                    return True
                device._setup_bucket=verified_setup
            if mode=='gif' and all(hasattr(device,name) for name in ('_query_buckets','_prepare_bucket','_get_bucket_memory_offset','_bulk_write','_switch_bucket','bulk_device')):
                install_gif_memory_checks(device,callback)
            # Only the image encoding is altered, not the LCD orientation register.
            if mode=='static' and extra_rotation:
                prepare=device._prepare_static_file
                device._prepare_static_file=lambda path,rotation:prepare(path,(rotation+extra_rotation)%4)
            elif mode=='gif' and (extra_rotation or optimise or simple):
                prepare=device._prepare_gif_file
                if simple:
                    device._prepare_gif_file=lambda path,rotation:prepare_simple_gif(path,device.lcd_resolution,(rotation+extra_rotation)%4)
                elif optimise:
                    device._prepare_gif_file=lambda path,rotation:prepare_gif(path,device.lcd_resolution,(rotation+extra_rotation)%4)
                else:
                    device._prepare_gif_file=lambda path,rotation:prepare(path,(rotation+extra_rotation)%4)
            result=original(device, channel, mode, value, **kwargs)
            if mode=='gif': print('GIF transfer accepted; physical animation playback remains unverified.',flush=True)
            return result
        module.KrakenZ3.set_screen = guarded


class Finder(importlib.abc.MetaPathFinder):
    def __init__(self,rotation=0,optimise=False,simple=False,receipt=None,reuse_only=False): self.rotation=rotation; self.optimise=optimise; self.simple=simple; self.receipt=receipt; self.reuse_only=reuse_only
    def find_spec(self, fullname, path=None, target=None):
        if fullname != MODULE: return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if not spec or not hasattr(spec.loader, 'get_source'):
            raise RuntimeError('Could not locate original liquidctl driver.')
        spec.loader = Loader(spec.loader,self.rotation,self.optimise,self.simple,self.receipt,self.reuse_only)
        return spec


def main(args):
    if sys.platform != 'linux' or importlib.metadata.version('liquidctl') != VERSION:
        raise RuntimeError('Experimental repair requires Linux and liquidctl 1.16.0.')
    rotation=0; optimise=False; simple=False; receipt=None; reuse_only=False
    if args[:1]==['--gif-receipt']:
        if len(args)<3: raise RuntimeError('Missing GIF receipt path.')
        receipt=Path(args[1]); args=args[2:]
        if args[:1]==['--reuse-only']: reuse_only=True; args=args[1:]
    if args[:1]==['--image-rotation']:
        if len(args)<3 or args[1] not in ('0','90','180','270'): raise RuntimeError('Invalid image rotation.')
        rotation=int(args[1]); args=args[2:]
    if args[:1]==['--optimise-gif']:
        optimise=True; args=args[1:]
    if args[:1]==['--simple-gif']:
        simple=True; args=args[1:]
    if optimise and simple: raise RuntimeError('Choose only one GIF preparation mode.')
    if (rotation or optimise or simple) and args==['--check']: raise RuntimeError('Image options require an upload.')
    if (optimise or simple) and (len(args)!=7 or args[5]!='gif'): raise RuntimeError('GIF optimisation requires GIF mode.')
    liquid = args == ['--match',MODEL,'set','lcd','screen','liquid']
    if liquid and (rotation or optimise or simple): raise RuntimeError('Image options require an upload.')
    if args != ['--check'] and not liquid and not (len(args)==7 and args[:5]==['--match',MODEL,'set','lcd','screen'] and args[5] in ('static','gif') and Path(args[6]).is_file()):
        raise RuntimeError('Only an explicit LCD graphics upload or coolant display restore is permitted.')
    if receipt is not None and (len(args)!=7 or args[5]!='gif'): raise RuntimeError('GIF receipt requires GIF mode.')
    if MODULE in sys.modules: raise RuntimeError('Driver already imported; repair refused.')
    sys.meta_path.insert(0, Finder(rotation,optimise,simple,receipt,reuse_only))
    import liquidctl.driver.kraken3
    if args == ['--check']:
        print('Experimental LCD repair available (source and version verified; no hardware changes).')
        return 0
    from liquidctl.cli import main as cli_main
    sys.argv = ['liquidctl', *args]
    return cli_main()

if __name__ == '__main__':
    try: sys.exit(main(sys.argv[1:]))
    except Exception as exc:
        print('LCD repair refused or failed: '+str(exc), file=sys.stderr)
        sys.exit(1)
