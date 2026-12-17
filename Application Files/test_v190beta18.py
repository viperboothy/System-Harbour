"""Release preparation tests. Pure fixtures; no hardware writes."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import reliability
from game_profiles import default_profile
from portable import PortableController
ROOT=Path(__file__).parent
HTML=(ROOT/'interface.html').read_text()

class ReleasePrep(unittest.TestCase):
    def test_usage_sample_and_cache(self):
        u=reliability.BackendUsage()
        self.assertIsNone(u.sample(lambda:1,lambda:0)['cpu_percent'])
        self.assertIsNone(u.sample(lambda:1.5,lambda:0.2)['cpu_percent'])
        self.assertEqual(u.sample(lambda:3,lambda:.5)['cpu_percent'],25)
    def test_local_restore_and_demo_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            profiles={'profiles':{'Default':default_profile()},'games':{},'applications':{},'desktop':'Default','enabled':True}
            p=reliability.write_backup(d,False,profiles,{'gpuRememberAdmin':True,'desktopHealthAlerts':True})
            self.assertEqual(reliability.local_backups(d,False)[0]['name'],p.name)
            self.assertEqual(reliability.local_backups(d,True),[])
            pending=reliability.stage_local_backup(d,False,p.name)
            staged=json.loads(pending.read_text())
            self.assertFalse(staged['profiles']['enabled']);self.assertNotIn('gpuRememberAdmin',staged['controls'])
            self.assertTrue(staged['controls']['desktopHealthAlerts'])
            with self.assertRaises(ValueError): reliability.stage_local_backup(d,True,p.name)
            with self.assertRaises(ValueError): reliability.stage_local_backup(d,False,'../'+p.name)
            symlink=p.parent/'system-harbour-backup-link.json';symlink.symlink_to(p)
            with self.assertRaises(ValueError): reliability.stage_local_backup(d,False,symlink.name)
            self.assertNotIn(symlink.name,[r['name'] for r in reliability.local_backups(d,False)])
    def test_diagnostic_allowlist(self):
        c=SimpleNamespace(demo=False,binary='/home/example/private',scanned=True,scan_ok=False)
        inv={'os':'SteamOS','kernel':'6.0','cpu':'CPU','motherboard':{'board_name':'Model','serial':'secret'},'gpu':[{'name':'GPU','pci':'private','driver':'amdgpu','serial':'secret'}],'storage':[{'model':'/home/private','bytes':123,'serial':'secret'}],'coolers':[{'name':'Kraken','usable':True,'serial':'secret'}]}
        with patch('reliability.inventory',return_value=inv): report=reliability.diagnostic_report(c)
        text=json.dumps(report);self.assertNotIn('secret',text);self.assertNotIn('/home',text);self.assertNotIn('pci',text);self.assertEqual(report['gpu'][0]['name'],'GPU');self.assertFalse(report['discovery']['successful'])
    def test_alert_preference(self):
        self.assertEqual(PortableController.validate_control_preferences({'desktopHealthAlerts':True}),{'desktopHealthAlerts':True})
        with self.assertRaises(ValueError): PortableController.validate_control_preferences({'desktopHealthAlerts':'yes'})
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_sustained_alerts(self):
        js=HTML.split('const desktopAlertState=',1)[1].split('window.nzxtHealthAlerts=',1)[0]
        subprocess.run(['node','-e',"const assert=require('node:assert/strict');\nconst desktopAlertState="+js+'''
const warning=[{name:'GPU',detail:'Hot'}];
sustainedDesktopAlerts(warning,0,true);assert.equal(desktopAlertQueue.length,0);
sustainedDesktopAlerts(warning,3000,true);assert.equal(desktopAlertQueue.length,1);desktopAlertQueue=[];
sustainedDesktopAlerts(warning,400000,true);assert.equal(desktopAlertQueue.length,0);
sustainedDesktopAlerts([],401000,true);sustainedDesktopAlerts(warning,404000,true);sustainedDesktopAlerts(warning,407000,true);assert.equal(desktopAlertQueue.length,1);
sustainedDesktopAlerts([],410000,true);assert.equal(desktopAlertQueue.length,0);
sustainedDesktopAlerts(warning,420000,false);assert.equal(desktopAlertState.size,0);
'''],check=True)
    def test_installer_preflight(self):
        script=(ROOT/'install.sh').read_text();self.assertLess(script.index('ast.parse'),script.index('install -m 644'))
        subprocess.run(['bash','-n',str(ROOT/'install.sh')],check=True)
