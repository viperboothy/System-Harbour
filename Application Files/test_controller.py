import json, os, tempfile, threading, unittest, subprocess
from unittest.mock import patch
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from controller import Controller, build_command, Server, Handler, EFFECTS, TARGETS, SPEEDS, inspect_aliases

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.base = Path(self.tmp.name)
        self.cli = self.base/'nzxt-rgb'; self.log=self.base/'calls'
        self.cli.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "'+str(self.log)+'"\ncase "$*" in *badbad*) exit 1;; esac\necho mock-success\n')
        self.cli.chmod(0o755); self.c=Controller(str(self.cli),self.base/'config')
    def tearDown(self): self.tmp.cleanup()
    def setting(self,t='sync',e='fixed',colors=None,speed='normal'):
        return dict(target=t,effect=e,colors=['ff0000'] if colors is None else colors,speed=speed)
    def test_all_effects_and_targets(self):
        for t in TARGETS:
            for e,(lo,hi,animated) in EFFECTS.items():
                for speed in SPEEDS:
                    colors=['00ffff']*lo
                    expected=['set',t,'color',e,*colors]+(['--speed',speed] if animated else [])
                    self.assertEqual(build_command(self.setting(t,e,colors,speed)),expected)
        for bad in ['ff0000; touch x','a','12345678']:
            with self.assertRaises(ValueError): build_command(self.setting(colors=[bad]))
    def test_initialize_save_restore(self):
        self.assertTrue(self.c.action('apply',self.setting())['ok'])
        self.assertTrue(self.c.action('apply',self.setting('led2','breathing',['00ffff'],'faster'))['ok'])
        self.assertEqual(self.log.read_text().splitlines(),['initialize','set sync color fixed ff0000','set led2 color breathing 00ffff --speed faster'])
        c=Controller(str(self.cli),self.base/'config'); self.assertTrue(c.action('restore')['ok'])
        self.assertEqual(self.log.read_text().splitlines()[-3:],['initialize','set sync color fixed ff0000','set led2 color breathing 00ffff --speed faster'])
        self.assertTrue(c.action('apply',self.setting('sync','off',[]))['ok']); self.assertEqual(list(c.profile),['sync'])
        self.assertFalse(c.action('apply',self.setting(colors=['badbad']))['ok']); self.assertEqual(c.profile['sync']['effect'],'off')
    def test_http(self):
        srv=Server(('127.0.0.1',0),Handler); srv.controller=self.c; srv.token='secret'; th=threading.Thread(target=srv.serve_forever); th.start()
        url=f'http://127.0.0.1:{srv.server_port}'
        try:
            with urlopen(url) as r: self.assertIn(b'System Harbour',r.read())
            with self.assertRaises(HTTPError) as cm: urlopen(url+'/api/state')
            with cm.exception as response:
                self.assertEqual(response.code, 404)
            headers={'X-Controller-Token':'secret','Origin':url,'Content-Type':'application/json'}
            def post(action,settings=None,h=headers):
                data = json.dumps(dict(action=action, settings=settings)).encode()
                with urlopen(Request(url + '/api/action', data=data, headers=h)) as response:
                    return json.load(response)
            self.assertTrue(post('status')['ok']); self.assertTrue(post('apply',self.setting('led3'))['ok'])
            with self.assertRaises(HTTPError) as cm: post('apply',self.setting('sync'),dict(headers,Origin='https://example.com'))
            with cm.exception as response:
                self.assertEqual(response.code, 403)
            with self.assertRaises(HTTPError) as cm: post('apply',self.setting('invalid'))
            with cm.exception as response:
                self.assertEqual(response.code, 400)
            self.assertTrue(post('quit')['ok'])
        finally:
            srv.shutdown(); th.join(); srv.server_close()
    def test_alias_inspection(self):
        binary = self.base/'liquidctl-env/bin/liquidctl'
        binary.parent.mkdir(parents=True); binary.touch(); binary.chmod(0o755)
        stdout = f"alias nzxt-rgb='sudo {binary} --match \"RGB Controller\"'\n"
        stdout += f"alias nzxt-kraken='sudo {binary} --match \"Kraken\"'\n"
        with patch('controller.subprocess.run', return_value=subprocess.CompletedProcess([],0,stdout,'')):
            setup = inspect_aliases(self.base)
            self.assertEqual(setup['aliases'], {'nzxt-rgb':True,'nzxt-kraken':True})
            self.assertTrue(setup['executable'])
        with patch('controller.subprocess.run', return_value=subprocess.CompletedProcess([],1,"alias nzxt-rgb='echo incorrect'\n",'')):
            self.assertEqual(inspect_aliases(self.base)['aliases'], {'nzxt-rgb':False})

    def test_alias_backend_diagnostics(self):
        setup = {'aliases': {'nzxt-rgb':True,'nzxt-kraken':True}, 'binary':'/home/deck/liquidctl-env/bin/liquidctl','executable':True,'error':''}
        with patch('controller.inspect_aliases', return_value=setup), patch('controller.shutil.which', side_effect=lambda n: '/usr/bin/sudo' if n=='sudo' else None):
            c=Controller(config=self.base/'alias-config')
            def simulate(cmd, **kwargs):
                self.assertEqual(cmd[:4], ['/usr/bin/sudo','-n',setup['binary'],'--match'])
                if cmd[-1]=='list': return subprocess.CompletedProcess(cmd,0,'Device ID 0: NZXT '+cmd[4],'')
                return subprocess.CompletedProcess(cmd,0,'mock status','')
            with patch('controller.subprocess.run', side_effect=simulate) as run:
                self.assertTrue(c.action('diagnostics')['ok'])
                self.assertEqual([x.args[0][4:] for x in run.call_args_list], [['RGB Controller','list'],['RGB Controller','status'],['Kraken','list'],['Kraken','status']])
                self.assertTrue(c.action('apply',self.setting())['ok'])
            with patch('controller.subprocess.run', return_value=subprocess.CompletedProcess([],1,'','sudo: a password is required')):
                result=c.action('status'); self.assertFalse(result['ok']); self.assertIn('relaunch',result['results'][0]['output'])
            with patch('controller.subprocess.run', return_value=subprocess.CompletedProcess([],0,'','')):
                result=c.action('diagnostics'); self.assertFalse(result['ok']); self.assertTrue(any('No matching device' in r['output'] for r in result['results']))

    def test_demo(self):
        c=Controller(str(self.cli),self.base/'config',demo=True)
        self.assertTrue(c.action('apply',self.setting())['ok']); self.assertFalse(self.log.exists()); self.assertTrue((self.base/'config/demo-profile.json').exists())

if __name__=='__main__': unittest.main()
