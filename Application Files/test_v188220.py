"""Application profile detection and bounded, read-only gaming reports."""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from game_profiles import GameProfiles, default_profile, application_id, running_applications
from system_monitor import save_session_report
HTML=Path(__file__).with_name('interface.html').read_text()
class SessionAndApplicationTests(unittest.TestCase):
    def test_process_identity_and_wine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,exe,arg in [('1','/games/space',''),('2','/usr/bin/bash',''),('3','/opt/wine/bin/wine64-preloader',r'C:\Games\Game.exe'),('4','/opt/wine/bin/wine64-preloader','relative.exe')]:
                p=root/i;p.mkdir();(p/'exe').symlink_to(exe);(p/'cmdline').write_bytes(arg.encode()+b'\0')
            self.assertEqual(running_applications(root,os.getuid()),{'exe:/games/space':'space',r'wine:C:\Games\Game.exe':'Game.exe'})
            self.assertFalse(application_id('exe:relative'));self.assertFalse(application_id('exe:/games/../bin/foo'));self.assertFalse(application_id('wine:game.exe'))
            self.assertEqual(running_applications(root,os.getuid()+1),{})
    def test_switch_and_restore_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=SimpleNamespace(config=Path(tmp),demo=True,action=Mock(return_value={'ok':True}));p=GameProfiles(c);s=p.state();s['profiles']['Gaming']={**default_profile(),'color':'112233'};s['applications']={'exe:/games/space':'Gaming'};s['games']={'123':'Default','456':'Gaming'};s['enabled']=True;p.save(s);p=GameProfiles(c)
            self.assertEqual(p.state()['applications'],s['applications']);p.tick([],['exe:/games/space']);c.action.assert_not_called();p.tick([],['exe:/games/space']);self.assertEqual(c.action.call_count,1);self.assertEqual(c.action.call_args.args[0],'sync_rgb');p.tick(['456'],['exe:/games/space']);self.assertEqual(c.action.call_count,1)
            p.tick(['123'],['exe:/games/space']);self.assertIn('Multiple',p.state()['status']);self.assertEqual(c.action.call_count,1);p.tick([],[]);p.tick([],[]);self.assertEqual(c.action.call_count,2)
            s['applications']={'exe:/games/space':'missing'};self.assertRaises(ValueError,p.save,s)
    def test_report_save_and_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            data={'schema':1,'demo':True,'samples':[{'gpuMemory':None,'rpm':0}],'events':[],'statistics':{}};path=save_session_report(tmp,data,True);self.assertEqual(path.parent.name,'demo-session-reports');self.assertEqual(json.loads(path.read_text()),data);self.assertEqual(path.stat().st_mode&0o777,0o600);self.assertNotEqual(path,save_session_report(tmp,data,True));self.assertRaises(ValueError,save_session_report,tmp,data,False);self.assertRaises(ValueError,save_session_report,tmp,{**data,'samples':[{}]*2401},True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_monitor_statistics_and_adaptive_series(self):
        js=HTML[HTML.index('function monitorStatistics('):HTML.index('function latestMonitoring(')]+HTML[HTML.index('const monitorUnits='):HTML.index('function sessionEvent(')]
        subprocess.run(['node','-e',js+'''
const assert=require('node:assert/strict');const samples=[{gpuCore:45,gpuHotspot:81,gpuMemory:null,rpm:1500,rad:800,power:230},{gpuCore:50,gpuHotspot:85,gpuMemory:null,rpm:0,rad:700,power:100}];const s=sessionStats(samples);assert.equal(s.rpm.min,0);assert.equal(s.rpm.max,1500);assert.equal(s.power.avg,165);assert.equal(s.gpuHotspot.max,85);assert(!s.gpuMemory);assert.equal(monitorScale('rpm',samples,monitorFields('rpm',samples,null)),1500);assert(!monitorFields('temperature',samples,null).some(x=>x[0]==='gpuMemory'));assert(monitorFields('rpm',[{case1:750}],null).some(x=>x[0]==='case1'));
'''],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_app_path_and_merge(self):
        js=HTML[HTML.index('function applicationRule('):HTML.index('// Editor capability decisions')]
        subprocess.run(['node','-e',js+'''
const assert=require('node:assert/strict');assert.equal(applicationRule('/games/space'),'exe:/games/space');assert.equal(applicationRule('/games/Space.exe'),'wine:/games/Space.exe');assert.throws(()=>applicationRule('space'));assert.throws(()=>applicationRule('/games/../space'));const s={profiles:{},games:{},applications:{'exe:/old':'Gaming','exe:/keep':'Default'}};const n=mergeProfileDraft(s,{name:'Gaming',profile:{},ids:[],apps:['exe:/new']});assert.deepEqual(n.applications,{'exe:/keep':'Default','exe:/new':'Gaming'});assert.equal(s.applications['exe:/old'],'Gaming');
'''],check=True)
    def test_unique_controls(self):
        from test_v1859 import LayoutParser
        p=LayoutParser();p.feed(HTML);self.assertFalse([k for k,v in p.nodes.items() if len(v)>1]);self.assertTrue(all(k in p.nodes for k in ['profileEditApps','recordStart','recordStop','recordDownload','monitorMetric','monitorLegend']))
