import unittest
from pathlib import Path
from external_rgb import ExternalRGB
import hardware_inventory as h
from portable import PortableController
from tempfile import TemporaryDirectory
from unittest.mock import patch

class CompactLightingTests(unittest.TestCase):
    def test_inventory_only_not_targets(self):
        e=ExternalRGB(demo=True);e.inventory={'ram':[{'Manufacturer':'V-Color','Part Number':'TMXSAL1660830KWK'}],'motherboard':{'board_vendor':'ASUS','board_name':'ROG STRIX B650E-F GAMING WIFI'}}
        state=e.state(); self.assertEqual([r['kind'] for r in state['pending_lighting']],['RAM','Motherboard']);self.assertEqual(state['devices'],[])
        e.devices=[{'type':'DRAM','nzxt':False,'usable':True},{'type':'MOTHERBOARD','nzxt':False,'usable':True}];self.assertEqual(e.pending_lighting(),[])
    def test_board_match_only_candidate(self):
        board={'board_vendor':'ASUSTeK COMPUTER INC.','board_name':'ROG STRIX B650E-F GAMING WIFI'}
        cat=['ASUS ROG STRIX B650E-F GAMING WIFI','ASUS ROG STRIX B650E-E GAMING WIFI','ASUS Aura USB','NZXT ASUS ROG STRIX B650E-F GAMING WIFI']
        r=h.recommendations([],[],cat,board);self.assertEqual(len(r),1);self.assertEqual(r[0]['kind'],'motherboard');self.assertEqual(r[0]['confidence'],'candidate')
    def test_motherboard_and_ram_auto_sync(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.action('startup');c.action('external_scan');c.external.devices.append({'key':'board','name':'Board RGB','type':'MOTHERBOARD','usable':True,'nzxt':False,'modes':[{'name':'Static','color':True}]})
            with patch.object(c.external,'action',wraps=c.external.action) as action:
                r=c.action('sync_rgb',{'color':'abcdef'});self.assertTrue(r['ok']);self.assertIn('5 target(s) accepted',r['sync_summary']);self.assertIn('board',[x.args[1]['key'] for x in action.call_args_list])
    def test_ui_disabled_inventory_options(self):
        s=Path(__file__).with_name('interface.html').read_text();self.assertIn('option.disabled=true',s);self.assertIn('state.pending_lighting||[]',s);self.assertIn('sync-compact',s)
