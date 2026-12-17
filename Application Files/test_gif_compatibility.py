import base64, io, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock,patch
from PIL import Image,ImageSequence
from lcd_repair import prepare_simple_gif,MODEL,main
from portable import PortableController
ROOT=Path(__file__).parent

def descriptors(data):
    # Parse the GIF block stream, not raw byte patterns inside compressed data.
    width=int.from_bytes(data[6:8],'little');height=int.from_bytes(data[8:10],'little')
    pos=13+(3*(2**((data[10]&7)+1)) if data[10]&128 else 0)
    items=[]
    while data[pos]!=0x3b:
        tag=data[pos];pos+=1
        if tag==0x21:
            pos+=1
        elif tag==0x2c:
            d=data[pos:pos+9];pos+=9
            items.append((int.from_bytes(d[0:2],'little'),int.from_bytes(d[2:4],'little'),int.from_bytes(d[4:6],'little'),int.from_bytes(d[6:8],'little'),d[8]))
            if d[8]&128:pos+=3*(2**((d[8]&7)+1))
            pos+=1
        else:raise ValueError('Unexpected GIF block')
        while data[pos]:pos+=data[pos]+1
        pos+=1
    return width,height,items

class CompatibilityTests(unittest.TestCase):
    def test_full_opaque_frames(self):
        data=prepare_simple_gif(ROOT/'samples/lcd-test.gif',(640,640),0)
        w,h,items=descriptors(data)
        self.assertEqual((w,h),(640,640));self.assertEqual(len(items),12)
        for x,y,w,h,flags in items:
            self.assertEqual((x,y,w,h),(0,0,640,640));self.assertFalse(flags&0xc0)
        with Image.open(io.BytesIO(data)) as im:
            for frame in ImageSequence.Iterator(im):
                self.assertNotIn('transparency',frame.info);self.assertGreaterEqual(frame.info['duration'],160)
    def test_two_frame_sample(self):
        with Image.open(ROOT/'samples/lcd-two-frame-test.gif') as im:
            self.assertEqual(im.n_frames,2);r,g,b=im.convert('RGB').getpixel((320,320));self.assertGreater(r,240);self.assertLess(max(g,b),15)
            im.seek(1);r,g,b=im.convert('RGB').getpixel((320,320));self.assertGreater(g,240);self.assertLess(max(r,b),15)
    def test_routing(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.demo=False;c.binary='/mock/liquidctl';c.selected['nzxt-kraken']=MODEL;c.kraken_initialized=True;c.lcd_repair_enabled=True
            c.execute=Mock(side_effect=lambda args:dict(ok=True,command='original',output='Result #0: '+MODEL if args[-1]=='list' else 'OK'))
            settings=dict(mode='gif',image=base64.b64encode((ROOT/'samples/lcd-test.gif').read_bytes()).decode(),simple_gif=True,image_rotation=270)
            with patch.object(c,'lcd_process',return_value=dict(ok=True,command='repair',output='OK')) as proc:
                self.assertTrue(c.action('lcd',settings)['ok']);self.assertEqual(proc.call_args.args[0][2:5],['--image-rotation','270','--simple-gif']);self.assertFalse(c.lcd_simple_gif)
                with self.assertRaises(ValueError):c.action('lcd',dict(settings,optimise_gif=True))
                c.lcd_repair_enabled=False
                with self.assertRaises(ValueError):c.action('lcd',settings)
    def test_no_non_gif_simple(self):
        with patch('lcd_repair.importlib.metadata.version',return_value='1.16.0'):
            with self.assertRaises(RuntimeError):main(['--simple-gif','--match',MODEL,'set','lcd','screen','liquid'])
    def test_ui_wires_selection(self):
        s=(ROOT/'interface.html').read_text();self.assertIn('id="simpleGIF"',s);self.assertIn("$('optimiseGIF').checked&&!$('simpleGIF').checked",s)
if __name__=='__main__':unittest.main()
