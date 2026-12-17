"""Saved approval choices are not live privileges or unattended hardware consent."""
import unittest, subprocess, shutil
from tempfile import TemporaryDirectory
from pathlib import Path
from portable import PortableController
from test_v1859 import LayoutParser

HTML=Path(__file__).with_name('interface.html').read_text()
class RememberAuthorisationTests(unittest.TestCase):
    def test_roundtrip_and_clear(self):
        with TemporaryDirectory() as d:
            c=PortableController(config=d,demo=True)
            choices={'gpuFanConfirm':True,'gpuStopLact':True,'masterCoolingConfirm':True,'stopConfirm':False,'lowConfirm':True,'hubConfirm':True,'gpuSystemwideConfirm':False,'staticTestConfirm':True,'extAutoClose':False}
            saved={'rememberAuthorisationSelections':True,'authorisationDraft':choices,'gpuRememberAdmin':True,'extReadRam':True,'extAutoConfig':True}
            c.action('control_preferences',saved)
            c=PortableController(config=d,demo=True)
            self.assertEqual(c.state()['control_preferences'],saved)
            c.action('control_preferences',{'rememberAuthorisationSelections':False,'authorisationDraft':{}})
            self.assertEqual(PortableController(config=d,demo=True).state()['control_preferences']['authorisationDraft'],{})
    def test_no_credentials_or_unknown_grants(self):
        for d in [{'password':'secret'},{'admin_session':True},{'extApproved':True},{'gpuFanConfirm':'true'},{'gpuFanConfirm':1},[],True]:
            with self.subTest(d=d),self.assertRaises(ValueError):PortableController.validate_control_preferences({'authorisationDraft':d})
    def test_layout(self):
        p=LayoutParser();p.feed(HTML)
        for id in ['rememberAuthorisationSelections','savedAuthorisationStatus']:
            self.assertIn('authorisation',[a.get('data-settings-content') for _,a in p.nodes[id][0][2]])
    def test_startup_restores_saved_checkbox_selections(self):
        flags=HTML.split('const savedControlFlags=',1)[1].split(';',1)[0]
        for k in ['gpuFanConfirm','masterCoolingConfirm','stopConfirm','lowConfirm','hubConfirm','gpuSystemwideConfirm','staticTestConfirm','gpuStopLact','extApproved','extAutoClose']:
            self.assertNotIn(k,flags)
        restore=HTML.split('function restoreControlPrefs(saved){',1)[1].split('// Event saves',1)[0]
        self.assertIn('restoreAuthorisationDraft()',restore)
        self.assertIn('controlPrefs.authorisationDraft',restore)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_automatic_restore_without_dialog_or_hardware_commands(self):
        code=HTML.split('const savedApprovalIds=',1)[1].split('function captureControlPrefs()',1)[0]
        js="""const assert=require('node:assert/strict');const nodes={};let controlPrefsReady=true;function $(id){return nodes[id]??={checked:false,disabled:false,addEventListener(){}};}function confirm(){throw Error('No repeat confirmation expected');}function queueControlPrefs(){};"""+'const savedApprovalIds='+code+"""
        $('rememberAuthorisationSelections').checked=true;authorisationDraft={gpuFanConfirm:true,hubConfirm:true,staticTestConfirm:false};restoreAuthorisationDraft();assert.equal($('gpuFanConfirm').checked,true);assert.equal($('hubConfirm').checked,true);assert.equal($('staticTestConfirm').checked,false);assert.equal($('extApproved').checked,false);$('hubConfirm').checked=false;restoreAuthorisationDraft();assert.equal($('hubConfirm').checked,true);$('rememberAuthorisationSelections').checked=false;$('hubConfirm').checked=false;restoreAuthorisationDraft();assert.equal($('hubConfirm').checked,false);"""
        result=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
