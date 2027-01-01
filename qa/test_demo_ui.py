"""Run isolated DOM fixtures or the packaged interface with the demo Handler over test pipes.

This deliberately has no browser, socket, USB, service or OS driver. The DOM
fixture checks initialisation and interaction logic only. It cannot qualify
layout, assistive technology, animations, media decoding or physical behaviour.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Application Files'))
from test_v1859 import LayoutParser


class Tree(LayoutParser):
    def __init__(self):
        super().__init__()
        self.nodes_list=[]
        self.parents=[self.nodes_list]

    def handle_starttag(self,tag,attrs):
        children=[]
        self.parents[-1].append([tag,dict(attrs),children])
        super().handle_starttag(tag,attrs)
        if tag not in self.void:self.parents.append(children)

    def handle_endtag(self,tag):
        super().handle_endtag(tag)
        del self.parents[len(self.stack)+1:]

    def handle_data(self,data):
        if data.strip() and self.stack and self.stack[-1][0] not in ('script','style'):
            self.parents[-1].append(data)


@unittest.skipUnless(shutil.which('node'),'Node required for the demo UI integration check')
class Demo(unittest.TestCase):
    def run_dom(self, **fixture):
        # Run only the requested interface handlers, without a backend.
        app=(ROOT/'Application Files'/'interface.html').read_text()
        tree=Tree()
        tree.feed(app)
        data=dict(tree=tree.nodes_list,script=app.split('<script>')[1].split('</script>')[0],
                  css=app.split('<style>')[1].split('</style>')[0],**fixture)
        with tempfile.TemporaryDirectory() as home:
            subprocess.run(['node',str(ROOT/'qa/demo_ui.cjs')],cwd=home,
                           env=dict(HOME=home,TMPDIR=home,PATH=os.environ['PATH'],LANG='C.UTF-8'),
                           input=json.dumps(data)+'\n',text=True,timeout=10,check=True)

    def test_dashboard_keyboard(self):
        self.run_dom(dashboardOnly=True)

    def test_quick_view_navigation(self):
        self.run_dom(quickViewTest='navigation')

    def test_quick_view_text_entry(self):
        self.run_dom(quickViewTest='typing')

    def test_quick_view_preview_focus(self):
        self.run_dom(quickViewTest='previews')

    def test_quick_view_focus_changes(self):
        self.run_dom(quickViewTest='focus')

    def test_quick_view_refresh(self):
        self.run_dom(quickViewTest='refresh')

    def test_quick_view_switching(self):
        self.run_dom(quickViewTest='switching')

    def test_quick_view_reopen(self):
        self.run_dom(quickViewTest='reopen')

    def test_status_countdown_cancellation(self):
        self.run_dom(statusTest='countdown')

    def test_status_restore_outcomes(self):
        self.run_dom(statusTest='restoration')

    def test_status_recovery_warning(self):
        self.run_dom(statusTest='recovery')

    def test_status_cooling_readings(self):
        self.run_dom(statusTest='readings')

    def test_status_lighting_reconnect(self):
        self.run_dom(statusTest='lighting')

    def test_status_compatibility_evidence(self):
        self.run_dom(statusTest='compatibility')

    def test_status_profile_display(self):
        self.run_dom(statusTest='profiles')

    def test_optional_artifact_writer_is_private_and_exclusive(self):
        # Test only the separate file module with strings. No capture or browser.
        program=r"""
const {captureWriter,safeMessage}=require('./qa/browser_files.cjs');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const parent=process.argv[1];
assert.equal(captureWriter(undefined),null);
assert.throws(()=>captureWriter(process.cwd()));
fs.symlinkSync(parent,path.join(parent,'link'));
assert.throws(()=>captureWriter(path.join(parent,'link')));
const save=captureWriter(parent);
assert.throws(()=>save('../bad','test'));
save('one','test');
assert.throws(()=>save('one','replacement'));
captureWriter(parent)('one','second');
const runs=fs.readdirSync(parent).filter(x=>x.startsWith('harbour-demo-'));
assert.equal(runs.length,2);
assert.deepEqual(runs.map(x=>{
 const dir=path.join(parent,x),file=path.join(dir,'one.png');
 assert.equal(fs.statSync(dir).mode&0o077,0);
 assert.equal(fs.statSync(file).mode&0o077,0);
 return fs.readFileSync(file,'utf8');
}).sort(),['second','test']);
assert.equal(safeMessage('Open http://127.0.0.1:80/#fixture in '+parent,parent),
 'Open [demo page] in [private folder]');
