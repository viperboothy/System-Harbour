"""Regression checks for efficiency changes, without requiring physical hardware."""
import json
import shutil
import subprocess
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from controller import Handler, Server
from game_profiles import GameProfiles
from managed_rgb import ManagedRGB
from portable import PortableController

HTML=Path(__file__).with_name('interface.html').read_text()

class EfficiencyTests(unittest.TestCase):
    def test_unchanged_preferences_skip_disk_write(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True)
            with patch.object(ManagedRGB,'atomic_json',wraps=ManagedRGB.atomic_json) as write:
                c.save_control_preferences({'masterCoolingPreset':'quiet'})
                c.save_control_preferences({'masterCoolingPreset':'quiet'})
                self.assertEqual(write.call_count,1)
                c.save_control_preferences({'masterCoolingPreset':'zero'})
                self.assertEqual(write.call_count,2)
                c.control_preferences_path.unlink()
                c.save_control_preferences({'masterCoolingPreset':'zero'})
                self.assertEqual(write.call_count,3)
            self.assertEqual(PortableController(config=tmp,demo=True).control_preferences['masterCoolingPreset'],'zero')
    def test_profile_snapshot_is_independent(self):
        with TemporaryDirectory() as tmp:
            p=GameProfiles(PortableController(config=tmp,demo=True))
            state=p.state(); state['profiles']['Default']['cooling']['preset']='zero'; state['games']['123']='Default'
            self.assertEqual(p.state()['profiles']['Default']['cooling']['preset'],'balanced')
            self.assertEqual(p.state()['games'],{})
    def test_status_endpoint_does_not_scan_motherboard(self):
        with TemporaryDirectory() as tmp:
            c=PortableController(config=tmp,demo=True);c.demo=False
            server=Server(('127.0.0.1',0),Handler);server.controller=c;server.token='test'
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            base=f'http://127.0.0.1:{server.server_port}/api/cooling-tools'
            try:
                with (patch('cooling_tools.motherboard_channels',return_value=[{'id':'sample'}]) as scan,
                      patch('cooling_tools.motherboard_temperatures',return_value=[]) as temps):
                    with urlopen(Request(base+'/status',headers={'X-Controller-Token':'test'})) as response:
                        self.assertIn('radiator',json.load(response))
                    scan.assert_not_called()
                    temps.assert_not_called()
                    with urlopen(Request(base,headers={'X-Controller-Token':'test'})) as response:
                        self.assertEqual(json.load(response)['motherboard'],[{'id':'sample'}])
                    scan.assert_called_once()
                    temps.assert_called_once()
                    with self.assertRaises(HTTPError) as cm:
                        urlopen(base + '/status')
                    with cm.exception as response:
                        self.assertEqual(response.code, 404)
            finally:
                server.shutdown();t.join();server.server_close()
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_graph_rebuild_only_when_changed(self):
        fn=HTML[HTML.index('function renderCoolingGraph('):HTML.index('function coolingGraphMarkup(')]
        script=fn+"""
const assert=require('node:assert/strict');let builds=0;const build=()=>String(++builds),a={},b={};
for(let i=0;i<1000;i++)renderCoolingGraph(a,[[0,20],[60,100]],build);
assert.equal(builds,1);assert.equal(a.innerHTML,'1');
renderCoolingGraph(a,[[0,30],[60,100]],build);assert.equal(builds,2);
renderCoolingGraph(b,[[0,30],[60,100]],build);assert.equal(builds,3);
renderCoolingGraph.keys.delete(a);renderCoolingGraph(a,[[0,30],[60,100]],build);assert.equal(builds,4);
"""
        subprocess.run(['node','-e',script],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_log_length_limit_and_clear(self):
        fn=HTML[HTML.index('let logEntries='):HTML.index("let target='sync'")]
        script="const assert=require('node:assert/strict');const nodes={};const $=id=>nodes[id]??={};\n"+fn+"""
for(let i=0;i<200;i++){appendLog('test','x'.repeat(4000));assert.equal(logChars,logEntries.join('\\n\\n').length);assert(logChars<=160000);assert(logEntries.length<=100);}
$('clearLog').onclick();assert.equal(logChars,0);assert.equal(logEntries.length,0);
for(let i=0;i<120;i++)appendLog('test','short');assert.equal(logEntries.length,100);assert.equal(logChars,logEntries.join('\\n\\n').length);
"""
        subprocess.run(['node','-e',script],check=True)