"""
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['node','-e',program,folder],cwd=ROOT,timeout=10,check=True)

    def test_interface_against_demo_controller(self):
        import test_handler20
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        isolate=patch.dict(os.environ,{k:home.name for k in ('HOME','XDG_CONFIG_HOME','XDG_DATA_HOME',
            'XDG_CACHE_HOME','XDG_STATE_HOME','XDG_RUNTIME_DIR')})
        isolate.start()
        self.addCleanup(isolate.stop)
        server=test_handler20.Handler()
        server.setUp()
        self.addCleanup(server.doCleanups)
        self.assertTrue(server.c.demo)
        server.s.profiles.startup_pending=True
        server.s.monitor.configure=lambda enabled:None
        app=server.send('/').decode()
        tree=Tree()
        tree.feed(app)
        data=dict(tree=tree.nodes_list,script=app.split('<script>')[1].split('</script>')[0])
        with subprocess.Popen(['node',str(ROOT/'qa/demo_ui.cjs')],cwd=home.name,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,
                env=dict(HOME=home.name,PATH=os.environ['PATH'],LANG='C.UTF-8')) as process:
            timer=threading.Timer(35,process.kill)
            timer.start()
            try:
                process.stdin.write(json.dumps(data)+'\n')
                process.stdin.flush()
                requests=[]
                with (patch('subprocess.Popen',side_effect=AssertionError('Unexpected external command')),
                      patch('socket.socket',side_effect=AssertionError('Unexpected socket'))):
                    for line in process.stdout:
                        query=json.loads(line)
                        self.assertLess(len(requests),200)
                        path=query['path']
                        self.assertRegex(path,r'^/api/[a-z0-9/-]+$')
                        self.assertEqual(query['headers']['X-Controller-Token'],'fixture')
                        headers=[]
                        version=query['headers'].get('X-Harbour-Library')
                        if version:headers.append('X-Harbour-Library: '+version)
                        result=server.send(path,query.get('data'),extra=headers)
                        requests.append((path,version))
                        process.stdin.write(json.dumps(result,allow_nan=False)+'\n')
                        process.stdin.flush()
                self.assertEqual(process.wait(timeout=4),0)
            finally:
                timer.cancel()
                if process.poll() is None:process.kill()
        self.assertTrue(any(path=='/api/telemetry' and version for path,version in requests))
        self.assertTrue(server.c.control_preferences.get('setupCompleted'))
        diagnostics=list(server.root.rglob('system-harbour-diagnostic-*.json'))
        self.assertEqual(len(diagnostics),1)
        self.assertEqual(json.loads(diagnostics[0].read_text()),server.s.last_diagnostic)
        self.assertEqual(server.s.workspace.data['dashboard']['view'],'compact')
        self.assertEqual(server.s.workspace.data['dashboard']['refresh'],2000)
        self.assertEqual(server.s.workspace.data['dashboard']['order'][0],'history')
        workspace=type(server.s.workspace)(server.c.config,True)
        self.assertFalse(workspace.warning)
        self.assertEqual(workspace.data,server.s.workspace.data)
        self.assertEqual(workspace.data['cooling']['groups'][0]['name'],'Case preview')
        self.assertEqual(workspace.data['lighting']['favourites'],['Reading'])
        self.assertEqual(workspace.data['display']['links'],{'Desk':'Pair'})
        state=type(server.s.profiles)(server.c).state()
        self.assertEqual(state['automation']['gamescope'],'Desk')
        self.assertEqual(state['automation']['resume'],'Cinema')
        self.assertFalse(state['enabled'])
